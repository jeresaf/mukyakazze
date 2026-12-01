"""Collect aggregate observations and serve a fixed Prometheus metric schema."""
import argparse
from collections import Counter, defaultdict
from datetime import UTC, datetime
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess
import sys
import tempfile
from time import monotonic, time

SOURCES = ('edge', 'backend', 'database', 'node', 'magazine', 'backup', 'https')
OPERATIONS = ('events', 'reports', 'issues', 'auth', 'artifact-custody', 'receipt', 'health', 'other')
STATUS = ('2xx', '3xx', '4xx', '5xx', 'other')
METRIC = re.compile(r'[a-z][a-z0-9_]{0,75}\Z')
SAFE_ID = re.compile(r'[0-9a-f]{32}\Z')
LOG_LIMIT, SNAPSHOT_LIMIT = 12000, 65536
WINDOW = 60
SQL = """SELECT d.numbackends, d.xact_commit, d.xact_rollback, d.blks_read, d.blks_hit, d.deadlocks,
 d.blk_read_time, d.blk_write_time, w.wal_bytes, EXTRACT(epoch FROM pg_postmaster_start_time()),
 (SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND wait_event_type='Lock'),
 (SELECT coalesce(max(EXTRACT(epoch FROM (now()-xact_start))),0) FROM pg_stat_activity
    WHERE datname=current_database() AND pid<>pg_backend_pid())
 FROM pg_stat_database AS d CROSS JOIN pg_stat_wal AS w WHERE d.datname=current_database()"""
DB_NAMES = ('connections', 'commits', 'rollbacks', 'blocks_read', 'cache_hits', 'deadlocks', 'block_read_ms',
            'block_write_ms', 'wal_bytes', 'started_timestamp', 'lock_waiters', 'oldest_transaction_seconds')
MAG_QUEUE = ('queued', 'running', 'oldest_queued_seconds', 'oldest_running_seconds', 'stale_attempts',
             'failed_last_hour', 'queue_limit', 'completed_last_hour', 'completion_p95_seconds')
MAG_CUSTODY = ('free_bytes', 'filesystem_bytes', 'limit_bytes', 'stored_bytes', 'missing_count', 'orphan_count')
STORES = ('custody', 'scratch', 'verification', 'backup')


def number(value, ceiling=1e20):
    try:
        value = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return value if math.isfinite(value) and 0 <= value <= ceiling else None


def percentile(values, quantile=.95):
    return sorted(values)[math.ceil(len(values) * quantile) - 1] if values else 0


def json_input(stream, limit=SNAPSHOT_LIMIT):
    raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('Oversized sample')
    return json.loads(raw)


def status_group(code):
    code = str(code)
    return code[0]+'xx' if len(code) == 3 and code[0] in '2345' and code.isascii() and code.isdigit() else 'other'


