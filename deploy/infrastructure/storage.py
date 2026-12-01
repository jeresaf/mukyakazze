"""Validate and initialize independently bounded Linux filesystems."""
import argparse
import json
import os
from pathlib import Path
import stat
import subprocess

from artifacts import require

ROLES = {'web': {'verification'}, 'dispatcher': {'custody', 'scratch'}, 'backup': {'backup'}}


def layout(path, role):
    records = json.loads(path.read_bytes())
    require(isinstance(records, dict) and set(records) == ROLES[role], 'Missing or unknown storage mount')
    return records


def mount_status(name, record, *, initialize=False):
    require(set(record) == {'path', 'uid', 'gid', 'mode', 'max_bytes', 'max_inodes', 'min_free_bytes',
                            'min_free_inodes'}, 'Malformed storage policy')
    path = Path(record['path'])
    require(path.is_absolute() and path != Path('/') and path == path.resolve(),
            'Expected a canonical storage path')
    mount_path = path.parent if path.name == 'data' and os.path.ismount(path.parent) else path
    require(os.path.ismount(mount_path) and (name != 'custody' or mount_path != path),
            'Expected a dedicated mount with a separate custody data directory')
    mode = int(record['mode'], 8)
    require(mode == (0o2750 if name == 'custody' else 0o700) and type(record['uid']) is int and record['uid'] > 0
            and type(record['gid']) is int and record['gid'] > 0, 'Invalid storage ownership policy')
    info = subprocess.check_output(['findmnt', '--json', '--mountpoint', str(mount_path), '--output', 'TARGET,FSTYPE,OPTIONS'])
    mount, = json.loads(info)['filesystems']
    opts = set(mount['options'].split(','))
    require(mount['target'] == str(mount_path) and mount['fstype'] in ('ext4', 'xfs')
            and {'rw', 'nodev', 'nosuid', 'noexec'} <= opts, 'Unsafe storage filesystem or mount options')
    stats = os.statvfs(mount_path)
    for low, limit, ready, total in (
            ('min_free_bytes', 'max_bytes', stats.f_bavail * stats.f_frsize, stats.f_blocks * stats.f_frsize),
            ('min_free_inodes', 'max_inodes', stats.f_favail, stats.f_files)):
        require(type(record[low]) is int and type(record[limit]) is int
                and 0 < record[low] <= ready <= total <= record[limit], f'Storage capacity guard failed for {name}')
    device = mount_path.stat().st_dev
    st = path.stat() if path.exists() else None
    require((st is not None and path.is_dir() and st.st_dev == device) or (st is None and initialize and path != mount_path),
            'Storage directory is missing or on an unexpected filesystem')
    expected = (record['uid'], record['gid'], mode)
    if st is None or (st.st_uid, st.st_gid, stat.S_IMODE(st.st_mode)) != expected:
        require(initialize and (st is None or not any(entry.name != 'lost+found' for entry in path.iterdir())),
                'Storage ownership differs. Existing custody must be reviewed offline.')
    return path, device, expected


def qualify(policy, role, initialize=False):
    checks = [mount_status(name, record, initialize=initialize) for name, record in layout(policy, role).items()]
    require(len({item[1] for item in checks}) == len(checks), 'Storage paths share a filesystem capacity limit')
    if initialize:
        for path, device, (uid, gid, mode) in checks:
            if not path.exists():
                path.mkdir(mode=0o700)
            current = path.stat()
            require(current.st_dev == device, 'Storage mount changed during provisioning')
            if (current.st_uid, current.st_gid, stat.S_IMODE(current.st_mode)) != (uid, gid, mode):
                os.chown(path, uid, gid)
                path.chmod(mode)
        qualify(policy, role)
    return [path for path, _, _ in checks]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('role', choices=ROLES)
    parser.add_argument('policy', type=Path)
    parser.add_argument('--initialize', action='store_true')
    args = parser.parse_args()
    try:
        paths = qualify(args.policy, args.role, args.initialize)
        print(json.dumps({'role': args.role, 'qualified_mounts': len(paths)}))
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'Storage check failed ({type(exc).__name__}).\n')


if __name__ == '__main__':
    main()
