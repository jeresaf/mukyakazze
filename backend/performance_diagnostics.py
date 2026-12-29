"""Synthetic-run observations. Reports contain no SQL text, PID or session IDs."""
from collections import Counter, defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
import json
from math import ceil, isfinite
from pathlib import Path
from threading import Event, Thread
from time import monotonic_ns, perf_counter, thread_time

measurement = ContextVar('performance_measurement', default=None)
client_release = ContextVar('performance_client_release', default=None)
RECEIPT_SQL = {
    'delivery_ledger': 'editorial_distributionevent',
    'recipient': 'editorial_publicationrecipient',
    'custody_reference': 'editorial_artifactreference',
    'artifact_inventory': 'editorial_renderartifact',
    'account': 'accounts_user',
    'editorial': 'editorial_',
}


def instrument_wsgi(application, *, advisory_timing=False):
    from django.db import connection
    from django.db.backends.postgresql.base import DatabaseWrapper
    from django.db.models import QuerySet
    from operational_trace import worker_observation, worker_wait
    try:
        from resource import RUSAGE_THREAD, getrusage
    except ImportError:
        getrusage = None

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

    fetch_all = QuerySet._fetch_all

    def timed_fetch(queryset):
        stats = measurement.get()
        if stats is None or queryset._result_cache is not None or stats.get('_orm_fetching'):
            return fetch_all(queryset)
        started = perf_counter()
        sql_start = stats['sql_ms']
        stats['_orm_fetching'] = True
        try:
            return fetch_all(queryset)
        finally:
            stats['_orm_fetching'] = False
            stats['orm_fetch_ms'] += (perf_counter() - started) * 1000
            stats['orm_fetch_sql_ms'] += stats['sql_ms'] - sql_start

    QuerySet._fetch_all = timed_fetch

    def finish_transaction(operation):
        def finish(self):
            result = operation(self)
            if (stats := measurement.get()) is not None:
                for label, acquired in stats.pop('_advisory_starts', {}).items():
                    stats[f'{label}_hold_ms'] = (perf_counter() - acquired) * 1000
            return result
        return finish

    if advisory_timing:
        DatabaseWrapper._commit = finish_transaction(DatabaseWrapper._commit)
        DatabaseWrapper._rollback = finish_transaction(DatabaseWrapper._rollback)

    def instrumented(environ, start_response):
        started = perf_counter()
        cpu_start = thread_time()
        usage_start = getrusage(RUSAGE_THREAD) if getrusage else None
        stats = {'sql_ms': 0.0, 'sql_count': 0, 'connect_ms': 0.0, 'opened': 0,
                 'orm_fetch_ms': 0.0, 'orm_fetch_sql_ms': 0.0}
        token = measurement.set(stats)
        path = environ.get('PATH_INFO', '')
        profile_receipt = path.startswith('/api/v1/magazine-receipts/') and '/artifacts/' in path
        if profile_receipt:
            stats.update({f'receipt_{label}_queries': 0 for label in (*RECEIPT_SQL, 'other')})
        observation = worker_observation.get()
        if observation is not None:
            stats['thread_before_wsgi_ms'] = (monotonic_ns() - observation['thread_enter_ns']) / 1e6
            observation['request_type'] = request_label(environ.get('REQUEST_METHOD'),
                path.removeprefix('/api/v1/admin/') + '?' + environ.get('QUERY_STRING', ''))

        def timed_sql(execute, sql, params, many, context):
            query_start = perf_counter()
            try:
                result = execute(sql, params, many, context)
                if advisory_timing and isinstance(sql, str) and isinstance(params, (tuple, list)) and params and 'pg_advisory_xact_lock' in sql:
                    label = {726202602: 'directory_lock', 726202603: 'issue_lock'}.get(params[0])
                    if label:
                        acquired = perf_counter()
                        stats[f'{label}_acquire_ms'] = (acquired - query_start) * 1000
                        stats.setdefault('_advisory_starts', {}).setdefault(label, acquired)
                return result
            finally:
                stats['sql_ms'] += (perf_counter() - query_start) * 1000
                stats['sql_count'] += 1
                if profile_receipt:
                    group = next((label for label, table in RECEIPT_SQL.items()
                                  if isinstance(sql, str) and table in sql), 'other')
                    stats[f'receipt_{group}_queries'] += 1

        def send(status, headers, exc_info=None):
            headers = [*headers, ('X-Fixture-WSGI-Ms', f'{(perf_counter() - started) * 1000:.3f}')]
            if (queue := worker_wait.get()) is not None:
                headers.append(('X-Fixture-Worker-Queue-Ms', f'{queue:.3f}'))
            if observation is not None:
                observation['status'] = int(status.split(None, 1)[0])
                for name in ('active_at_enqueue','queued_at_enqueue','active_at_service','threads'):
                    stats[name] = observation[name]
            stats['thread_cpu_ms'] = (thread_time() - cpu_start) * 1000
            if usage_start is not None:
                usage = getrusage(RUSAGE_THREAD)
                stats['thread_involuntary_switches'] = usage.ru_nivcsw - usage_start.ru_nivcsw
                stats['thread_voluntary_switches'] = usage.ru_nvcsw - usage_start.ru_nvcsw
            for key, value in stats.items():
                if not key.startswith('_'):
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


