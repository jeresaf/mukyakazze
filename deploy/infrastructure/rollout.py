"""Explicit, review-bound rollout stages for a dedicated Linux web host."""
import argparse
from datetime import UTC, datetime, timedelta
import fcntl
import hashlib
from ipaddress import ip_address
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess

from artifacts import DIGEST, file_digest, require, security_review, verify
from monitor import probe
from storage import qualify

ROOT = Path(__file__).resolve().parents[2]
DOCKER = ['docker', 'compose']
PROFILE_KIND = {'admin': 'postgres', 'preview': 'coordinated_custody'}
TRUST_ROOT = Path('/etc/mukyakazze/trust')
SSH_PATH = re.compile(r'[A-Za-z0-9_.-]{1,128}\Z')
SOCKET_TARGETS = {
    'backend': {'/run/muk-db-ca', '/run/muk-verification', '/run/muk-render-artifacts'},
    'migrate': {'/run/muk-db-ca'},
    'admin': {'/etc/nginx/templates/default.conf.template', '/run/muk-tls'},
}


def capture(argv):
    return subprocess.run(argv, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout


def execute(argv):
    # Never print a rendered environment or application command diagnostics.
    subprocess.run(argv, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def private(path):
    real = path.resolve(strict=True)
    require(path == real and not real.is_relative_to(ROOT)
            and not real.stat().st_mode & (stat.S_IWGRP | stat.S_IWOTH), 'Expected a canonical protected operator path')
    return real


def signed(path, key):
    private(path)
    private(key)
    sig = private(path.with_suffix(path.suffix + '.sig'))
    execute(['openssl', 'dgst', '-sha256', '-verify', str(key), '-signature', str(sig), str(path)])
    return json.loads(path.read_bytes())


def command(args):
    files = ['compose.production.yaml', 'compose.production.images.yaml', 'compose.production.storage.yaml']
    if args.profile == 'preview':
        files.append('compose.render-gateway.yaml')
    # Disable interpolation from inherited MUK overrides at entry below.
    return [*DOCKER, '--project-directory', str(ROOT), '--env-file', str(private(args.environment)),
            '-p', 'mukyakazze-production', '--profile', 'ops',
            *(token for file in files for token in ('-f', str(ROOT / file)))]


def configuration(config, release, profile, verification_path, image_inspect):
    service = config['services']
    require(set(service) == {'backend', 'migrate', 'admin'}, 'Unexpected Compose services')
    require(config['networks']['proxy']['internal'] is True, 'Trusted proxy network must be internal')
    for name, container in service.items():
        expected = release['images']['admin' if name == 'admin' else 'backend']
        image = container['image']
        require(image.endswith('@' + expected['manifest']) and container['pull_policy'] == 'never'
                and not container.get('build'), 'Only verified, preloaded images may run')
        local = image_inspect(image)
        require(local['Id'] == expected['config'] and image in local['RepoDigests'],
                'Preloaded image identity differs from the signed inventory')
        require(not container.get('privileged') and not container.get('network_mode'), 'Unsafe service isolation')
        mounts = {row['target']: row for row in container.get('volumes', ())}
        expected_targets = SOCKET_TARGETS[name].copy()
        if name == 'backend' and profile == 'admin':
            expected_targets.remove('/run/muk-render-artifacts')
        require(set(mounts) == expected_targets and len(mounts) == len(container.get('volumes', ())),
                'Unexpected service mount configuration')
        for target, mount in mounts.items():
            require(mount['type'] == 'bind' and mount.get('read_only', False) == (target != '/run/muk-verification'),
                    'Wrong bind mount access mode')
            if target != '/etc/nginx/templates/default.conf.template':
                private(Path(mount['source']))
        if name != 'admin':
            env = container['environment']
            require(not container.get('ports') and container.get('read_only') is True
                    and env['DJANGO_SETTINGS_MODULE'] == 'config.production'
                    and env['DJANGO_DEBUG'] == '0' and env['MUK_MFA_MODE'] == 'enforced' and env['MUK_MFA_KEYS']
                    and not env.get('MUK_MAGAZINE_SIMULATION') and env['MUK_MAGAZINE_COMPONENT'] == 'web'
                    and env['TRUSTED_LOGIN_PROXY_CIDRS'] == '172.29.73.2/32' and env['TRUST_HTTPS_PROXY'] == '1',
                    'Production security settings are incomplete')
        if name == 'backend':
            require(Path(mounts['/run/muk-verification']['source']) == verification_path
                    and env['TMPDIR'] == '/run/muk-verification'
                    and env.get('MUK_MAGAZINE_OPERATIONS', 'disabled') == ('preview' if profile == 'preview' else 'disabled'),
                    'Storage and mode do not match the reviewed profile')
    runtime, migration = [service[key]['environment'] for key in ('backend', 'migrate')]
    require(runtime['POSTGRES_USER'] != migration['POSTGRES_USER']
            and runtime['POSTGRES_DB'] == migration['POSTGRES_DB']
            and runtime['POSTGRES_HOST'] == migration['POSTGRES_HOST'], 'Database principals or targets differ')
    ports = service['admin']['ports']
    require(len(ports) == 2 and {row['target'] for row in ports} == {80, 443}
            and all(row.get('protocol') == 'tcp' and ip_address(row['host_ip']).is_private
                    and not ip_address(row['host_ip']).is_unspecified for row in ports),
            'Edge ports must bind only an explicit private or loopback address')
    return service['admin']['environment']['MUK_ADMIN_HOST']


def image_inspect(image):
    return json.loads(capture(['docker', 'image', 'inspect', image]))[0]


def preflight(args):
    require(capture(['git', '-C', str(ROOT), 'rev-parse', 'HEAD']).decode().strip() == args.commit,
            'Operate from the exact approved source checkout')
    execute(['git', '-C', str(ROOT), 'diff', '--quiet', 'HEAD', '--'])
    args.bundle = private(args.bundle)
    release = verify(args.bundle, args.commit)
    review = signed(args.security_review, args.security_key)
    security_review(review, release)
    verification_path, = qualify(private(args.storage), 'web')
    compose = command(args)
    unresolved = json.loads(capture([*compose, 'config', '--no-env-resolution', '--format', 'json']))
    env_files = []
    for role in ('backend', 'migrate'):
        entry, = unresolved['services'][role]['env_file']
        path = private(Path(entry['path']))
        require(path.is_file() and not path.stat().st_mode & 0o077, 'Credential env files must be private')
        env_files.append(path)
    require(env_files[0] != env_files[1], 'Separate migration and web credential files are required')
    config = json.loads(capture([*compose, 'config', '--format', 'json']))
    host = configuration(config, release, args.profile, verification_path, image_inspect)
    digest = 'sha256:' + hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    execute([*compose, 'run', '--rm', '--no-deps', '-T', 'backend', 'python', 'manage.py', 'check', '--deploy',
             '--fail-level', 'ERROR'])
    return compose, host, digest


def authorization(args, config_digest):
    require(args.approval and args.owner_key and args.q05 and args.owner_key != args.security_key
            and args.owner_key.read_bytes() != args.security_key.read_bytes(), 'Independent approval keys are required')
    approval = signed(args.approval, args.owner_key)
    require(set(approval) == {'operation', 'source_commit', 'target', 'profile', 'configuration_sha256',
                             'release_sha256', 'q05_sha256', 'backup_key_sha256', 'expires_at',
                             'dispatcher_held', 'schema_compatibility_reviewed', 'apply_authorized'}
            and approval['operation'] in ('install', 'upgrade', 'rollback')
            and approval['source_commit'] == args.commit and approval['target'] == args.target
            and approval['profile'] == args.profile and approval['configuration_sha256'] == config_digest
            and approval['release_sha256'] == file_digest(args.bundle / 'release.json')
            and approval['q05_sha256'] == file_digest(private(args.q05) / 'release.json')
            and (args.profile == 'admin' or approval['dispatcher_held'] is True)
            and approval['schema_compatibility_reviewed'] is True and approval['apply_authorized'] is True,
            'Approval does not bind this change')
    expiry = datetime.fromisoformat(approval['expires_at'])
    now = datetime.now(UTC)
    require(expiry.tzinfo is not None and now < expiry <= now + timedelta(days=7), 'Invalid operator approval window')
    execute(['python3', str(ROOT / 'scripts/release-readiness.py'), str(args.q05),
             '--target', args.target, '--commit', args.commit, '--profile', 'magazine' if args.profile == 'preview' else 'admin'])
    return approval


def backup(args, marker, approval):
    require(args.backup_receipt and args.backup_key and args.backup_key.read_bytes() not in
            (args.owner_key.read_bytes(), args.security_key.read_bytes())
            and approval['backup_key_sha256'] == file_digest(private(args.backup_key)), 'Independent backup receipt required')
    receipt = signed(args.backup_receipt, args.backup_key)
    require(set(receipt) == {'target', 'profile', 'freeze_id', 'kind', 'captured_at', 'verified_at', 'sha256'}
            and receipt['target'] == args.target and receipt['profile'] == args.profile
            and receipt['freeze_id'] == marker['freeze_id'] and receipt['kind'] == PROFILE_KIND[args.profile]
            and DIGEST.fullmatch(receipt['sha256']), 'Backup receipt does not bind the frozen checkpoint')
    captured, verified = (datetime.fromisoformat(receipt[key]) for key in ('captured_at', 'verified_at'))
    require(datetime.fromisoformat(marker['frozen_at']) <= captured <= verified <= datetime.now(UTC)
            and datetime.now(UTC) - captured <= timedelta(hours=24), 'Backup predates the freeze or is stale')


def state_write(path, record):
    staged = path.with_suffix('.pending')
    with staged.open('w', encoding='utf-8') as handle:
        json.dump(record, handle)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(staged, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def operations(args, compose, host, digest):
    approval = authorization(args, digest)
    root = private(args.state)
    require(root.is_dir() and not root.stat().st_mode & 0o077, 'Operator state must be private')
    state = root / 'maintenance.json'
    with (root / 'rollout.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        marker = json.loads(state.read_bytes()) if state.exists() else None
        if args.action == 'freeze':
            require(marker is None, 'Existing maintenance checkpoint')
            execute([*compose, 'stop', '--timeout', '180', 'admin', 'backend'])
            marker = {'target': args.target, 'profile': args.profile, 'freeze_id': secrets.token_hex(16),
                      'frozen_at': datetime.now(UTC).isoformat(), 'migrated_for': None}
            state_write(state, marker)
            print(json.dumps(marker))
            return
        require(marker and marker['target'] == args.target and marker['profile'] == args.profile,
                'No matching maintenance checkpoint')
        backup(args, marker, approval)
        if args.action == 'migrate':
            require(approval['operation'] in ('install', 'upgrade') and marker['migrated_for'] is None,
                    'Migration stage not authorized')
            execute([*compose, 'run', '--rm', '--no-deps', '-T', 'migrate'])
            marker['migrated_for'] = args.commit
            state_write(state, marker)
            print('Migration finished. Reapply and verify the approved runtime ACLs before startup.')
            return
        require(approval['operation'] == 'rollback' or marker['migrated_for'] == args.commit, 'Migration checkpoint missing')
        try:
            execute([*compose, 'run', '--rm', '--no-deps', '-T', 'backend', 'python', 'manage.py', 'migrate', '--check'])
            execute([*compose, 'run', '--rm', '--no-deps', '-T', 'backend', 'python', 'manage.py', 'magazine_health',
                     *(['--inventory'] if args.profile == 'preview' else [])])
            execute([*compose, 'up', '--wait', '--no-build', '--pull', 'never', '-d', 'backend', 'admin'])
            probe(host, args.https_port, args.https_ca, 7 * 86400)
        except Exception:
            execute([*compose, 'stop', '--timeout', '180', 'admin', 'backend'])
            raise
        state_write(root / 'last-completed.json', {**marker, 'source_commit': args.commit,
                                                   'operation': approval['operation'], 'completed_at': datetime.now(UTC).isoformat()})
        state.unlink()
        print('Verified private HTTPS startup. Dispatcher resumption remains a separate operation.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('check', 'freeze', 'migrate', 'start'))
    parser.add_argument('--commit', required=True)
    parser.add_argument('--target', required=True)
    parser.add_argument('--profile', choices=PROFILE_KIND, required=True)
    for option in ('bundle', 'environment', 'storage', 'security-review', 'security-key'):
        parser.add_argument('--' + option, type=Path, required=True)
    for option in ('approval', 'owner-key', 'q05', 'backup-receipt', 'backup-key', 'state'):
        parser.add_argument('--' + option, type=Path)
    parser.add_argument('--https-ca')
    parser.add_argument('--https-port', default=443, type=int)
    args = parser.parse_args()
    try:
        require(SSH_PATH.fullmatch(args.target), 'Invalid target label')
        require(not any(key.startswith('MUK_') or key.startswith('COMPOSE_') or key in ('DOCKER_HOST', 'DOCKER_CONTEXT')
                        for key in os.environ), 'Clear deployment overrides and use the dedicated local Docker context')
        for label, key in (('security', args.security_key), ('release-owner', args.owner_key), ('backup', args.backup_key)):
            if key is not None:
                expected = TRUST_ROOT / (label + '.pem')
                require(key == expected and private(key).stat().st_uid == 0
                        and private(TRUST_ROOT).stat().st_uid == 0, 'Use independently provisioned host trust keys')
        compose, host, digest = preflight(args)
        if args.action == 'check':
            print(json.dumps({'configuration_sha256': digest, 'target': args.target, 'profile': args.profile}))
        else:
            require(args.state is not None, 'Operator state directory is required')
            operations(args, compose, host, digest)
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        parser.exit(1, 'Infrastructure operation refused or failed. Inspect private operator diagnostics.\n')


if __name__ == '__main__':
    main()