def log_metrics(source, stream, now):
    requests, workers, gauges = Counter(), Counter(), {}
    timing = defaultdict(list)
    expected = 'request' if source == 'backend' else 'edge'
    fields = (('total_ms', 'duration_ms'), ('worker_queue_ms', 'worker_queue_ms'), ('wsgi_headers_ms', 'wsgi_header_ms'),
              ('sql_ms', 'sql_ms'), ('thread_cpu_ms', 'thread_cpu_ms')) if source == 'backend' else (
                  ('total_seconds', 'duration_seconds'), ('upstream_connect_seconds', 'upstream_connect_seconds'),
                  ('upstream_header_seconds', 'upstream_header_seconds'), ('upstream_response_seconds', 'upstream_response_seconds'))
    names = ('duration', 'queue', 'header', 'sql', 'cpu') if source == 'backend' else ('duration', 'connect', 'header', 'response')
    invalid = 0
    for _ in range(LOG_LIMIT):
        line = stream.readline(4097)
        if not line:
            break
        if len(line) > 4096:
            invalid += 1
            continue
        try:
            record = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if not isinstance(record, dict):
            continue
        at = number(record.get('at'))
        if at is None or at < now - WINDOW or at > now + 3:
            continue
        if source == 'backend' and record.get('muk') in ('worker', 'worker_sample'):
            action = record.get('action')
            if action in ('start', 'exit'):
                workers[action] += 1
            ident = number(record.get('worker'), 2**31-1)
            active = number(record.get('active'), 4096)
            waiting = number(record.get('waiting'), 4096)
            if ident is not None and active is not None and waiting is not None and at >= now - 12:
                gauges[ident] = (active, waiting)
            continue
        if record.get('muk') != expected or not SAFE_ID.fullmatch(str(record.get('request_id', ''))):
            continue
        route = record.get('operation') if source == 'backend' else 'other'
        route = route if route in OPERATIONS else 'other'
        requests[route, status_group(record.get('status'))] += 1
        for (field, _metric), name in zip(fields, names):
            value = number(record.get(field), 300000 if source == 'backend' else 300)
            if value is not None:
                timing[route, name].append(value)
    clipped = int(bool(stream.readline(1)))
    values = {f'{source}_window_truncated': clipped, f'{source}_oversized_records': invalid,
              f'{source}_requests_per_second': sum(requests.values())/WINDOW}
    for route in (OPERATIONS if source == 'backend' else ('other',)):
        for status in STATUS:
            values[f'{source}_{route.replace("-", "_")}_{status}_requests'] = requests[route, status]
        for name in names:
            if series := timing.get((route, name)):
                for q, quantile in ((50, .50), (95, .95), (99, .99)):
                    values[f'{source}_{route.replace("-", "_")}_{name}_p{q}'] = percentile(series, quantile)
    if source == 'backend':
        values.update(backend_active_requests=sum(a for a, _ in gauges.values()),
                      backend_waiting_connections=sum(w for _, w in gauges.values()),
                      backend_live_workers=len(gauges), backend_worker_starts=workers['start'],
                      backend_worker_exits=workers['exit'])
    return values


def database():
    env = dict(os.environ, PGCONNECT_TIMEOUT='3', PGOPTIONS='-c statement_timeout=2500 -c default_transaction_read_only=on')
    if env.get('PGSSLMODE') != 'verify-full':
        raise ValueError('Database telemetry requires verify-full PostgreSQL TLS')
    data = subprocess.run(['psql', '-XAt', '-w', '--set=ON_ERROR_STOP=1', '--command', SQL], env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=7).stdout
    values = dict(zip(DB_NAMES, data.decode('ascii').strip().split('|'), strict=True))
    return {'database_'+key: number(value) for key, value in values.items()}


def node(mounts):
    values = {'node_logical_cpus': os.cpu_count(), 'node_load_1m': os.getloadavg()[0]}
    ticks = [int(value) for value in Path('/proc/stat').read_text().splitlines()[0].split()[1:9]]
    hz = os.sysconf('SC_CLK_TCK')
    values['node_cpu_busy_seconds_total'] = (sum(ticks) - ticks[3] - ticks[4]) / hz
    values['node_cpu_total_seconds_total'] = sum(ticks) / hz
    for name in ('cpu', 'memory', 'io'):
        path = Path('/proc/pressure') / name
        if path.is_file():
            values['node_'+name+'_pressure_avg10'] = number(path.read_text().splitlines()[0].split()[1].split('=')[1])
    mem = {row.split(':', 1)[0]: row.split()[1] for row in Path('/proc/meminfo').read_text().splitlines()}
    values.update(node_memory_bytes=int(mem['MemTotal'])*1024, node_available_memory_bytes=int(mem['MemAvailable'])*1024)
    dev = [row.split(':', 1)[1].split() for row in Path('/proc/net/dev').read_text().splitlines()[2:]
           if ':' in row and row.split(':', 1)[0].strip() != 'lo']
    for key, column in (('network_receive_bytes', 0), ('network_receive_drops', 3), ('network_transmit_bytes', 8),
                        ('network_transmit_drops', 11)):
        values['node_'+key+'_total'] = sum(int(row[column]) for row in dev)
    for name, path in mounts:
        st = os.statvfs(path)
        values.update({f'node_{name}_used_ratio': 1-st.f_bavail/max(1, st.f_blocks),
                       f'node_{name}_free_bytes': st.f_bavail*st.f_frsize,
                       f'node_{name}_free_inodes': st.f_favail,
                       f'node_{name}_used_inode_ratio': 1-st.f_favail/max(1, st.f_files)})
    return values