def record_request(observations, method, path, elapsed, response, *, first_byte, tcp_connect_ms=0.0,
                   launch_ms=None, connection_reused=False, request_send_ms=0.0, acquisition_ms=0.0):
    values = {}
    for key in ('wsgi-ms', 'sql-ms', 'sql-count', 'connect-ms', 'opened'):
        value = response.getheader('X-Fixture-' + key)
        if value is None:
            return
        values[key] = float(value)
    for key in ('thread-cpu-ms', 'thread-involuntary-switches', 'thread-voluntary-switches', 'worker-queue-ms',
                'active-at-enqueue', 'queued-at-enqueue', 'active-at-service', 'threads',
                'thread-before-wsgi-ms',
                'orm-fetch-ms', 'orm-fetch-sql-ms',
                'directory-lock-acquire-ms', 'directory-lock-hold-ms', 'issue-lock-acquire-ms', 'issue-lock-hold-ms',
                *(f'receipt-{label.replace("_", "-")}-queries' for label in (*RECEIPT_SQL, 'other'))):
        if (value := response.getheader('X-Fixture-' + key)) is not None:
            values[key] = float(value)
    values['wall-ms'] = elapsed
    values['wsgi-nonsql-ms'] = max(0, values['wsgi-ms'] - values['sql-ms'])
    if 'orm-fetch-ms' in values and 'orm-fetch-sql-ms' in values:
        values['orm-fetch-nonsql-ms'] = max(0, values['orm-fetch-ms'] - values['orm-fetch-sql-ms'])
    values['first-byte-ms'] = first_byte
    values['body-read-ms'] = max(0, elapsed - first_byte)
    values['before-headers-outside-wsgi-ms'] = max(0, first_byte - values['wsgi-ms'])
    values['outside-wsgi-ms'] = max(0, elapsed - values['wsgi-ms'])
    values['tcp-connect-ms'] = tcp_connect_ms
    values['connection-reused'] = int(connection_reused)
    values['client-acquisition-ms'] = acquisition_ms
    values['request-send-ms'] = request_send_ms
    if launch_ms is not None:
        values['client-release-to-connect-ms'] = launch_ms
    values['unattributed-before-headers-ms'] = max(0, first_byte - tcp_connect_ms - values['wsgi-ms'])
    if 'worker-queue-ms' in values:
        values['unattributed-after-queue-ms'] = max(0, values['unattributed-before-headers-ms'] - values['worker-queue-ms'])
    for metric in ('proxy-admission-ms', 'proxy-upstream-first-byte-ms'):
        if (value := response.getheader('X-Fixture-' + metric)) is not None:
            values[metric] = float(value)
    label = request_label(method, path)
    if label == 'report':
        # An issue lock is conditional. Retain each request's position even
        # when the response carries no timing for that lock.
        for metric in ('issue-lock-acquire-ms', 'issue-lock-hold-ms'):
            values.setdefault(metric, None)
    for key, value in values.items():
        observations[label][key].append(value)
    if (reused := response.getheader('X-Fixture-Proxy-Upstream-Reused')) in ('0', '1'):
        label = request_label(method, path) + ('_upstream_reused' if reused == '1' else '_upstream_first')
        for key in ('wall-ms', 'first-byte-ms', 'sql-ms', 'worker-queue-ms'):
            if key in values:
                observations[label][key].append(values[key])
        observations[label]['opened'].append(values['opened'])
        observations[label]['proxy-admission-ms'].append(float(response.getheader('X-Fixture-Proxy-Admission-Ms')))


