"""Run three independent full-scale rehearsals on an isolated local Linux Docker engine.

Requires Python 3.10+, Git and Docker. Never connects to the existing deployment.
"""
import json
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import tempfile
import time
from uuid import uuid4


REPETITIONS = 3
APP_CPUS, DB_CPUS = 4, 2
APP_MEMORY, DB_MEMORY = '4g', '2g'
GIB = 1024 ** 3


def checked(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def capture(*args):
    return checked(*args, stdout=subprocess.PIPE, text=True, encoding='utf-8').stdout.strip()


def docker(*args):
    return capture('docker', *args)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def evaluate(report, commit, exit_code):
    """Fail closed if any expected evidence, request count or gate is absent."""
    if not isinstance(report, dict):
        return False
    mixed = report.get('mixed')
    server = report.get('server')
    if not isinstance(mixed, dict) or not isinstance(server, dict):
        return False
    reads = ('statistics', 'listing', 'search', 'date_filter', 'report')
    def check_measurements(measures, expectations):
        if not isinstance(measures, dict):
            return False
        for key, count, status, limit in expectations:
            v = measures.get(key)
            if not isinstance(v, dict):
                return False
            p95 = v.get('p95_ms')
            if not (v.get('requests') == count and v.get('statuses') == {status: count}
                    and v.get('budget_p95_ms') == limit and v.get('budget_met') is True
                    and type(p95) in (int, float) and 0 <= p95 < limit):
                return False
        return True
    return (exit_code == 0 and report.get('source_commit') == commit
            and report.get('profile') == 'scale' and report.get('seed_occurrences') == 50000
            and report.get('concurrent_sessions') == 50
            and server.get('configuration') == '4x4' and server.get('workers') == 4
            and server.get('threads_per_worker') == 4
            and report.get('correctness_passed') is True and report.get('latency_targets_met') is True
            and mixed.get('correctness_passed') is True and mixed.get('latency_targets_met') is True
            and mixed.get('waves_completed') == 7 and mixed.get('expected_requests') == 350
            and check_measurements(report.get('measurements'),
                                   [(k, 100, '200', 500) for k in reads] + [('create', 50, '201', 1000)])
            and check_measurements(mixed.get('measurements'),
                                   [(k, 50, '200', 500) for k in reads] +
                                   [('create', 50, '201', 1000), ('verify', 50, '200', 1000)]))


def main():
    root = Path(capture('git', 'rev-parse', '--show-toplevel')).resolve()
    os.chdir(root)
    if capture('git', 'status', '--porcelain', '--untracked-files=no'):
        raise RuntimeError('Commit or resolve tracked changes before qualification. Untracked files are not used.')
    commit = capture('git', 'rev-parse', 'HEAD')
    if not (root / 'backend' / 'performance_qualification.py').is_file():
        raise RuntimeError('Run from the MUKYAKAZZE repository.')
    # A local engine only. Do not send build data to an unknown remote Docker host.
    endpoint = os.environ.get('DOCKER_HOST')
    if not endpoint:
        context = docker('context', 'show')
        endpoint = json.loads(docker('context', 'inspect', context))[0]['Endpoints']['docker']['Host']
    if not endpoint.startswith(('unix://', 'npipe://')):
        raise RuntimeError('Use a local Linux Docker engine (Unix socket or Windows named pipe).')
    engine = json.loads(docker('info', '--format', '{{json .}}'))
    if engine.get('OSType') != 'linux':
        raise RuntimeError('Switch Docker Desktop to Linux containers.')
    if engine['NCPU'] < APP_CPUS + DB_CPUS or engine['MemTotal'] < 8 * GIB:
        raise RuntimeError('Docker must expose at least 6 logical CPUs and 8 GiB RAM; use dedicated hardware if necessary.')
    token = uuid4().hex[:16]
    out = Path.home() / 'mukyakazze-performance-evidence' / f'{commit[:12]}-{token}'
    out = out.resolve()
    if out == root or root in out.parents:
        raise RuntimeError('Evidence directory must be outside the repository.')
    out.mkdir(parents=True, exist_ok=False)
    print(f'Evidence: {out}', flush=True)
    metadata = {'source_commit': commit, 'environment': 'controlled-local-docker',
                'host_os': platform.system(), 'host_release': platform.release(),
                'architecture': platform.machine(), 'docker_version': engine.get('ServerVersion'),
                'docker_engine_cpus': engine['NCPU'], 'docker_engine_memory_bytes': engine['MemTotal'],
                'app_cpus': APP_CPUS, 'app_memory': APP_MEMORY, 'db_cpus': DB_CPUS,
                'db_memory': DB_MEMORY, 'db_shm': '256m', 'server': '4x4', 'gin_fastupdate': 'off',
                'profile': 'scale', 'repetitions': REPETITIONS,
                'results': [], 'qualified': False}
    manifest = out / 'summary.json'
    write_json(manifest, metadata)
    tag = f'muk-perf-local:{token}'
    built = False
    try:
        # Git archive excludes local .env, workbooks and all untracked source files.
        with tempfile.TemporaryDirectory(prefix='muk-perf-context-') as temp:
            archive = Path(temp) / 'backend.tar'
            checked('git', 'archive', '--format=tar', f'--output={archive}', f'{commit}:backend')
            with archive.open('rb') as stream:
                checked('docker', 'build', '--pull', '-t', tag, '-', stdin=stream)
        built = True
        app_image = docker('image', 'inspect', '--format', '{{.Id}}', tag)
        checked('docker', 'pull', 'postgres:17')
        db_image = docker('image', 'inspect', '--format', '{{.Id}}', 'postgres:17')
        metadata.update({'app_image_id': app_image, 'postgres_image_id': db_image,
                         'postgres_repo_digests': json.loads(docker('image', 'inspect', '--format', '{{json .RepoDigests}}', db_image))})
        write_json(manifest, metadata)
        for rep in range(1, REPETITIONS + 1):
            print(f'Qualification {rep}/{REPETITIONS}', flush=True)
            db_id = app_id = None
            password = secrets.token_hex(24)
            result = {'replicate': rep, 'passed': False}
            metadata['results'].append(result)
            log = out / f'run-{rep}.log'
            evidence = out / f'run-{rep}.json'
            try:
                # No ports, host binds, pre-existing networks, or named volumes.
                # The app shares only this fresh DB container's network namespace.
                db_id = docker('run', '-d', '--name', f'muk-perf-db-{token}-{rep}',
                               '--network', 'none', '--cpus', str(DB_CPUS), '--memory', DB_MEMORY,
                               '--shm-size', '256m', '--env', 'POSTGRES_DB=muk_perf_ci',
                               '--env', 'POSTGRES_USER=muk_perf_ci', '--env', f'POSTGRES_PASSWORD={password}', db_image)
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
                       'GITHUB_ACTIONS': 'true', 'GITHUB_SHA': commit, 'PYTHONPATH': '/app'}
                args = ['create', '--name', f'muk-perf-app-{token}-{rep}', '--network', f'container:{db_id}',
                        '--cpus', str(APP_CPUS), '--memory', APP_MEMORY, '--workdir', '/tmp']
                for key, value in env.items():
                    args += ['--env', f'{key}={value}']
                # Avoid leaking ephemeral test credentials from docker create exceptions.
                app = subprocess.run(['docker', *args, app_image, 'sh', '-ec',
                                      'python /app/manage.py migrate --noinput && python /app/performance_qualification.py'],
                                     capture_output=True, text=True, encoding='utf-8')
                if app.returncode:
                    raise RuntimeError('Disposable application container creation failed')
                app_id = app.stdout.strip()
                with log.open('wb') as stream:
                    subprocess.run(['docker', 'start', '-a', app_id], stdout=stream, stderr=subprocess.STDOUT)
                code = int(docker('inspect', '--format', '{{.State.ExitCode}}', app_id))
                result['exit_code'] = code
                result['oom_killed'] = docker('inspect', '--format', '{{.State.OOMKilled}}', app_id) == 'true'
                copied = subprocess.run(['docker', 'cp', f'{app_id}:/tmp/performance-results.json', str(evidence)],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if copied.returncode == 0:
                    report = json.loads(evidence.read_text(encoding='utf-8'))
                    result['passed'] = evaluate(report, commit, code) and not result['oom_killed']
                    result['homogeneous_correctness'] = report.get('correctness_passed')
                    result['homogeneous_latency'] = report.get('latency_targets_met')
                    result['mixed_correctness'] = report.get('mixed', {}).get('correctness_passed')
                    result['mixed_latency'] = report.get('mixed', {}).get('latency_targets_met')
                else:
                    result['error'] = 'Missing workload evidence; inspect run log.'
            except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
                # Only retain type, not command arguments (which may contain synthetic credentials).
                result['error'] = type(exc).__name__
            finally:
                for cid in (app_id, db_id):
                    if cid:
                        cleanup = subprocess.run(['docker', 'rm', '-f', '-v', cid], stdout=subprocess.DEVNULL)
                        if cleanup.returncode:
                            result['cleanup_failed'] = True
                            result['passed'] = False
                write_json(manifest, metadata)
            print(f"Run {rep}: {'PASS' if result['passed'] else 'FAIL'}", flush=True)
            if result.get('cleanup_failed'):
                raise RuntimeError('Container cleanup failed; inspect the uniquely named qualification containers.')
        metadata['qualified'] = len(metadata['results']) == REPETITIONS and all(r['passed'] for r in metadata['results'])
    finally:
        if built:
            subprocess.run(['docker', 'image', 'rm', tag], stdout=subprocess.DEVNULL)
        write_json(manifest, metadata)
        print(f'Summary: {manifest}', flush=True)
    return 0 if metadata['qualified'] else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f'Qualification stopped: {exc if isinstance(exc, RuntimeError) else type(exc).__name__}', file=sys.stderr)
        sys.exit(1)