def magazine(record):
    if record['status'] not in ('ok', 'disabled', 'degraded'):
        raise ValueError('Invalid magazine health record')
    problems = set(record['problems'])
    custody = record.get('custody', {})
    queue = record.get('queue', {})
    estimated = max(1-custody.get('free_bytes', 0)/max(1, custody.get('filesystem_bytes', 1)),
                    custody.get('stored_bytes', 0)/max(1, custody.get('limit_bytes', 1))) if custody else 0
    return {**{'magazine_'+key: number(queue[key]) for key in MAG_QUEUE if key in queue},
            **{'magazine_'+key: number(custody[key]) for key in MAG_CUSTODY if key in custody},
            'magazine_preview': int(record['status'] != 'disabled' and record['mode'] == 'preview'),
            'magazine_fault': int(record['status'] == 'degraded'), 'magazine_custody_used_ratio': estimated,
            'magazine_integrity_fault': int(bool(problems & {'custody_inventory_mismatch', 'custody_unavailable',
                'custody_inventory_database_unavailable', 'custody_mount_not_read_only'}))}


def https(host, port, ca):
    context = ssl.create_default_context(cafile=ca)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    values = {'https_live': 0, 'https_ready': 0, 'https_certificate_seconds': 0}
    for kind, expected in (('live', 'ok'), ('ready', 'ready')):
        ready = monotonic()
        conn = http.client.HTTPSConnection(host, port, timeout=4, context=context)
        try:
            with socket.create_connection((host, port), timeout=4) as raw:
                tcp = monotonic()
                conn.sock = context.wrap_socket(raw, server_hostname=host)
                tls = monotonic()
                seconds = ssl.cert_time_to_seconds(conn.sock.getpeercert()['notAfter']) - time()
                conn.request('GET', f'/health/{kind}/')
                reply = conn.getresponse()
                headers = monotonic()
                content = reply.read(1024)
                values.update({'https_'+kind: int(reply.status == 200 and json.loads(content) == {'status': expected}),
                               'https_certificate_seconds': max(0, seconds), 'https_tcp_ms': (tcp-ready)*1000,
                               'https_tls_ms': (tls-tcp)*1000, 'https_first_header_ms': (headers-ready)*1000,
                               'https_transfer_ms': (monotonic()-headers)*1000})
        except (OSError, ValueError, KeyError, http.client.HTTPException):
            pass
        finally:
            conn.close()
    return values


def age(path, fmt, now):
    with path.open('rb') as stream:
        data = json_input(stream, 4096)
    if fmt == 'restore':
        date = datetime.fromisoformat(data['verified_at'])
        if data['kind'] != 'independent_restore' or data['status'] != 'verified':
            raise ValueError('Expected independently verified restore')
    else:
        if (data['kind'] not in ('coordinated_custody', 'postgres') or data['format'] != 1
                or not re.fullmatch('[a-f0-9]{64}', data['sha256']) or data['ciphertext_bytes'] <= 0):
            raise ValueError('Invalid verified backup receipt')
        date = datetime.strptime(data['backup_id'].split('-')[0], '%Y%m%dT%H%M%SZ').replace(tzinfo=UTC)
        verified = datetime.fromisoformat(data['verified_at'])
        if not date <= verified <= now:
            raise ValueError('Invalid backup timeline')
    if date > now or date.utcoffset() is None:
        raise ValueError('Invalid receipt timestamp')
    return date.timestamp()