def _read_sample(groups, index):
    """Locate a pooled wall-time rank in its original client observations."""
    fields = ('wall-ms', 'outside-wsgi-ms', 'worker-queue-ms', 'thread-before-wsgi-ms',
              'wsgi-ms', 'sql-ms', 'orm-fetch-sql-ms', 'directory-lock-acquire-ms',
              'directory-lock-hold-ms', 'issue-lock-acquire-ms', 'issue-lock-hold-ms',
              'queued-at-enqueue', 'active-at-enqueue', 'threads')
    for group in groups:
        count = len(group.get('wall-ms', ()))
        if index < count:
            # Sparse optional headers cannot be matched safely by position.
            return {key: round(group[key][index], 2) for key in fields
                    if len(group.get(key, ())) == count and group[key][index] is not None}
        index -= count
    raise IndexError('No observation at requested index')


def _slow_read_breakdown(groups, budget):
    """Count majority time shares, without inferring queueing or lock causes."""
    counts = dict(budget_ms=budget, at_or_over=0, outside_wsgi_majority=0,
                  sql_majority=0, wsgi_non_sql_majority=0, no_majority=0, unknown=0)
    for group in groups:
        walls = group.get('wall-ms', ())
        wsgi = group.get('wsgi-ms', ())
        sql = group.get('sql-ms', ())
        paired = len(walls) == len(wsgi) == len(sql)
        for index, wall in enumerate(walls):
            if wall < budget:
                continue
            counts['at_or_over'] += 1
            if not paired or not isfinite(wall) or not 0 <= sql[index] <= wsgi[index] <= wall:
                counts['unknown'] += 1
            elif wall - wsgi[index] > wall / 2:
                counts['outside_wsgi_majority'] += 1
            elif sql[index] > wall / 2:
                counts['sql_majority'] += 1
            elif wsgi[index] - sql[index] > wall / 2:
                counts['wsgi_non_sql_majority'] += 1
            else:
                counts['no_majority'] += 1
    return counts


def request_evidence(clients):
    from performance_qualification import BUDGET_MS, summarize

    values = defaultdict(lambda: defaultdict(list))
    reads = {'listing': [], 'date_filter': [], 'report': []}
    for client in clients:
        for label, metrics in client.diagnostics.items():
            if label in reads:
                reads[label].append(metrics)
            for name, data in metrics.items():
                values[label][name].extend(data)
    evidence = {}
    for label, metrics in values.items():
        ranked = sorted(range(len(metrics['wall-ms'])), key=metrics['wall-ms'].__getitem__, reverse=True)
        tail = ranked[:5]
        evidence[label] = {name: summarize(observed)['p95_ms'] for name, samples in metrics.items()
                           if (observed := [(200, sample) for sample in samples if sample is not None])}
        evidence[label].update(new_connections=sum(metrics['opened']), requests_observed=len(metrics['wall-ms']),
                               slowest_requests=[{name: round(samples[i], 2) for name, samples in metrics.items()
                                                  if len(samples) == len(metrics['wall-ms']) and samples[i] is not None}
                                                 for i in tail])
        if label in reads and ranked:
            # Same nearest rank as summarize(), in descending order.
            index = ranked[len(ranked) - ceil(.95 * len(ranked))]
            evidence[label]['p95_request'] = _read_sample(reads[label], index)
            evidence[label]['slow_read_breakdown'] = _slow_read_breakdown(reads[label], BUDGET_MS[label])
    return evidence


