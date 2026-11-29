"""Linux operator-only, bounded render queue. No DB, web server, credentials or publication."""
import argparse
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from uuid import uuid4

MAX_BUNDLE = 74 * 1024 * 1024
MAX_OUTPUT = 256 * 1024 * 1024
MAX_JOBS = 20
DIGEST = re.compile(r'[0-9a-f]{64}')
IMAGE_ID = re.compile(r'sha256:[0-9a-f]{64}')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest_file(path, limit):
    require(path.is_file() and not path.is_symlink(), 'Missing regular file')
    digest = sha256(); size = 0
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b''):
            size += len(data)
            require(size <= limit, 'File size limit exceeded')
            digest.update(data)
    return size, digest.hexdigest()


def write_state(job, state):
    tmp = job / '.state.tmp'
    with tmp.open('w', encoding='utf-8') as stream:
        json.dump(state, stream, sort_keys=True); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
    os.replace(tmp, job/'state.json')


def read_state(job):
    return json.loads((job/'state.json').read_text(encoding='utf-8'))


@contextmanager
def queue_lock(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(root.is_dir() and root.stat().st_uid == os.getuid() and not root.stat().st_mode & 0o077,
            'Queue root must be private and owned by the operator')
    with (root/'.lock').open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def jobs(root):
    return sorted((p for p in root.iterdir() if p.is_dir() and not p.is_symlink()
                   and re.fullmatch(r'[0-9a-f]{32}', p.name)), key=lambda p: p.stat().st_mtime_ns)


def submit(root, source, expected):
    require(DIGEST.fullmatch(expected), 'Expected trusted bundle SHA-256')
    with queue_lock(root):
        require(len(jobs(root)) < MAX_JOBS, 'Queue custody limit reached; archive reviewed jobs first')
        job = root/uuid4().hex
        job.mkdir(mode=0o700)
        try:
            digest = sha256(); size = 0
            with source.open('rb') as inp, (job/'input.zip').open('xb') as out:
                for data in iter(lambda: inp.read(1024*1024), b''):
                    size += len(data)
                    require(size <= MAX_BUNDLE, 'Bundle size limit exceeded')
                    digest.update(data); out.write(data)
            require(size > 0 and digest.hexdigest() == expected, 'Bundle digest mismatch')
            (job/'input.zip').chmod(0o400)
            (job/'output').mkdir(mode=0o700)
            state = {'id':job.name,'state':'QUEUED','bundle_sha256':expected,'size_bytes':size}
            write_state(job,state)
            return state
        except BaseException:
            shutil.rmtree(job)
            raise


def verify_output(job, state):
    output = job/'output'/'artifacts'
    require(output.is_dir() and not output.is_symlink(), 'Missing output directory')
    manifest_path = output/'manifest.json'
    size, manifest_hash = digest_file(manifest_path, 128*1024)
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    count = manifest.get('page_count')
    require(manifest.get('schema') == 'mukyakazze.magazine.export/1'
            and manifest.get('purpose') == 'INTERNAL_EDITORIAL_PREVIEW'
            and manifest.get('bundle_sha256') == state['bundle_sha256']
            and DIGEST.fullmatch(manifest.get('snapshot_sha256',''))
            and type(count) is int and 5 <= count <= 60, 'Invalid export manifest')
    names = {'magazine.html','magazine.pdf','caption.txt','geometry.json'} | {f'page-{i:02}.png' for i in range(1,count+1)}
    entries = manifest['files']
    require(len(entries) == len(names) and {entry['path'] for entry in entries} == names
            and {p.name for p in output.iterdir()} == names | {'manifest.json'}, 'Invalid output inventory')
    total = 0
    for entry in entries:
        size, digest = digest_file(output/entry['path'], MAX_OUTPUT-total)
        require(size > 0 and size == entry['size_bytes'] and digest == entry['sha256'], 'Output integrity mismatch')
        total += size
    return {'manifest_sha256':manifest_hash,'snapshot_sha256':manifest['snapshot_sha256'],'page_count':count,'output_bytes':total}


def docker(*args, timeout=30):
    return subprocess.run(['docker',*args], check=True, capture_output=True, text=True, timeout=timeout).stdout.strip()


def verify_local_engine():
    require(not os.getenv('DOCKER_HOST') and not os.getenv('DOCKER_CONTEXT'), 'Use a selected local Docker context, without overrides')
    endpoint = json.loads(docker('context','inspect',docker('context','show')))[0]['Endpoints']['docker']['Host']
    require(endpoint.startswith('unix://') and docker('info','--format','{{.OSType}}') == 'linux', 'Linux local Docker engine required')
    require(os.getuid() != 0, 'Run queue as a dedicated nonroot operator')


def render_container(job, state, image):
    require(IMAGE_ID.fullmatch(image), 'Use an exact local image ID, not a mutable tag')
    require(',' not in str(job) and '\n' not in str(job), 'Unsupported queue path')
    verify_local_engine()
    require(docker('image','inspect','--format','{{.Id}}',image)==image, 'Local renderer image not found')
    # A unique CID is persisted before starting; no automatic retry after interruption.
    # Only the frozen file and private output directory are mounted, never the queue root.
    state['container_id'] = 'UNKNOWN'; write_state(job,state)
    cid = docker('create','--pull','never','--name','muk-render-'+job.name,
        '--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true',
        '--user',f'{os.getuid()}:{os.getgid()}','--init','--cpus','2','--memory','2g','--memory-swap','2g',
        '--pids-limit','256','--shm-size','256m','--tmpfs','/tmp:rw,nosuid,nodev,size=768m',
        '--mount',f'type=bind,src={job/"input.zip"},dst=/input.zip,readonly',
        '--mount',f'type=bind,src={job/"output"},dst=/output',image,
        '/input.zip','/output/artifacts','--bundle-sha256',state['bundle_sha256'])
    require(DIGEST.fullmatch(cid), 'Invalid container identifier')
    state['container_id'] = cid; write_state(job,state)
    try:
        inspect = json.loads(docker('inspect',cid))[0]
        cfg = inspect['HostConfig']
        require(cfg['NetworkMode']=='none' and cfg['ReadonlyRootfs'] and not cfg['Privileged']
                and cfg['Memory']==2*1024**3 and cfg['NanoCpus']==2_000_000_000
                and cfg['PidsLimit']==256 and inspect['Image']==image, 'Unexpected renderer isolation configuration')
        # Discard renderer stdout/stderr, which may contain internal content or paths.
        subprocess.run(['docker','start','-a',cid],check=True,timeout=360,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        result = json.loads(docker('inspect',cid))[0]['State']
        require(result['ExitCode']==0 and not result['OOMKilled'] and not result['Running'], 'Renderer failed')
    finally:
        # If cleanup fails, preserve RUNNING and CID for manual investigation.
        docker('rm','-f','-v',cid)
        state.pop('container_id'); write_state(job,state)


def run_next(root, image, renderer=render_container):
    require(IMAGE_ID.fullmatch(image), 'Use an exact local image ID')
    with queue_lock(root):
        inventory = jobs(root)
        require(not any(read_state(j)['state']=='RUNNING' for j in inventory), 'Interrupted job requires operator investigation; no automatic retry')
        queued = [j for j in inventory if read_state(j)['state']=='QUEUED']
        if not queued:
            return None
        job = queued[0]; state = read_state(job)
        state.update(state='RUNNING',image_id=image); write_state(job,state)
        try:
            require(digest_file(job/'input.zip',MAX_BUNDLE)==(state['size_bytes'],state['bundle_sha256']), 'Queued input changed')
            renderer(job,state,image)
            state.update(verify_output(job,state),state='SUCCEEDED')
        except Exception as exc:
            if 'container_id' in state:
                # Never mark failed/retry until an operator resolves the exact container.
                state['error']='CONTAINER_CLEANUP_OR_EXECUTION_UNCERTAIN'
            else:
                state.update(state='FAILED',error=type(exc).__name__)
        write_state(job,state)
        return state


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--queue',required=True,type=Path)
    sub = parser.add_subparsers(dest='command',required=True)
    put = sub.add_parser('submit'); put.add_argument('bundle',type=Path); put.add_argument('--bundle-sha256',required=True)
    run = sub.add_parser('run-next'); run.add_argument('--image-id',required=True)
    sub.add_parser('status')
    args = parser.parse_args(); root = args.queue.resolve()
    try:
        if args.command == 'submit':
            result = submit(root,args.bundle,args.bundle_sha256)
        elif args.command == 'run-next':
            result = run_next(root,args.image_id)
        else:
            with queue_lock(root):
                result = [read_state(j) for j in jobs(root)]
        print(json.dumps(result,sort_keys=True))
        return 1 if args.command=='run-next' and result and result['state']!='SUCCEEDED' else 0
    except (OSError, ValueError, subprocess.SubprocessError, KeyError) as exc:
        print('Queue operation refused: '+(str(exc) if type(exc) is ValueError else type(exc).__name__),file=sys.stderr)
        return 1


if __name__=='__main__':
    sys.exit(main())
