"""Run full-scale acceptance repetitions or alternating scale comparisons on an isolated local Linux Docker engine.

Requires Python 3.11+, Git and Docker. Never connects to the existing deployment.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import runpy
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from uuid import uuid4


REPETITIONS = 3
REFERENCE_CPUS = 4
POSTGRES = 'postgres:17@sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9'
BASELINE = '876c67c556342eed5f9be38735cb7f799e27d87a'
APP_MEMORY, DB_MEMORY = '4g', '2g'
GIB = 1024 ** 3
MIN_MEMORY = 8 * GIB
MIN_FREE_STORAGE = 40 * GIB
CGROUP_FILES = (
    'cpuset.cpus.effective', 'cpu.max', 'memory.max', 'cpu.stat', 'memory.events',
    'io.stat', 'cpu.pressure', 'memory.pressure', 'io.pressure',
)


def cpu_set(value):
    cpus = set()
    for group in value.split(','):
        first, _, last = group.partition('-')
        cpus.update(range(int(first), int(last or first) + 1))
    return cpus


def container_snapshot(container, cpus, memory):
    data = {name: docker('exec', container, 'cat', f'/sys/fs/cgroup/{name}')
            for name in CGROUP_FILES}
    if cpu_set(data['cpuset.cpus.effective']) != cpu_set(cpus) or int(data['memory.max']) != memory:
        raise RuntimeError('Container cgroup allocation differs from the requested allocation')
    quota, period = data['cpu.max'].split()
    if quota == 'max' or int(quota) != REFERENCE_CPUS * int(period):
        raise RuntimeError('Container CPU quota differs from the requested allocation')
    return data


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


def capture(*args):
    return checked(*args, stdout=subprocess.PIPE, text=True, encoding='utf-8').stdout.strip()


def docker(*args):
    return capture('docker', *args)


def capture_database(password, *args):
    return checked('docker', *args, env={**os.environ, 'POSTGRES_PASSWORD': password},
                   stdout=subprocess.PIPE, text=True, encoding='utf-8').stdout.strip()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', required=True, help='Exact candidate commit at HEAD')
    parser.add_argument('--preflight', action='store_true', help='Check resources without starting containers')
    parser.add_argument('--compare', action='store_true', help='Run baseline/candidate in ABBA order')
    parser.add_argument('--cpuset', default='0-3', help='Four logical Linux CPU IDs')
    parser.add_argument('--evidence-root', type=Path, required=True)
    args = parser.parse_args()
    root = Path(capture('git', 'rev-parse', '--show-toplevel')).resolve()
    os.chdir(root)
    commit = args.commit
    if not re.fullmatch(r'[0-9a-f]{40}', commit) or capture('git', 'rev-parse', 'HEAD') != commit:
        raise RuntimeError('Candidate must match the full commit SHA at HEAD')
    if not args.preflight and capture('git', 'status', '--porcelain', '--untracked-files=no'):
        raise RuntimeError('Commit tracked changes before qualification')
    order = [BASELINE, commit, commit, BASELINE] if args.compare else [commit] * REPETITIONS
    if args.compare and commit == BASELINE:
        raise RuntimeError('The comparison requires distinct candidate and baseline commits')
    for revision in set(order):
        if capture('git', 'cat-file', '-t', revision) != 'commit':
            raise RuntimeError('All revisions must resolve to exact commit objects')
    evidence_root = args.evidence_root.resolve()
    if evidence_root == root or root in evidence_root.parents:
        raise RuntimeError('Evidence directory must be outside the repository')
    token = uuid4().hex[:16]
    out = evidence_root / f'{commit[:12]}-{token}'
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    print(f'Evidence: {out}', flush=True)
    manifest = out / 'summary.json'
    metadata = {'source_commit': commit, 'comparison': args.compare, 'order': order, 'host_release': platform.release(),
                'wsl': 'microsoft' in platform.release().lower(),
                'host_affinity': sorted(os.sched_getaffinity(0)), 'cpuset': args.cpuset,
                'app_memory': APP_MEMORY, 'db_memory': DB_MEMORY, 'db_shm': '256m',
                'postgres_image': POSTGRES, 'host_free_storage_bytes': shutil.disk_usage(out).free,
                'minimum_free_storage_bytes': MIN_FREE_STORAGE, 'profile': 'scale',
                'server': '4x4', 'gin_fastupdate': 'off', 'results': [],
                'scale_passed': False, 'status': 'inconclusive'}
    evaluate = runpy.run_path(str(Path(__file__).with_name('qualify-controlled-performance.py')))['evaluate']
    tags = {}
    try:
        metadata['host_pressure_at_preflight'] = host_pressure()
        memory_fields = {'MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree'}
        memory = (line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())
        metadata['host_memory_kib'] = {key: int(value.split()[0]) for key, value in memory
                                       if key in memory_fields}
        if not re.fullmatch(r'\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*', args.cpuset):
            raise RuntimeError('Use a Linux CPU list, such as 0-3')
        cpus = cpu_set(args.cpuset)
        if len(cpus) != REFERENCE_CPUS or not cpus <= os.sched_getaffinity(0):
            raise RuntimeError('Qualification requires four CPUs in the host process affinity')
        if metadata['host_memory_kib']['MemTotal'] * 1024 < MIN_MEMORY:
            raise RuntimeError('Qualification requires at least 8 GiB of host memory')
        if metadata['host_free_storage_bytes'] < MIN_FREE_STORAGE:
            raise RuntimeError('Evidence filesystem has less than 40 GiB free')
        context = os.environ.get('DOCKER_CONTEXT')
        endpoint = os.environ.get('DOCKER_HOST')
        if context or not endpoint:
            context = context or docker('context', 'show')
            endpoint = json.loads(docker('context', 'inspect', context))[0]['Endpoints']['docker']['Host']
        if not endpoint.startswith('unix:///'):
            raise RuntimeError('Use a local Linux Docker Unix socket')
        os.environ.pop('DOCKER_CONTEXT', None)
        os.environ['DOCKER_HOST'] = endpoint
        engine = json.loads(docker('info', '--format', '{{json .}}'))
        metadata.update({'docker_engine_cpus': engine['NCPU'], 'docker_engine_memory_bytes': engine['MemTotal'],
                         'docker_version': engine['ServerVersion'], 'docker_root': engine['DockerRootDir']})
        if engine['OSType'] != 'linux' or engine['CgroupVersion'] != '2':
            raise RuntimeError('Use a local Linux Docker engine with cgroup v2')
        if engine['NCPU'] < REFERENCE_CPUS or engine['MemTotal'] < MIN_MEMORY:
            raise RuntimeError('Docker requires at least four CPUs and 8 GiB RAM')
        metadata['docker_free_storage_bytes'] = shutil.disk_usage(engine['DockerRootDir']).free
        if metadata['docker_free_storage_bytes'] < MIN_FREE_STORAGE:
            raise RuntimeError('Docker filesystem has less than 40 GiB free')
        if args.preflight:
            metadata['status'] = 'preflight-passed'
            return 0
        checked('docker', 'pull', POSTGRES)
        db_image = docker('image', 'inspect', '--format', '{{.Id}}', POSTGRES)
        metadata['postgres_image_id'] = db_image
        metadata['app_images'] = {}
        for revision in dict.fromkeys(order):
            tag = f'muk-perf-local:{token}-{revision[:12]}'
            tags[revision] = tag
            # Build only the tracked backend tree from the exact revision.
            with tempfile.TemporaryDirectory(prefix='muk-perf-context-') as temp:
                archive = Path(temp) / 'backend.tar'
                checked('git', 'archive', '--format=tar', f'--output={archive}', f'{revision}:backend')
                with archive.open('rb') as stream:
                    checked('docker', 'build', '--pull', '-t', tag, '-', stdin=stream)
            metadata['app_images'][revision] = docker('image', 'inspect', '--format', '{{.Id}}', tag)
        write_json(manifest, metadata)
        for rep, revision in enumerate(order, 1):
            print(f'Qualification {rep}/{len(order)} at {revision}', flush=True)
            db_name = f'muk-perf-db-{token}-{rep}'
            app_name = f'muk-perf-app-{token}-{rep}'
            created = []
            app_id = None
            app_image = metadata['app_images'][revision]
            password = secrets.token_hex(24)
            result = {'replicate': rep, 'source_commit': revision, 'passed': False, 'status': 'inconclusive'}
            metadata['results'].append(result)
            log = out / f'run-{rep}.log'
            evidence = out / f'run-{rep}.json'
            try:
                # No ports, host binds, pre-existing networks, or named volumes.
                # The app shares only this fresh DB container's network namespace.
                created.append(db_name)
                db_id = capture_database(
                    password, 'run', '-d', '--name', db_name, '--network', 'none',
                    '--cpuset-cpus', args.cpuset, '--cpus', str(REFERENCE_CPUS),
                    '--memory', DB_MEMORY, '--memory-swap', DB_MEMORY, '--shm-size', '256m',
                    '--env', 'POSTGRES_DB=muk_perf_ci', '--env', 'POSTGRES_USER=muk_perf_ci',
                    '--env', 'POSTGRES_PASSWORD', db_image,
                )
                for _ in range(90):
                    ready = subprocess.run(['docker', 'exec', db_id, 'pg_isready', '-h', '127.0.0.1',
                                            '-U', 'muk_perf_ci', '-d', 'muk_perf_ci'],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if ready.returncode == 0:
                        break
                    time.sleep(1)
                else:
                    raise RuntimeError('Disposable database did not become ready')
                env = {'DJANGO_DEBUG': '1', 'DJANGO_SECRET_KEY': secrets.token_hex(32),
                       'DJANGO_ALLOWED_HOSTS': '127.0.0.1', 'POSTGRES_DB': 'muk_perf_ci',
                       'POSTGRES_USER': 'muk_perf_ci', 'POSTGRES_PASSWORD': password,
                       'POSTGRES_HOST': '127.0.0.1', 'PERF_DISPOSABLE_DATABASE': 'muk_perf_ci',
                       'PERF_PROFILE': 'scale', 'PERF_SERVER_CONFIG': '4x4', 'PERF_GIN_FASTUPDATE': 'off',
                       # The existing test guard expects this flag; the manifest explicitly identifies local provenance.
                       'GITHUB_ACTIONS': 'true', 'GITHUB_SHA': revision, 'PYTHONPATH': '/app'}
                app_args = ['create', '--name', app_name, '--network', f'container:{db_id}',
                            '--cpuset-cpus', args.cpuset, '--cpus', str(REFERENCE_CPUS),
                            '--memory', APP_MEMORY, '--memory-swap', APP_MEMORY, '--workdir', '/tmp']
                if args.compare:
                    env.update(PERF_OPS_ATTRIBUTION='1', PERF_OPS_OCCUPANCY='1')
                for key in env:
                    app_args += ['--env', key]
                # Avoid leaking ephemeral test credentials from docker create exceptions.
                created.append(app_name)
                app = subprocess.run(['docker', *app_args, app_image, 'sh', '-c',
                                      'while [ ! -f /tmp/qualification-start ]; do sleep 0.1; done; '
                                      'python /app/manage.py migrate --noinput && '
                                      'python /app/performance_qualification.py; '
                                      'echo "$?" > /tmp/qualification-exit; '
                                      'exec sleep infinity'],
                                     env={**os.environ, **env}, capture_output=True, text=True, encoding='utf-8')
                if app.returncode:
                    raise RuntimeError('Disposable application container creation failed')
                app_id = app.stdout.strip()
                docker('start', app_id)
                result['before'] = {'host_pressure': host_pressure(),
                                    'app': container_snapshot(app_id, args.cpuset, 4 * GIB),
                                    'db': container_snapshot(db_id, args.cpuset, 2 * GIB)}
                docker('exec', app_id, 'mkfifo', '/tmp/qualification-exit')
                docker('exec', app_id, 'touch', '/tmp/qualification-start')
                # One blocking reader avoids spawning Docker exec processes throughout the workload.
                try:
                    completion = checked('docker', 'exec', app_id, 'cat', '/tmp/qualification-exit',
                                         capture_output=True, text=True, timeout=30 * 60)
                except subprocess.TimeoutExpired:
                    raise RuntimeError('Scale workload timed out') from None
                code = int(completion.stdout)
                result['exit_code'] = code
                result['after'] = {'host_pressure': host_pressure(),
                                   'app': container_snapshot(app_id, args.cpuset, 4 * GIB),
                                   'db': container_snapshot(db_id, args.cpuset, 2 * GIB)}
                result['oom_killed'] = any(
                    dict(line.split() for line in result['after'][service]['memory.events'].splitlines())
                    .get('oom_kill', '0') != '0'
                    for service in ('app', 'db')
                )
                copied = subprocess.run(['docker', 'cp', f'{app_id}:/tmp/performance-results.json', str(evidence)],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if copied.returncode == 0:
                    report = json.loads(evidence.read_text(encoding='utf-8'))
                    result['passed'] = (
                        evaluate(report, revision, code) and not result['oom_killed']
                        and report['server'].get('affinity_cpu_count') == REFERENCE_CPUS
                    )
                    result['status'] = 'pass' if result['passed'] else 'fail'
                    result['homogeneous_correctness'] = report.get('correctness_passed')
                    result['homogeneous_latency'] = report.get('latency_targets_met')
                    result['mixed_correctness'] = report.get('mixed', {}).get('correctness_passed')
                    result['mixed_latency'] = report.get('mixed', {}).get('latency_targets_met')
                else:
                    result['error'] = 'Missing workload evidence; inspect run log.'
            except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
                # Only retain type, not command arguments (which may contain synthetic credentials).
                result['error'] = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
            finally:
                try:
                    if app_id:
                        with log.open('wb') as stream:
                            subprocess.run(['docker', 'logs', app_id], stdout=stream, stderr=subprocess.STDOUT)
                finally:
                    for name in reversed(created):
                        cleanup = subprocess.run(
                            ['docker', 'rm', '-f', '-v', name], capture_output=True, text=True,
                        )
                        if cleanup.returncode and f'No such container: {name}' not in cleanup.stderr:
                            result['cleanup_failed'] = True
                            result['passed'] = False
                            result['status'] = 'inconclusive'
                    write_json(manifest, metadata)
            if result.get('cleanup_failed'):
                raise RuntimeError('Container cleanup failed; inspect the uniquely named qualification containers')
        statuses = {r['status'] for r in metadata['results']}
        metadata['status'] = 'inconclusive' if 'inconclusive' in statuses else 'fail' if 'fail' in statuses else 'pass'
        metadata['scale_passed'] = not args.compare and metadata['status'] == 'pass'
    except KeyboardInterrupt:
        metadata['error'] = 'interrupted'
        return 130
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        metadata['error'] = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        raise
    finally:
        for tag in tags.values():
            subprocess.run(['docker', 'image', 'rm', tag], capture_output=True)
        write_json(manifest, metadata)
        hash_evidence(out)
        print(f'Summary: {manifest}', flush=True)
    return 0 if metadata['status'] == 'pass' else 1


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, interrupted)
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f'Qualification stopped: {exc if isinstance(exc, RuntimeError) else type(exc).__name__}', file=sys.stderr)
        sys.exit(1)