def occupancy_evidence(log):
    """Aggregate server socket ownership through response close by bounded route class."""
    from performance_qualification import summarize

    samples = defaultdict(list)
    queues = defaultdict(lambda: defaultdict(list))
    workers = set()
    log.seek(0)
    for raw in log:
        if raw.startswith(b'{"muk":"fixture_occupancy",'):
            item = json.loads(raw)
            label = item['request_type']
            samples[label].append((item['status'], item['occupancy_ms']))
            worker, wait = item.get('worker'), item.get('queue_ms')
            if (type(worker) is int and worker > 0 and type(wait) in (int, float)
                    and 0 <= wait < float('inf')):
                workers.add(worker)
                queues[label][worker].append((item['status'], wait))

    # Slots identify the same worker across route classes within one run only.
    # Never publish a partial distribution or fabricate zeros for older traces.
    slots = {worker: slot for slot, worker in enumerate(sorted(workers), 1)}
    result = {label: summarize(rows) for label, rows in samples.items()}
    for label, by_worker in queues.items():
        if sum(map(len, by_worker.values())) == len(samples[label]):
            result[label]['worker_queues'] = [
                {'slot': slots[worker], 'requests': len(rows),
                 'queue_p95_ms': summarize(rows)['p95_ms']}
                for worker, rows in sorted(by_worker.items())
            ]
    return result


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


def listener_backlog(port):
    expected = f'{port:04X}'
    try:
        entries = (line.split() for line in Path('/proc/net/tcp').read_text().splitlines()[1:])
        return sum(int(entry[4].split(':')[1], 16) for entry in entries
                   if entry[1].endswith(':' + expected) and entry[3] == '0A')
    except (OSError, ValueError, IndexError):
        return None


@contextmanager
def sample_resources(report, *, listener_port=None):
    from django.db import close_old_connections, connection

    stop = Event()
    counts = Counter()
    peak = Counter()
    samples = 0
    backlog_peak = None
    failure = None
    report['runner_before'] = system_counters()

    def sample():
        nonlocal samples, failure, backlog_peak
        try:
            while not stop.is_set():
                with connection.cursor() as cursor:
                    cursor.execute("""SELECT state, wait_event_type, count(*) FROM pg_stat_activity
                        WHERE datname = current_database() AND pid <> pg_backend_pid() GROUP BY 1, 2""")
                    rows = cursor.fetchall()
                samples += 1
                if listener_port is not None and (backlog := listener_backlog(listener_port)) is not None:
                    backlog_peak = max(backlog, backlog_peak or 0)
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
        if listener_port is not None:
            report['tcp_listen_backlog_peak'] = backlog_peak
        report['runner_after'] = system_counters()


