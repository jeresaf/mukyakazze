#!/usr/bin/env python3
"""Private Unix socket for a qualification arm's renderer and database tools."""
import array
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import socketserver
import subprocess
import sys
from threading import Thread

PACKET = 8192
SNAPSHOT = re.compile(r'--snapshot=[0-9a-fA-F-]{1,80}')
RESTORE_DB = re.compile(r'--dbname=muk_custody_restore_overlap_[0-9a-f]{12}')
DUMP = ['--no-password', '--format=custom']
RESTORE = ['--no-password', '--exit-on-error', '--single-transaction', '--no-owner', '--no-privileges']


def pg_command(request):
    args = request['args']
    if request['action'] == 'pg_dump' and len(args) == 3 and args[:2] == DUMP and SNAPSHOT.fullmatch(args[2]):
        return 'muk_perf_ci', args
    if request['action'] == 'pg_restore' and len(args) == 6 and args[:5] == RESTORE and RESTORE_DB.fullmatch(args[5]):
        return args[5].removeprefix('--dbname='), args
    raise ValueError('Unexpected database tool invocation')


def renderer_paths(root, request):
    source = Path(request['input'])
    output = Path(request['output'])
    if (source.name != 'input.zip' or output != source.with_name('output')
            or not source.resolve(strict=True).is_relative_to(root)
            or not output.resolve(strict=True).is_relative_to(root)
            or source.resolve() != source or output.resolve() != output
            or not source.is_file() or not output.is_dir()):
        raise ValueError('Unexpected renderer paths')
    return source, output


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        connection = self.request
        connection.settimeout(120)
        fds = array.array('i')
        try:
            raw, ancillary, flags, _ = connection.recvmsg(
                PACKET, socket.CMSG_SPACE(2 * fds.itemsize), socket.MSG_CMSG_CLOEXEC)
            for level, kind, data in ancillary:
                if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                    fds.frombytes(data[:len(data) - len(data) % fds.itemsize])
            if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
                raise ValueError('Truncated bridge request')
            request = json.loads(raw)
            if request['action'] == 'render' and not fds:
                self.render(request)
            elif len(fds) == 2 and self.server.backup:
                database, args = pg_command(request)
                interactive = ['-i'] if request['action'] == 'pg_restore' else []
                subprocess.run(['docker', 'exec', *interactive, '-e', f'PGDATABASE={database}',
                                '-e', 'PGUSER=muk_perf_ci', self.server.database, request['action'], *args],
                               stdin=fds[0], stdout=fds[1], stderr=subprocess.DEVNULL, check=True, timeout=90)
            else:
                raise ValueError('Unexpected bridge operation')
            connection.sendall(b'ok')
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
            try:
                connection.sendall(b'failed')
            except OSError:
                pass
        finally:
            for fd in fds:
                os.close(fd)

    def render(self, request):
        server = self.server
        source, output = renderer_paths(server.root, request)
        if (request['image'] != server.image or not re.fullmatch(r'[0-9a-f]{64}', request['digest'])
                or type(request['publication']) is not bool):
            raise ValueError('Unexpected renderer identity')

        def before_start():
            self.request.sendall(b'authorize')
            if self.request.recv(PACKET) != b'authorized':
                raise ValueError('Render authorization failed')

        def changed(container):
            self.request.sendall(b'uncertain' if container is not None else b'cleared')

        server.renderer.render_container(request['name'], source, output, request['digest'],
                                         server.image, changed, before_start,
                                         publication_candidate=request['publication'],
                                         qualification_cpuset=server.cpuset,
                                         qualification_observer=server.observe)


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    socket_type = socket.SOCK_SEQPACKET


@contextmanager
def bridge(directory, database, image, cpuset, renderer_path, backup, endpoint, observe):
    spec = importlib.util.spec_from_file_location('qualification_renderer', renderer_path)
    renderer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(renderer)
    # The normal renderer requires an unprivileged caller and selects its own Docker
    # context. This adapter uses the exact local engine already checked by the runner.
    def docker(*args):
        env = renderer.cli_environment()
        env['DOCKER_HOST'] = endpoint
        return subprocess.run(['docker', *args], env=env, check=True, capture_output=True,
                              text=True, timeout=30).stdout.strip()

    renderer.docker = docker
    renderer.cli_environment = lambda: {'PATH': os.environ['PATH'], 'DOCKER_HOST': endpoint}

    def verify_engine():
        if os.getuid() == 0:
            raise ValueError('Run controlled rendering as a nonroot operator')

    renderer.verify_local_engine = verify_engine
    path = directory / 'bridge.sock'
    with Server(str(path), Handler) as server:
        os.chmod(path, 0o600)
        server.root, server.database, server.image = directory, database, image
        server.cpuset, server.renderer, server.backup, server.observe = cpuset, renderer, backup, observe
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield
        finally:
            server.shutdown()
            thread.join()


def connect(request, fds=()):
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        connection.settimeout(480)
        connection.connect(os.environ['PERF_BRIDGE_SOCKET'])
        ancillary = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', fds))] if fds else []
        connection.sendmsg([json.dumps(request).encode()], ancillary)
    except BaseException:
        connection.close()
        raise
    return connection


def render(name, input_path, output, digest, image, container_changed, before_start=None, *, publication_candidate=False):
    with connect({'action': 'render', 'name': name, 'input': str(input_path), 'output': str(output),
                  'digest': digest, 'image': image, 'publication': publication_candidate}) as connection:
        while True:
            response = connection.recv(PACKET)
            if response == b'authorize':
                if before_start:
                    before_start()
                connection.sendall(b'authorized')
            elif response in (b'uncertain', b'cleared'):
                container_changed('UNKNOWN' if response == b'uncertain' else None)
            elif response == b'ok':
                return
            else:
                raise OSError('Qualification renderer failed')


def client():
    tool = Path(sys.argv[0]).name
    if tool in ('pg_dump', 'pg_restore'):
        with connect({'action': tool, 'args': sys.argv[1:]}, (0, 1)) as connection:
            return 0 if connection.recv(PACKET) == b'ok' else 1
    import isolated_renderer
    isolated_renderer.render_container = render
    import performance_qualification
    if cert := os.getenv('PERF_HTTPS_CERT'):
        from performance_https import proxy

        with proxy(performance_qualification.PORT, cert, os.environ['PERF_HTTPS_KEY'], 'https-results.json') as port:
            os.environ['PERF_HTTPS_PORT'] = str(port)
            performance_qualification.main()
    else:
        performance_qualification.main()
    return 0


if __name__ == '__main__':
    sys.exit(client())
