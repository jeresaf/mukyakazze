#!/usr/bin/env bash
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && -d ${RUNNER_TEMP:?} ]]
work=$(mktemp -d "$RUNNER_TEMP/muk-07b-storage.XXXXXXXX")
paths=(verification backup custody scratch)
cleanup() {
    for vol in "${paths[@]}"; do
        if mountpoint -q "$work/$vol"; then sudo umount "$work/$vol"; fi
    done
    if [[ $work == "$RUNNER_TEMP"/muk-07b-storage.* ]]; then rm -rf -- "$work"; fi
}
trap cleanup EXIT
for vol in "${paths[@]}"; do
    mkdir "$work/$vol"
    truncate -s 48M "$work/$vol.img"
    mkfs.ext4 -q -m 0 -N 128 "$work/$vol.img"
    sudo mount -o loop,nodev,nosuid,noexec "$work/$vol.img" "$work/$vol"
done
python3 - "$work" "$(id -u)" "$(id -g)" <<'PY'
import json, pathlib, sys
root, uid, gid = pathlib.Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
for role, volumes in {'web':['verification'], 'backup':['backup'], 'dispatcher':['custody','scratch']}.items():
    data = {vol:dict(path=str(root/vol/'data' if vol=='custody' else root/vol),uid=uid,gid=gid,mode='2750' if vol=='custody' else '0700',
                     max_bytes=48*1024**2,max_inodes=512,min_free_bytes=1024**2,min_free_inodes=4)
            for vol in volumes}
    (root/(role+'.json')).write_text(json.dumps(data))
PY
for role in web backup dispatcher; do
    sudo python3 deploy/infrastructure/storage.py "$role" "$work/$role.json" --initialize
    sudo python3 deploy/infrastructure/storage.py "$role" "$work/$role.json" --initialize
    python3 deploy/infrastructure/storage.py "$role" "$work/$role.json"
done
for volume in "$work/scratch" "$work/backup" "$work/custody/data" "$work/verification"; do
python3 - "$volume" <<'PY'
import errno, fcntl, os, pathlib, subprocess, sys
root = pathlib.Path(sys.argv[1])
keep = root/'existing'
keep.write_bytes(b'check retained data')
with keep.open('rb') as file:
    fcntl.flock(file, fcntl.LOCK_EX)
    child = subprocess.run(['flock', '-n', str(keep), 'true'])
    assert child.returncode == 1
assert subprocess.run(['flock', '-n', str(keep), 'true']).returncode == 0

disk = root/'disk-probe'
try:
    with disk.open('xb') as handle:
        capacity = os.statvfs(root)
        try:
            os.posix_fallocate(handle.fileno(), 0, (capacity.f_bavail+1)*capacity.f_frsize)
        except OSError as exc:
            assert exc.errno == errno.ENOSPC
        else:
            raise AssertionError('Block capacity exceeded')
finally:
    disk.unlink()
limit = os.statvfs(root).f_favail
assert 0 < limit <= 512
for index in range(limit+1):
    try:
        (root/f'inode-{index}').touch(exist_ok=False)
    except OSError as exc:
        assert exc.errno == errno.ENOSPC and index == limit
        break
else:
    raise AssertionError('Inode capacity exceeded')
assert keep.read_bytes() == b'check retained data'
print('POSIX mount ownership, competing access, block and inode exhaustion verified.')
PY
done
