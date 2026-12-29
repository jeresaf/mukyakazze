"""Run the controlled qualification suite on an isolated local Linux Docker engine.

Requires Python 3.11+, Git and Docker. Never connects to the existing deployment.
"""
import argparse
from contextlib import nullcontext
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import platform
import re
import runpy
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from uuid import uuid4


REFERENCE_CPUS = 4
APP_MEMORY, DB_MEMORY = '4g', '2g'
GIB = 1024 ** 3
MIN_MEMORY = 8 * GIB
FULL_MEMORY = 12 * GIB
MIN_FREE_STORAGE = 40 * GIB
CGROUP_FILES = (
    'cpuset.cpus.effective', 'cpu.max', 'memory.max', 'memory.swap.max', 'cpu.stat', 'memory.events',
    'io.stat', 'cpu.pressure', 'memory.pressure', 'io.pressure',
)


def cpu_set(value):
    cpus = set()
    for group in value.split(','):
        first, _, last = group.partition('-')
        cpus.update(range(int(first), int(last or first) + 1))
    return cpus


def container_snapshot(container, cpus, memory, cpu_quota=REFERENCE_CPUS, shared_memory=MIN_MEMORY):
    raw = docker('exec', container, 'sh', '-ec',
                 'for name do printf "@@%s\\n" "$name"; cat "/sys/fs/cgroup/$name"; done',
                 'snapshot', *CGROUP_FILES)
    data = {}
    for section in raw.split('@@')[1:]:
        name, _, value = section.partition('\n')
        data[name] = value.strip()
    if set(data) != set(CGROUP_FILES):
        raise RuntimeError('Container cgroup snapshot is incomplete')
    if cpu_set(data['cpuset.cpus.effective']) != cpu_set(cpus) or int(data['memory.max']) != memory:
        raise RuntimeError('Container cgroup allocation differs from the requested allocation')
    quota, period = data['cpu.max'].split()
    if quota == 'max' or int(quota) != cpu_quota * int(period):
        raise RuntimeError('Container CPU quota differs from the requested allocation')
    if data['memory.swap.max'] != '0':
        raise RuntimeError('Container swap is enabled')
    pid = int(docker('inspect', '--format', '{{.State.Pid}}', container))
    if pid <= 0:
        raise RuntimeError('Container process is absent from the host cgroup hierarchy')
    data['host_cgroup_limits'] = host_cgroup_limits(membership=Path(f'/proc/{pid}/cgroup'))
    groups = data['host_cgroup_limits']
    leaf = next(iter(groups))
    if leaf == '.' or groups[leaf].get('cpu.max') != data['cpu.max'] or groups[leaf].get('memory.max') != data['memory.max']:
        raise RuntimeError('Host cgroup lookup does not identify the container limits')
    check_host_cgroup_limits({name: limits for name, limits in groups.items() if name != leaf}, shared_memory)
    return data


def host_cgroup_limits(root=Path('/sys/fs/cgroup'), membership=Path('/proc/self/cgroup')):
    group = next((line[3:] for line in membership.read_text().splitlines()
                  if line.startswith('0::')), None)
    if group is None:
        raise RuntimeError('Use a Linux host with cgroup v2')
    current = root / group.lstrip('/')
    if not current.is_dir():
        raise RuntimeError('Host cgroup path is not visible')
    limits = {}
    for directory in (current, *current.parents):
        if directory != root and root not in directory.parents:
            break
        controls = {}
        for name in ('cpu.max', 'memory.max'):
            try:
                controls[name] = (directory / name).read_text().strip()
            except FileNotFoundError:
                # The root or a subtree with a disabled controller can omit these files.
                continue
        limits[str(directory.relative_to(root))] = controls
    return limits


def check_host_cgroup_limits(limits, minimum_memory=MIN_MEMORY, minimum_cpus=REFERENCE_CPUS):
    for group, controls in limits.items():
        quota, period = controls.get('cpu.max', 'max 100000').split()
        if quota != 'max' and int(quota) < minimum_cpus * int(period):
            raise RuntimeError(f'Host cgroup {group} CPU quota is below {minimum_cpus} CPUs')
        memory = controls.get('memory.max', 'max')
        if memory != 'max' and int(memory) < minimum_memory:
            raise RuntimeError(f'Host cgroup {group} memory limit is below {minimum_memory // GIB} GiB')


