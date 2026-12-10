"""Loopback-only TLS reverse proxy for the controlled synthetic benchmark."""
from collections import Counter, defaultdict
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import ssl
from threading import Lock, Thread
from time import monotonic

HOP_HEADERS = {'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
               'te', 'trailer', 'transfer-encoding', 'upgrade'}
CHUNK_SIZE = 256 * 1024


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def setup(self):
        super().setup()
        self.connection.settimeout(180)
        self.upstream = HTTPConnection('127.0.0.1', self.server.upstream_port, timeout=180)
        self.served = 0
        self.upstream_socket = None

    def finish(self):
        try:
            super().finish()
        finally:
            self.upstream.close()

    def log_message(self, *_args):
        pass

    def forward(self):
        admitted = monotonic()
        headers = {name: value for name, value in self.headers.items()
                   if name.lower() not in HOP_HEADERS | {'host', 'x-forwarded-proto'}}
        headers['Host'] = '127.0.0.1'
        headers['X-Forwarded-Proto'] = 'https'
        body = self.rfile.read(int(headers.get('Content-Length', 0))) if 'Content-Length' in headers else None
        if self.upstream.sock is None:
            self.upstream.connect()
        upstream_socket = self.upstream.sock
        upstream_reused = upstream_socket is self.upstream_socket
        sent = monotonic()
        self.upstream.request(self.command, self.path, body, headers)
        response = self.upstream.getresponse()
        first_byte = monotonic()
        chunked = response.getheader('Content-Length') is None and response.status not in (204, 304)
        self.send_response_only(response.status)
        for name, value in response.getheaders():
            if name.lower() not in HOP_HEADERS | {'x-fixture-proxy-upstream-reused', 'x-fixture-proxy-admission-ms',
                                                  'x-fixture-proxy-upstream-first-byte-ms'}:
                self.send_header(name, value)
        self.send_header('X-Fixture-Proxy-Upstream-Reused', str(int(upstream_reused)))
        self.send_header('X-Fixture-Proxy-Admission-Ms', f'{(sent - admitted) * 1000:.3f}')
        self.send_header('X-Fixture-Proxy-Upstream-First-Byte-Ms', f'{(first_byte - sent) * 1000:.3f}')
        if chunked:
            self.send_header('Transfer-Encoding', 'chunked')
        self.end_headers()
        while block := response.read(CHUNK_SIZE):
            if chunked:
                self.wfile.write(f'{len(block):x}\r\n'.encode() + block + b'\r\n')
            else:
                self.wfile.write(block)
        if chunked:
            self.wfile.write(b'0\r\n\r\n')
        with self.server.lock:
            self.server.counts['served'] += 1
            self.server.counts['downstream_reused'] += self.served > 0
            self.server.counts['upstream_reused'] += upstream_reused
            population = self.server.timings['reused' if upstream_reused else 'first']
            population['admission_ms'].append((sent - admitted) * 1000)
            population['upstream_first_byte_ms'].append((first_byte - sent) * 1000)
        self.upstream_socket = upstream_socket
        self.served += 1

    do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = forward


class Server(ThreadingHTTPServer):
    def handle_error(self, *_args):
        with self.lock:
            self.counts['errors'] += 1


@contextmanager
def proxy(port, cert, key, output):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    with Server(('127.0.0.1', 0), Handler) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        server.upstream_port = port
        server.lock, server.counts = Lock(), Counter()
        server.timings = defaultdict(lambda: defaultdict(list))
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()
            with server.lock:
                Path(output).write_text(json.dumps({'counts': server.counts, 'timings': server.timings}) + '\n')


def client_connection(port, cert):
    return HTTPSConnection('127.0.0.1', port, timeout=180, context=ssl.create_default_context(cafile=cert))