def report_latency_breakdown(clients, budget_ms):
    """Compare timings on the same requests, without subtracting unrelated percentiles."""
    from statistics import median

    fields = ('wall-ms', 'outside-wsgi-ms', 'worker-queue-ms', 'thread-before-wsgi-ms',
              'unattributed-after-queue-ms', 'wsgi-ms', 'sql-ms', 'wsgi-nonsql-ms',
              'directory-lock-acquire-ms', 'directory-lock-hold-ms',
              'issue-lock-acquire-ms', 'issue-lock-hold-ms', 'body-read-ms')
    occupancy = ('threads', 'active-at-enqueue', 'queued-at-enqueue')
    groups = {'below_budget': [], 'at_or_above_budget': []}
    for client in clients:
        readings = client.diagnostics.get('report', {})
        elapsed = readings.get('wall-ms', ())
        # Optional headers can be absent. Never align a sparse array by position
        # or let one client's missing measurement shift another client's data.
        complete = {key: readings[key] for key in fields + occupancy
                    if key in readings and len(readings[key]) == len(elapsed)}
        for index, wall in enumerate(elapsed):
            group = 'below_budget' if wall < budget_ms else 'at_or_above_budget'
            groups[group].append({key: values[index] for key, values in complete.items()})

    result = {'budget_ms': budget_ms}
    for group, rows in groups.items():
        metrics = {}
        for key in fields:
            values = [row[key] for row in rows if row.get(key) is not None]
            if values:
                metrics[key] = {'observed': len(values), 'median_ms': round(median(values), 3)}
        result[group] = {'requests': len(rows), 'metrics': metrics}
        # ObservedWorker increments waiting before taking its snapshot. Count
        # only other work on this worker, without assuming FIFO dispatch.
        counts = Counter()
        waits = defaultdict(list)
        for row in rows:
            if not all(key in row for key in occupancy):
                continue
            threads, active, waiting = (row[key] for key in occupancy)
            if not (threads >= 1 and 0 <= active <= threads and waiting >= 1):
                continue
            other = active + waiting - 1
            band = 'below_capacity' if other < threads else 'above_capacity' if other > threads else 'at_capacity'
            counts[band] += 1
            if 'worker-queue-ms' in row:
                waits[band].append(row['worker-queue-ms'])
        if counts:
            load = {}
            for band, count in counts.items():
                load[band] = {'requests': count, 'queue_observed': len(waits[band])}
                if waits[band]:
                    load[band]['median_queue_ms'] = round(median(waits[band]), 3)
            result[group]['worker_load'] = load
    return result


def _queue_evidence(clients, route, measured, reconciled):
    """Pair before ranking. Nonqueue time includes network and lock waits."""
    from performance_qualification import summarize

    budget = measured['budget_p95_ms']
    observed = slow = known = queue_over = remainder_over = 0
    waits, remainders = [], []
    for client in clients:
        readings = client.diagnostics.get(route, {})
        walls = readings.get('wall-ms', ())
        queues = readings.get('worker-queue-ms', ())
        observed += len(walls)
        for index, wall in enumerate(walls):
            slow += wall >= budget
            # Optional headers are collected per client without placeholders.
            if len(queues) != len(walls) or not isfinite(wall) or not 0 <= queues[index] <= wall:
                continue
            wait = queues[index]
            waits.append((200, wait))
            remainders.append((200, wall - wait))
            if wall >= budget:
                known += 1
                queue_over += wait >= budget
                remainder_over += wall - wait >= budget
    complete = reconciled and 0 < len(waits) == measured['requests']
    components = {
        'paired': len(waits),
        'queue_p95_ms': summarize(waits)['p95_ms'] if complete else None,
        'nonqueue_p95_ms': summarize(remainders)['p95_ms'] if complete else None,
    }
    pressure = {
        'requests': measured['requests'], 'budget_ms': budget,
        'p95_ms': measured['p95_ms'], 'budget_met': measured['budget_met'],
        'observed': observed, 'wall_at_or_over': slow, 'queue_known_for_slow': known,
        'queue_alone_at_or_over': queue_over if known else None,
        'remainder_at_or_over': remainder_over if known else None,
    }
    return pressure, components


def publication_read_evidence(clients, measurements, report_budget_ms):
    """Expose matched read samples in paired logs only for reconciled populations."""
    clients = list(clients)
    evidence = request_evidence(clients)
    latency = report_latency_breakdown(clients, report_budget_ms)
    matched = {}
    for route in ('listing', 'date_filter', 'report'):
        measured = measurements[route]
        observed = evidence.get(route, {})
        sample = observed.get('p95_request')
        # A missing fixture header can change the observed population even
        # when the rounded percentile happens to match the workload result.
        matched[route] = sample if (
            sample and observed['requests_observed'] == measured['requests']
            and sample['wall-ms'] == measured['p95_ms']
        ) else None
    latency['matched_reads'] = matched
    latency['queue_pressure'] = {}
    latency['queue_components'] = {}
    for route, sample in matched.items():
        pressure, components = _queue_evidence(clients, route, measurements[route], sample is not None)
        latency['queue_pressure'][route] = pressure
        latency['queue_components'][route] = components
    return {'request_p95': evidence, 'report_latency': latency}