def host_pressure():
    return {name: Path(f'/proc/pressure/{name}').read_text().strip()
            for name in ('cpu', 'memory', 'io')}


def hash_evidence(out):
    entries = []
    for path in sorted(out.iterdir()):
        if path.is_file() and path.name != 'SHA256SUMS':
            with path.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            entries.append(f'{digest}  {path.name}\n')
    (out / 'SHA256SUMS').write_text(''.join(entries), encoding='utf-8')


def interrupted(_signum, _frame):
    raise KeyboardInterrupt


def checked(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def capture(*args, timeout=60):
    return checked(*args, stdout=subprocess.PIPE, text=True, encoding='utf-8', timeout=timeout).stdout.strip()


def docker(*args):
    return capture('docker', *args)


def capture_database(password, *args):
    return checked('docker', *args, env={**os.environ, 'POSTGRES_PASSWORD': password},
                   stdout=subprocess.PIPE, text=True, encoding='utf-8', timeout=60).stdout.strip()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


SCRIPT_DIR = Path(__file__).resolve().parent
EVIDENCE = runpy.run_path(str(SCRIPT_DIR / 'linux-performance-evidence.py'))
POSTGRES = EVIDENCE['POSTGRES']


def publication_bridge(*args):
    return runpy.run_path(str(SCRIPT_DIR / 'linux-performance-bridge.py'))['bridge'](*args)


def engine_info():
    context = os.environ.get('DOCKER_CONTEXT')
    endpoint = os.environ.get('DOCKER_HOST')
    if context or not endpoint:
        context = context or docker('context', 'show')
        endpoint = json.loads(docker('context', 'inspect', context))[0]['Endpoints']['docker']['Host']
    if not endpoint.startswith('unix:///'):
        raise RuntimeError('Use a local Linux Docker Unix socket')
    os.environ.pop('DOCKER_CONTEXT', None)
    os.environ['DOCKER_HOST'] = endpoint
    connection = HTTPConnection('localhost', timeout=15)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as transport:
            transport.settimeout(15)
            transport.connect(endpoint.removeprefix('unix://'))
            connection.sock = transport
            connection.request('GET', '/info')
            with connection.getresponse() as response:
                if response.status != 200:
                    raise RuntimeError(f'Docker /info returned HTTP {response.status}')
                engine = json.loads(response.read(1024 * 1024))
    except PermissionError:
        raise RuntimeError('Docker Unix socket is inaccessible to this process') from None
    except (OSError, HTTPException, ValueError) as exc:
        raise RuntimeError(f'Docker Engine allocation unavailable ({type(exc).__name__})') from None
    finally:
        connection.close()
    if engine['OSType'] != 'linux' or engine['CgroupVersion'] != '2':
        raise RuntimeError('Use a local Linux Docker engine with cgroup v2')
    return endpoint, engine


def preflight(metadata, cpuset, directory, minimum_memory):
    if platform.system() != 'Linux':
        raise RuntimeError('Controlled qualification requires Linux')
    metadata.update(host_pressure_at_preflight=host_pressure(),
                    host_online_cpus=Path('/sys/devices/system/cpu/online').read_text().strip(),
                    host_cgroup_limits=host_cgroup_limits())
    memory = (line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())
    fields = {'MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree'}
    metadata['host_memory_kib'] = {key: int(value.split()[0]) for key, value in memory if key in fields}
    metadata['minimum_memory_bytes'] = minimum_memory
    problems = metadata['preflight_blockers'] = []
    if not re.fullmatch(r'\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*', cpuset):
        raise RuntimeError('Use a Linux CPU list, such as 0-3')
    cpus = cpu_set(cpuset)
    online = cpu_set(metadata['host_online_cpus'])
    affinity = set(metadata['host_affinity'])
    if len(online) < REFERENCE_CPUS:
        problems.append(f'Linux kernel exposes {len(online)} online CPUs ({metadata["host_online_cpus"]}); four required')
    elif len(affinity) < REFERENCE_CPUS:
        problems.append(f'Process affinity exposes {len(affinity)} CPUs ({sorted(affinity)}); four required')
    elif len(cpus) != REFERENCE_CPUS or not cpus <= affinity & online:
        problems.append('Requested CPU set must contain four online CPUs in process affinity')
    if metadata['host_memory_kib']['MemTotal'] * 1024 < minimum_memory:
        problems.append(f'Linux memory is below {minimum_memory // GIB} GiB')
    try:
        check_host_cgroup_limits(metadata['host_cgroup_limits'], minimum_memory)
    except RuntimeError as exc:
        problems.append(str(exc))
    if metadata['host_free_storage_bytes'] < MIN_FREE_STORAGE:
        problems.append('Evidence filesystem has less than 40 GiB free')
    if minimum_memory == FULL_MEMORY and len(os.fsencode(directory / 'probe-aaaaaaaa' / 'bridge.sock')) >= 108:
        problems.append('Use a shorter evidence-root path for the private renderer socket')
    try:
        endpoint, engine = engine_info()
        metadata.update(docker_engine_cpus=engine['NCPU'], docker_engine_memory_bytes=engine['MemTotal'],
                        docker_version=engine['ServerVersion'], docker_root=engine['DockerRootDir'],
                        docker_storage_driver=engine['Driver'],
                        docker_architecture={'x86_64': 'amd64', 'aarch64': 'arm64'}.get(
                            engine['Architecture'], engine['Architecture']))
        if engine['NCPU'] < REFERENCE_CPUS:
            problems.append('Docker exposes fewer than four CPUs')
        # Linux reports usable RAM after kernel reservation. Size the allocation
        # above the stated minimum if the reported usable amount falls below it.
        if engine['MemTotal'] < minimum_memory:
            problems.append(f'Docker exposes less than {minimum_memory // GIB} GiB RAM')
        # statvfs needs only search permission. Probe the first accessible parent
        # only when it is on the same mount (mount evidence recorded below).
        mounts = Path('/proc/self/mountinfo').read_text().splitlines()
        for field, path in (('evidence', directory), ('docker', Path(engine['DockerRootDir']))):
            candidates = [mount for mount in mounts if path.is_relative_to(Path(mount.split()[4].replace('\\040', ' ')))]
            mount = max(candidates, key=lambda row: len(row.split()[4]))
            mount_path = Path(mount.split()[4].replace('\\040', ' '))
            metadata[f'{field}_mount'] = mount
            try:
                free = shutil.disk_usage(path).free
            except PermissionError:
                if path.is_symlink() or mount_path == path:
                    raise
                free = shutil.disk_usage(mount_path).free
            metadata[f'{field}_free_storage_bytes'] = free
            if free < MIN_FREE_STORAGE:
                problems.append(f'{field.capitalize()} filesystem has less than 40 GiB free')
    except (RuntimeError, OSError, subprocess.CalledProcessError, KeyError) as exc:
        problems.append(str(exc) if isinstance(exc, RuntimeError) else f'Docker allocation unavailable ({type(exc).__name__})')
    if minimum_memory == FULL_MEMORY and os.getuid() == 0:
        problems.append('Full suite requires a dedicated nonroot Docker operator')
    if minimum_memory == FULL_MEMORY and not shutil.which('openssl'):
        problems.append('Full suite requires openssl for the private TLS fixture')
    if problems:
        raise RuntimeError(' | '.join(problems))
    return endpoint


def build_image(revision, tag, renderer=False):
    with tempfile.TemporaryDirectory(prefix='muk-perf-context-') as temp:
        archive = Path(temp) / 'input.tar'
        checked('git', 'archive', '--format=tar', f'--output={archive}',
                revision if renderer else f'{revision}:backend')
        options = ['-f', 'deploy/renderer/Dockerfile'] if renderer else []
        with archive.open('rb') as stream:
            checked('docker', 'build', '--pull', *options, '-t', tag, '-', stdin=stream)
    return docker('image', 'inspect', '--format', '{{.Id}}', tag)


def probe_runtime(component, image, cpus, token):
    identity = json.loads(docker('image', 'inspect', '--format', '{{json .}}', image))
    entry, args = 'postgres', ['--version']
    if component != 'postgres':
        entry = 'python'
        args = ['-c', '''
import importlib.metadata
import json
from pathlib import Path
import platform
import subprocess
import sys

components = {"python": platform.python_version(),
              "packages": {dist.metadata["Name"]: dist.version for dist in importlib.metadata.distributions()}}
if sys.argv[1] == "renderer":
    components["node"] = subprocess.check_output(["node", "--version"], text=True).strip()
    app = Path("/app/apps/admin-web")
    lock = json.loads((app / "node_modules/.package-lock.json").read_text())
    components["npm_packages"] = {
        name: json.loads((app / name / "package.json").read_text())["version"]
        for name in lock["packages"]
    }
print(json.dumps(components))
''', component]
    name = f'muk-perf-probe-{token}-{component}'
    memory = APP_MEMORY if component == 'app' else DB_MEMORY
    try:
        output = docker('run', '--rm', '--pull', 'never', '--name', name, '--network', 'none',
                        '--cpuset-cpus', cpus, '--cpus', '4', '--memory', memory, '--memory-swap', memory,
                        '--entrypoint', entry, image, *args)
    except (KeyboardInterrupt, OSError, subprocess.SubprocessError):
        subprocess.run(['docker', 'rm', '-f', '-v', name], capture_output=True, timeout=60)
        raise
    values = {'version': output} if component == 'postgres' else json.loads(output)
    if 'packages' in values:
        normalize = EVIDENCE['normalized_name']
        values['packages'] = {normalize(name): version for name, version in values['packages'].items()}
    return {**values, 'image': identity['Id'], 'architecture': identity['Architecture'], 'os': identity['Os']}


def wait_for_database(db_id):
    for _ in range(90):
        ready = subprocess.run(['docker', 'exec', db_id, 'pg_isready', '-h', '127.0.0.1',
                                '-U', 'muk_perf_ci', '-d', 'muk_perf_ci'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        if ready.returncode == 0:
            return
        time.sleep(1)
    raise RuntimeError('Disposable database did not become ready')


def workload_environment(workload, password, directory, renderer):
    env = {'DJANGO_DEBUG': '1', 'DJANGO_SECRET_KEY': secrets.token_hex(32),
           'DJANGO_ALLOWED_HOSTS': '127.0.0.1', 'POSTGRES_DB': 'muk_perf_ci',
           'POSTGRES_USER': 'muk_perf_ci', 'POSTGRES_PASSWORD': password,
           'POSTGRES_HOST': '127.0.0.1', 'PERF_DISPOSABLE_DATABASE': 'muk_perf_ci',
           'PERF_PROFILE': 'scale', 'PERF_SERVER_CONFIG': '4x4', 'PERF_GIN_FASTUPDATE': 'off',
           'GITHUB_ACTIONS': 'true', 'GITHUB_SHA': workload['source_commit'],
           'PYTHONPATH': '/app:/app/tests'}
    if workload['matched_comparison'] or (workload['duration_seconds'] and workload['lane'] != 'original-120s'):
        env.update(PERF_OPS_ATTRIBUTION='1', PERF_OPS_OCCUPANCY='1')
    if workload['duration_seconds']:
        env.update(PERF_OPS_DURATION=str(workload['duration_seconds']),
                   PERF_PUBLICATION_MIXED='1', PERF_PUBLICATION_ENDURANCE='1',
                   MUK_MAGAZINE_SIMULATION='1', MUK_GATEWAY_REAL_RENDER_IMAGE=renderer,
                   MUK_RENDER_ARTIFACT_ROOT=str(directory / 'custody'),
                   PERF_PUBLICATION_SCRATCH=str(directory / 'scratch'),
                   PERF_BRIDGE_SOCKET=str(directory / 'bridge.sock'),
                   PATH=f'{directory}/tools:/usr/local/bin:/usr/bin:/bin')
        if workload['lane'] != 'original-120s':
            env['PERF_ADVISORY_TIMING'] = '1'
    if workload['backup_overlap']:
        env['PERF_DR_BACKUP'] = '1'
    if workload['private_https']:
        env.update(TRUST_HTTPS_PROXY='1', PERF_QUEUE_DETAIL='1', PERF_HTTPS_CERT=str(directory / 'tls.crt'),
                   PERF_HTTPS_KEY=str(directory / 'tls.key'))
    return env


def prepare_publication(directory, private_https):
    for name in ('custody', 'scratch', 'tools'):
        (directory / name).mkdir(mode=0o700)
    tool = directory / 'tools' / 'bridge.py'
    shutil.copy2(SCRIPT_DIR / 'linux-performance-bridge.py', tool)
    for name in ('pg_dump', 'pg_restore'):
        (tool.parent / name).symlink_to('bridge.py')
    (directory / 'manage.py').symlink_to('/app/manage.py')
    if private_https:
        checked('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                '-subj', '/CN=127.0.0.1', '-addext', 'subjectAltName=IP:127.0.0.1',
                '-keyout', str(directory / 'tls.key'), '-out', str(directory / 'tls.crt'),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        (directory / 'tls.key').chmod(0o600)


def snapshot(app, db, cpus, shared_memory):
    return {'host_pressure': host_pressure(),
            'app': container_snapshot(app, cpus, 4 * GIB, shared_memory=shared_memory),
            'db': container_snapshot(db, cpus, 2 * GIB, shared_memory=shared_memory)}


def run_arm(workload, result, *, token, out, cpus, db_image, app_image, renderer, endpoint,
            shared_memory=MIN_MEMORY):
    index = result['replicate']
    db_name, app_name = (f'muk-perf-{service}-{token}-{index}' for service in ('db', 'app'))
    created = []
    app_id = None
    password = secrets.token_hex(24)
    prefix = out / f'run-{index}'
    publication = bool(workload['duration_seconds'])
    with tempfile.TemporaryDirectory(dir=out.parent, prefix='arm-') as scratch:
        directory = Path(scratch)
        try:
            created.append(db_name)
            db_id = capture_database(password, 'run', '-d', '--name', db_name, '--network', 'none',
                                     '--cpuset-cpus', cpus, '--cpus', '4', '--memory', DB_MEMORY,
                                     '--memory-swap', DB_MEMORY, '--shm-size', '256m',
                                     '--env', 'POSTGRES_DB=muk_perf_ci', '--env', 'POSTGRES_USER=muk_perf_ci',
                                     '--env', 'POSTGRES_PASSWORD', db_image)
            wait_for_database(db_id)
            env = workload_environment(workload, password, directory, renderer)
            args = ['create', '--name', app_name, '--network', f'container:{db_id}', '--cpuset-cpus', cpus,
                    '--cpus', '4', '--memory', APP_MEMORY, '--memory-swap', APP_MEMORY,
                    '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true']
            workdir = '/tmp'
            entry = 'python /app/performance_qualification.py'
            service = nullcontext()
            if publication:
                prepare_publication(directory, workload['private_https'])
                workdir = str(directory)
                args += ['--mount', f'type=bind,src={directory},dst={directory}',
                         '--user', f'{os.getuid()}:{os.getgid()}']
                entry = 'python "$PWD/tools/bridge.py"'
                result['renderer_snapshots'] = []

                def observe(container):
                    result['renderer_snapshots'].append({
                        'container_id': container, **container_snapshot(container, cpus, 2 * GIB, 2, shared_memory),
                    })

                service = publication_bridge(directory, db_id, renderer, cpus, Path('backend/isolated_renderer.py'),
                                             workload['backup_overlap'], endpoint, observe)
            for key in env:
                args += ['--env', key]
            created.append(app_name)
            app = subprocess.run(['docker', *args, '--workdir', workdir, app_image, 'sh', '-c',
                                  'while [ ! -f /tmp/qualification-start ]; do sleep 0.1; done; '
                                  f'python /app/manage.py migrate --noinput && {entry}; '
                                  'echo "$?" > /tmp/qualification-exit; exec sleep infinity'],
                                 env={**os.environ, **env}, capture_output=True, text=True, timeout=60)
            if app.returncode:
                raise RuntimeError('Disposable application container creation failed')
            app_id = app.stdout.strip()
            with service:
                docker('start', app_id)
                result['before'] = snapshot(app_id, db_id, cpus, shared_memory)
                docker('exec', app_id, 'mkfifo', '/tmp/qualification-exit')
                docker('exec', app_id, 'touch', '/tmp/qualification-start')
                completion = checked('docker', 'exec', app_id, 'cat', '/tmp/qualification-exit',
                                     capture_output=True, text=True, timeout=1800 + workload['duration_seconds'])
                result['exit_code'] = int(completion.stdout)
                result['after'] = snapshot(app_id, db_id, cpus, shared_memory)
            result['oom_killed'] = any(
                dict(line.split() for line in result['after'][name]['memory.events'].splitlines()).get('oom_kill') != '0'
                for name in ('app', 'db'))
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            result['error'] = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        finally:
            try:
                if app_id:
                    with prefix.with_suffix('.log').open('wb') as stream:
                        logs = subprocess.run(['docker', 'logs', app_id], stdout=stream,
                                              stderr=subprocess.STDOUT, timeout=60)
                    if logs.returncode:
                        result.setdefault('error', 'Could not collect application log evidence')
                    for source, destination in [('performance-results.json', prefix.with_suffix('.json')),
                                                ('https-results.json', out / f'run-{index}-https.json')]:
                        if source == 'https-results.json' and not workload['private_https']:
                            continue
                        copied = subprocess.run(['docker', 'cp', f'{app_id}:{workdir}/{source}', str(destination)],
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
                        if copied.returncode:
                            result.setdefault('error', f'Could not collect {source} evidence')
            finally:
                for name in reversed(created):
                    try:
                        cleanup = subprocess.run(['docker', 'rm', '-f', '-v', name], capture_output=True,
                                                 text=True, timeout=60)
                        if cleanup.returncode and f'No such container: {name}' not in cleanup.stderr:
                            result['cleanup_failed'] = True
                    except (OSError, subprocess.SubprocessError):
                        result['cleanup_failed'] = True
        if result.get('cleanup_failed'):
            raise RuntimeError('Container cleanup failed; inspect the uniquely named qualification containers')
        if 'error' in result:
            return
        try:
            report = EVIDENCE['read_json'](prefix.with_suffix('.json'))
            transport = EVIDENCE['read_json'](out / f'run-{index}-https.json') if workload['private_https'] else None
        except (OSError, ValueError):
            result['error'] = 'Missing or incomplete workload evidence'
            return
        passed = (not result['oom_killed'] and (not publication or len(result['renderer_snapshots']) >= 4)
                  and EVIDENCE['report_passed'](report, workload, result['exit_code'], transport))
        result['status'] = 'pass' if passed else 'fail'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', required=True, help='Exact candidate commit')
    parser.add_argument('--preflight', action='store_true', help='Check resources without starting containers')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--compare', action='store_true', help='Run baseline/candidate scale arms in ABBA order')
    modes.add_argument('--scale-only', action='store_true', help='Run the three scale arms only')
    modes.add_argument('--verify', type=Path, help='Verify a complete suite manifest and raw evidence offline')
    parser.add_argument('--cpuset', default='0-3', help='Four logical Linux CPU IDs')
    parser.add_argument('--evidence-root', type=Path, help='Private evidence directory outside this repository')
    args = parser.parse_args()
    commit = args.commit
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        parser.error('Use an exact 40-character commit SHA')
    if args.verify:
        if args.preflight or args.evidence_root:
            parser.error('Verification is an offline operation')
        passed = EVIDENCE['verify_bundle'](args.verify, commit)
        print('Controlled suite evidence verified' if passed else 'Controlled suite evidence rejected')
        return 0 if passed else 1
    if not args.evidence_root:
        parser.error('--evidence-root is required for execution or preflight')
    root = Path(capture('git', 'rev-parse', '--show-toplevel')).resolve()
    os.chdir(root)
    if capture('git', 'rev-parse', 'HEAD') != commit:
        raise RuntimeError('Candidate must match the full commit SHA at HEAD')
    if not args.preflight and capture('git', 'status', '--porcelain', '--untracked-files=no'):
        raise RuntimeError('Commit tracked changes before qualification')
    mode = 'compare' if args.compare else 'scale' if args.scale_only else 'suite'
    workloads = EVIDENCE['plan'](commit, mode)
    if args.compare and len({arm['source_commit'] for arm in workloads}) != 2:
        raise RuntimeError('The comparison requires distinct candidate and baseline commits')
    revisions = list(dict.fromkeys(arm['source_commit'] for arm in workloads))
    for revision in revisions:
        if capture('git', 'cat-file', '-t', revision) != 'commit':
            raise RuntimeError('All revisions must resolve to exact commit objects')
    evidence_root = args.evidence_root.resolve()
    if evidence_root == root or root in evidence_root.parents or any(c in str(evidence_root) for c in ',\n'):
        raise RuntimeError('Use a private evidence directory outside this repository with no commas or newlines')
    token = uuid4().hex[:16]
    out = evidence_root / f'{commit[:12]}-{token}'
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    print(f'Evidence: {out}', flush=True)
    manifest = out / 'summary.json'
    metadata = {'schema': 2, 'source_commit': commit, 'mode': mode, 'workloads': workloads,
                'environment': 'controlled-linux-docker', 'host_release': platform.release(),
                'wsl': 'microsoft' in platform.release().lower(),
                'host_affinity': sorted(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else [],
                'cpuset': args.cpuset, 'cpu_count': REFERENCE_CPUS, 'app_memory': APP_MEMORY,
                'db_memory': DB_MEMORY, 'db_shm': '256m', 'postgres_image': POSTGRES,
                'host_free_storage_bytes': shutil.disk_usage(out).free, 'minimum_free_storage_bytes': MIN_FREE_STORAGE,
                'results': [], 'status': 'inconclusive'}
    tags = []
    lock = None
    try:
        shared_memory = FULL_MEMORY if mode == 'suite' else MIN_MEMORY
        endpoint = preflight(metadata, args.cpuset, evidence_root, shared_memory)
        if args.preflight:
            metadata['status'] = 'preflight-passed'
            return 0
        import fcntl

        lock = os.open(f'/tmp/muk-linux-qualification-{os.getuid()}.lock',
                       os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('Another controlled qualification is active for this operator') from None
        checked('docker', 'pull', POSTGRES)
        db_image = metadata['postgres_image_id'] = docker('image', 'inspect', '--format', '{{.Id}}', POSTGRES)
        metadata['app_images'], metadata['renderer_images'] = {}, {}
        for revision in revisions:
            tag = f'muk-perf-local:{token}-{revision[:12]}'
            tags.append(tag)
            metadata['app_images'][revision] = build_image(revision, tag)
        if mode == 'suite':
            tag = f'muk-perf-renderer:{token}'
            tags.append(tag)
            metadata['renderer_images'][commit] = build_image(commit, tag, renderer=True)
            metadata['source_inputs'] = EVIDENCE['source_inputs'](commit)
            metadata['runtime'] = {component: probe_runtime(component, image, args.cpuset, token)
                                   for component, image in (
                                       ('postgres', db_image),
                                       ('app', metadata['app_images'][commit]),
                                       ('renderer', metadata['renderer_images'][commit]),
                                   )}
            if not EVIDENCE['runtime_matches'](metadata, metadata['source_inputs']):
                raise RuntimeError('Measured runtime versions differ from the exact source dependency pins')
        write_json(manifest, metadata)
        for index, workload in enumerate(workloads, 1):
            print(f'Qualification {index}/{len(workloads)} {workload["lane"]} at {workload["source_commit"]}', flush=True)
            revision = workload['source_commit']
            result = {'replicate': index, 'workload': workload, 'status': 'inconclusive'}
            metadata['results'].append(result)
            try:
                run_arm(workload, result, token=token, out=out, cpus=args.cpuset, db_image=db_image,
                        app_image=metadata['app_images'][revision], renderer=metadata['renderer_images'].get(revision),
                        endpoint=endpoint, shared_memory=shared_memory)
            finally:
                write_json(manifest, metadata)
        statuses = {result['status'] for result in metadata['results']}
        metadata['status'] = 'inconclusive' if 'inconclusive' in statuses else 'fail' if 'fail' in statuses else 'pass'
    except KeyboardInterrupt:
        metadata.update(error='interrupted', status='inconclusive')
        return 130
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        metadata.update(error=str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__, status='inconclusive')
        raise
    finally:
        for tag in tags:
            try:
                removed = subprocess.run(['docker', 'image', 'rm', tag], capture_output=True, timeout=60)
                if removed.returncode:
                    metadata.setdefault('image_cleanup_failed', []).append(tag)
            except (OSError, subprocess.SubprocessError):
                metadata.setdefault('image_cleanup_failed', []).append(tag)
        write_json(manifest, metadata)
        hash_evidence(out)
        if lock is not None:
            os.close(lock)
        print(f'Summary: {manifest}', flush=True)
    if metadata['status'] != 'pass':
        return 1
    if mode == 'suite' and not EVIDENCE['verify_bundle'](out, commit):
        metadata.update(status='inconclusive', error='Completed bundle failed offline verification')
        write_json(manifest, metadata)
        hash_evidence(out)
        raise RuntimeError(metadata['error'])
    return 0


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, interrupted)
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        print(f'Qualification stopped: {exc if isinstance(exc, RuntimeError) else type(exc).__name__}', file=sys.stderr)
        sys.exit(1)
