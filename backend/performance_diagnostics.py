"""Synthetic-run observations. Reports contain no SQL text, PID or session IDs."""
from collections import Counter, defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from threading import Event, Thread
from time import perf_counter

measurement = ContextVar('performance_measurement', default=None)


def instrument_wsgi(application):
    from django.db import connection
    from django.db.backends.postgresql.base import DatabaseWrapper

    connect = DatabaseWrapper.get_new_connection

    def timed_connect(self, params):
        started = perf_counter()
        try:
            return connect(self, params)
        finally:
            result = measurement.get()
            if result is not None:
                result['connect_ms'] += (perf_counter() - started) * 1000
                result['opened'] += 1

    DatabaseWrapper.get_new_connection = timed_connect

    def instrumented(environ, start_response):
        started = perf_counter()
        stats = {'sql_ms': 0.0, 'sql_count': 0, 'connect_ms': 0.0, 'opened': 0}
        token = measurement.set(stats)

        def timed_sql(execute, sql, params, many, context):
            query_start = perf_counter()
            try:
                return execute(sql, params, many, context)
            finally:
                stats['sql_ms'] += (perf_counter() - query_start) * 1000
                stats['sql_count'] += 1

        def send(status, headers, exc_info=None):
            headers = [*headers, ('X-Fixture-WSGI-Ms', f'{(perf_counter() - started) * 1000:.3f}')]
            for key, value in stats.items():
                headers.append(('X-Fixture-' + key.replace('_', '-'), f'{value:.3f}'))
            return start_response(status, headers, exc_info)

        try:
            with connection.execute_wrapper(timed_sql):
                return application(environ, send)
        finally:
            measurement.reset(token)

    return instrumented


def request_label(method, path):
    target, _, query = path.partition('?')
    if method != 'GET':
        return 'writes'
    if target == 'events/':
        return 'search' if 'search=' in query else 'date_filter' if 'from=' in query else 'listing'
    return {'reports/': 'report', 'events/statistics/': 'statistics', 'artifact-custody/usage/': 'custody'}.get(
        target, 'publication_download' if target.startswith('/api/v1/magazine-receipts/') else 'other')


def record_request(observations, method, path, elapsed, response, *, first_byte):
    values = {}
    for key in ('wsgi-ms', 'sql-ms', 'sql-count', 'connect-ms', 'opened'):
        value = response.getheader('X-Fixture-' + key)
        if value is None:
            return
        values[key] = float(value)
    values['wall-ms'] = elapsed
    values['first-byte-ms'] = first_byte
    values['body-read-ms'] = max(0, elapsed - first_byte)
    values['before-headers-outside-wsgi-ms'] = max(0, first_byte - values['wsgi-ms'])
    values['outside-wsgi-ms'] = max(0, elapsed - values['wsgi-ms'])
    for key, value in values.items():
        observations[request_label(method, path)][key].append(value)


def request_evidence(clients):
    from performance_qualification import summarize

    values = defaultdict(lambda: defaultdict(list))
    for client in clients:
        for label, metrics in client.diagnostics.items():
            for name, data in metrics.items():
                values[label][name].extend(data)
    evidence = {}
    for label, metrics in values.items():
        tail = sorted(range(len(metrics['wall-ms'])), key=metrics['wall-ms'].__getitem__, reverse=True)[:5]
        evidence[label] = {name: summarize([(200, sample) for sample in samples])['p95_ms']
                           for name, samples in metrics.items()}
        evidence[label].update(new_connections=sum(metrics['opened']), requests_observed=len(metrics['wall-ms']),
                               slowest_requests=[{name: round(samples[i], 2) for name, samples in metrics.items()} for i in tail])
    return evidence


def system_counters():
    data = {}
    for name, file in {'cpu': '/proc/stat', 'cpu_pressure': '/proc/pressure/cpu', 'memory_pressure': '/proc/pressure/memory',
                       'io_pressure': '/proc/pressure/io', 'cgroup_cpu': '/sys/fs/cgroup/cpu.stat',
                       'cgroup_memory': '/sys/fs/cgroup/memory.current', 'cgroup_memory_limit': '/sys/fs/cgroup/memory.max'}.items():
        try:
            with Path(file).open() as stream:
                data[name] = stream.readline().strip() if name == 'cpu' else stream.read(1024).strip()
        except OSError:
            pass
    try:
        data['memory_available_kib'] = int(next(line for line in Path('/proc/meminfo').read_text().splitlines()
                                               if line.startswith('MemAvailable:')).split()[1])
    except (OSError, StopIteration):
        pass
    try:
        names, counts = [line.split()[1:] for line in Path('/proc/net/netstat').read_text().splitlines()
                         if line.startswith('TcpExt:')]
        counters = dict(zip(names, counts, strict=True))
        data['tcp_listen'] = {name: int(counters[name]) for name in
                              ('ListenOverflows', 'ListenDrops', 'TCPReqQFullDrop') if name in counters}
    except (OSError, ValueError):
        pass
    return data


@contextmanager
def sample_resources(report):
    from django.db import close_old_connections, connection

    stop = Event()
    counts = Counter()
    peak = Counter()
    samples = 0
    failure = None
    report['runner_before'] = system_counters()

    def sample():
        nonlocal samples, failure
        try:
            while not stop.is_set():
                with connection.cursor() as cursor:
                    cursor.execute("""SELECT state, wait_event_type, count(*) FROM pg_stat_activity
                        WHERE datname = current_database() AND pid <> pg_backend_pid() GROUP BY 1, 2""")
                    rows = cursor.fetchall()
                samples += 1
                for state, wait, count in rows:
                    key = f'{state or "none"}/{wait or "running"}'
                    counts[key] += count
                    peak[key] = max(peak[key], count)
                stop.wait(.25)
        except Exception as exc:
            failure = type(exc).__name__
        finally:
            close_old_connections()

    def database_counters():
        with connection.cursor() as cursor:
            cursor.execute('SELECT xact_commit, blks_read, blks_hit, temp_bytes, deadlocks FROM pg_stat_database WHERE datname=current_database()')
            return dict(zip(('commits', 'blocks_read', 'blocks_hit', 'temp_bytes', 'deadlocks'), cursor.fetchone(), strict=True))

    before = database_counters()
    worker = Thread(target=sample, daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=5)
        report['postgres_activity'] = {'samples': samples, 'totals_by_state_wait': dict(counts),
                                       'peak_by_state_wait': dict(peak), 'error': failure}
        report['postgres_deltas'] = {key: value - before[key] for key, value in database_counters().items()}
        report['runner_after'] = system_counters()
