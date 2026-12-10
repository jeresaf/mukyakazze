"""Linux Docker launcher shared by the operator queue and gateway dispatcher."""
import json
import os
import re
import subprocess

IMAGE_ID = re.compile(r'sha256:[0-9a-f]{64}')
CONTAINER_ID = re.compile(r'[0-9a-f]{64}')
NAME = re.compile(r'muk-render-[0-9a-f]{32}')
LABEL = 'org.mukyakazze.render-job'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def cli_environment():
    return {key: os.environ[key] for key in ('PATH', 'HOME', 'DOCKER_CONFIG') if key in os.environ}


def docker(*args):
    return subprocess.run(['docker', *args], check=True, capture_output=True, text=True,
                          env=cli_environment(), timeout=30).stdout.strip()


def verify_local_engine():
    require(not os.getenv('DOCKER_HOST') and not os.getenv('DOCKER_CONTEXT'),
            'Use a selected local Docker context, without overrides')
    endpoint = json.loads(docker('context', 'inspect', docker('context', 'show')))[0]['Endpoints']['docker']['Host']
    require(endpoint.startswith('unix://') and docker('info', '--format', '{{.OSType}}') == 'linux',
            'Linux local Docker engine required')
    require(os.getuid() != 0, 'Run rendering as a dedicated nonroot user')


def render_container(name, input_path, output, digest, image, container_changed, before_start=None, *,
                     publication_candidate=False, qualification_cpuset=None, qualification_observer=None,
                     qualification_finished=None, qualification_cpus=None):
    require(IMAGE_ID.fullmatch(image), 'Use an exact local image ID, not a mutable tag')
    require(NAME.fullmatch(name) and all(',' not in str(path) and '\n' not in str(path)
                                        for path in (input_path, output)), 'Unsupported renderer name or path')
    verify_local_engine()
    require(qualification_cpus is None or (os.getenv('GITHUB_ACTIONS') == 'true'
            and os.getenv('PERF_DISPOSABLE_DATABASE') == 'muk_perf_ci'
            and os.getenv('POSTGRES_DB') == 'muk_perf_ci' and qualification_cpus in (1, 2)),
            'Renderer quota override requires disposable hosted qualification')
    cpus = 2 if qualification_cpus is None else qualification_cpus
    require(docker('image', 'inspect', '--format', '{{.Id}}', image) == image, 'Local renderer image not found')
    container_changed('UNKNOWN')
    cid = docker('create', '--pull', 'never', '--name', name, '--label', f'{LABEL}={name}',
                 '--log-driver', 'none',
                 '--network', 'none', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true',
                 '--user', f'{os.getuid()}:{os.getgid()}', '--init', '--cpus', str(cpus), '--memory', '2g',
                 *(['--cpuset-cpus', qualification_cpuset] if qualification_cpuset else []),
                 '--memory-swap', '2g', '--pids-limit', '256', '--shm-size', '256m',
                 '--tmpfs', '/tmp:rw,nosuid,nodev,size=768m',
                 '--mount', f'type=bind,src={input_path},dst=/input.zip,readonly',
                 '--mount', f'type=bind,src={output},dst=/output', image,
                 '/input.zip', '/output/artifacts', '--bundle-sha256', digest,
                 *(['--publication-candidate'] if publication_candidate else []))
    require(CONTAINER_ID.fullmatch(cid), 'Invalid container identifier')
    try:
        container_changed(cid)
        inspect = json.loads(docker('inspect', cid))[0]
        cfg = inspect['HostConfig']
        mounts = {(entry['Type'], entry['Source'], entry['Destination'], entry['RW'])
                  for entry in inspect['Mounts'] if entry['Type'] != 'tmpfs'}
        require(cfg['NetworkMode'] == 'none' and cfg['ReadonlyRootfs'] and not cfg['Privileged']
                and cfg['Memory'] == cfg['MemorySwap'] == 2 * 1024**3 and cfg['NanoCpus'] == cpus * 1_000_000_000
                and cfg['PidsLimit'] == 256 and cfg['ShmSize'] == 256 * 1024**2 and cfg['CapDrop'] == ['ALL']
                and cfg['Init'] and cfg['LogConfig']['Type'] == 'none'
                and cfg['Tmpfs'] == {'/tmp': 'rw,nosuid,nodev,size=768m'}
                and 'no-new-privileges:true' in (cfg['SecurityOpt'] or [])
                and inspect['Config']['User'] == f'{os.getuid()}:{os.getgid()}' and inspect['Image'] == image
                and mounts == {('bind', str(input_path), '/input.zip', False), ('bind', str(output), '/output', True)},
                'Unexpected renderer isolation configuration')
        if qualification_cpuset:
            require(cfg['CpusetCpus'] == qualification_cpuset, 'Unexpected renderer CPU set')
        if before_start is not None:
            before_start()
        docker('start', cid)
        if qualification_observer:
            qualification_observer(cid)
        subprocess.run(['docker', 'wait', cid], check=True, timeout=360,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=cli_environment())
        result = json.loads(docker('inspect', cid))[0]['State']
        require(result['ExitCode'] == 0 and not result['OOMKilled'] and not result['Running'], 'Renderer failed')
        if qualification_finished:
            qualification_finished(result)
    finally:
        # Leave ownership uncertain until the daemon confirms removal.
        docker('rm', '-f', '-v', cid)
        container_changed(None)


def reconcile_container(name, image):
    require(NAME.fullmatch(name) and IMAGE_ID.fullmatch(image), 'Invalid recovery identity')
    verify_local_engine()
    for cid in docker('ps', '-a', '--no-trunc', '--filter', f'name=^/{name}$', '--format', '{{.ID}}').splitlines():
        require(CONTAINER_ID.fullmatch(cid), 'Invalid recovery container identifier')
        inspect = json.loads(docker('inspect', cid))[0]
        require(inspect['Name'] == '/' + name and inspect['Image'] == image
                and (inspect['Config']['Labels'] or {}).get(LABEL) == name, 'Recovery container ownership mismatch')
        docker('rm', '-f', '-v', cid)