def backup(path, restore, integrity=None):
    now = datetime.now(UTC)
    values = {}
    for kind, record in (('backup', path), ('restore', restore)):
        try:
            values['backup_'+kind+'_timestamp'] = age(record, kind, now)
            values['backup_'+kind+'_valid'] = 1
        except (OSError, ValueError, TypeError, KeyError):
            values['backup_'+kind+'_valid'] = 0
    if integrity is not None:
        values['backup_integrity_valid'] = 0
        try:
            with integrity.open('rb') as handle:
                result = json_input(handle, 4096)
            checked = datetime.fromisoformat(result['checked_at'])
            if checked.utcoffset() is not None and checked <= now:
                values['backup_integrity_timestamp'] = checked.timestamp()
                values['backup_integrity_valid'] = int(result['status'] == 'verified')
        except (OSError, ValueError, TypeError, KeyError):
            pass
    return values


def snapshot(root, source, values, now):
    if source not in SOURCES or root.resolve() != root or not root.is_dir():
        raise ValueError('Unsafe telemetry snapshot destination')
    checked = {key: value for key, item in values.items() if key.startswith(source+'_') and METRIC.fullmatch(key)
               and (value := number(item)) is not None}
    with tempfile.NamedTemporaryFile(mode='w', dir=root, prefix='.'+source+'-', delete=False) as pending:
        json.dump({'timestamp': now, 'metrics': checked}, pending)
        name = pending.name
    try:
        os.chmod(name, 0o640)
        os.replace(name, root / (source+'.json'))
    finally:
        Path(name).unlink(missing_ok=True)


def exposition(root, now):
    lines = []
    for source in SOURCES:
        alive = 0
        try:
            file = root / (source+'.json')
            if file.is_symlink():
                raise ValueError('Unexpected link')
            with file.open('rb') as handle:
                data = json_input(handle)
            stamp = number(data['timestamp'])
            if stamp is not None and now-150 <= stamp <= now+5 and isinstance(data['metrics'], dict) and len(data['metrics']) <= 250:
                alive = 1
                for key, item in sorted(data['metrics'].items()):
                    if key.startswith(source+'_') and METRIC.fullmatch(key) and (value := number(item)) is not None:
                        lines.append(f'muk_{key} {value:.15g}')
        except (OSError, ValueError, TypeError, KeyError):
            pass
        lines.append(f'muk_{source}_sample_up {alive}')
    return ('\n'.join(lines)+'\n').encode('ascii')


class Metrics(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(3)
        super().setup()

    def do_GET(self):
        if self.path != '/metrics':
            self.send_error(404)
            return
        data = exposition(self.server.root, time())
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain; version=0.0.4; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=(*SOURCES, 'serve'))
    p.add_argument('root', type=Path)
    p.add_argument('--host')
    p.add_argument('--port', type=int, default=9108)
    p.add_argument('--ca')
    p.add_argument('--receipt', type=Path)
    p.add_argument('--restore', type=Path)
    p.add_argument('--integrity', type=Path)
    p.add_argument('--mount', nargs=2, action='append', default=[])
    a = p.parse_args()
    now = time()
    try:
        if a.mode == 'serve':
            with HTTPServer((a.host or '127.0.0.1', a.port), Metrics) as server:
                server.root = a.root
                server.serve_forever()
            return
        readers = {'edge': lambda: log_metrics('edge', sys.stdin.buffer, now),
                   'backend': lambda: log_metrics('backend', sys.stdin.buffer, now), 'database': database,
                   'node': lambda: node(a.mount), 'magazine': lambda: magazine(json_input(sys.stdin.buffer)),
                   'backup': lambda: backup(a.receipt, a.restore, a.integrity), 'https': lambda: https(a.host, a.port, a.ca)}
        if any(name not in STORES or not Path(path).is_absolute() for name, path in a.mount):
            raise ValueError('Invalid storage role or path')
        snapshot(a.root, a.mode, readers[a.mode](), now)
    except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError):
        p.exit(1, 'Operational sample unavailable.\n')


if __name__ == '__main__':
    main()
