from collections import defaultdict
from types import SimpleNamespace

from performance_diagnostics import report_latency_breakdown
from performance_qualification import BUDGET_MS


def test_report_tail_matches_requests_without_exposing_private_fields():
    clients = [
        SimpleNamespace(diagnostics={'report': {
            'wall-ms': [600, 20, 500], 'worker-queue-ms': [460, 1, 300],
            'sql-ms': [75, 8, 90], 'directory-lock-acquire-ms': [35],
            'private': ['secret'] * 3,
        }}),
        SimpleNamespace(diagnostics={'report': {
            'wall-ms': [501], 'directory-lock-acquire-ms': [48],
        }}),
    ]
    result = report_latency_breakdown(clients, BUDGET_MS['report'])
    assert result['budget_ms'] == 500
    slow = result['at_or_above_budget']
    assert slow['requests'] == 3
    assert slow['metrics']['wall-ms'] == {'observed': 3, 'median_ms': 501}
    assert slow['metrics']['worker-queue-ms'] == {'observed': 2, 'median_ms': 380}
    assert slow['metrics']['sql-ms'] == {'observed': 2, 'median_ms': 82.5}
    assert slow['metrics']['directory-lock-acquire-ms'] == {'observed': 1, 'median_ms': 48}
    assert result['below_budget']['metrics']['worker-queue-ms']['median_ms'] == 1
    assert 'secret' not in str(result) and 'private' not in str(result)


def test_report_tail_keeps_issue_lock_samples_separate_and_aligned():
    clients = [
        SimpleNamespace(diagnostics={'report': {
            'wall-ms': [490, 510, 520],
            'issue-lock-acquire-ms': [5, 160, 180],
            'issue-lock-hold-ms': [15, 20, 40],
        }}),
        SimpleNamespace(diagnostics={'report': {
            'wall-ms': [400, 530],
            'issue-lock-acquire-ms': [999],
            'issue-lock-hold-ms': [999],
        }}),
    ]
    result = report_latency_breakdown(clients, BUDGET_MS['report'])
    fast = result['below_budget']
    slow = result['at_or_above_budget']
    assert fast['requests'] == 2
    assert fast['metrics']['issue-lock-acquire-ms'] == {'observed': 1, 'median_ms': 5}
    assert slow['requests'] == 3
    assert slow['metrics']['issue-lock-acquire-ms'] == {'observed': 2, 'median_ms': 170}
    assert slow['metrics']['issue-lock-hold-ms'] == {'observed': 2, 'median_ms': 30}


def test_conditional_issue_lock_is_retained_for_the_issuing_request():
    from performance_diagnostics import record_request, request_evidence

    observations = defaultdict(lambda: defaultdict(list))
    base = {f'X-Fixture-{key}': str(value) for key, value in {
        'wsgi-ms': 50, 'sql-ms': 25, 'sql-count': 1, 'connect-ms': 1, 'opened': 0,
    }.items()}
    for elapsed, timings in (
        (480, {}),
        (540, {'X-Fixture-issue-lock-acquire-ms': '19', 'X-Fixture-issue-lock-hold-ms': '0'}),
        (510, {}),
    ):
        headers = base | timings
        record_request(observations, 'GET', 'reports/?from=2026-12-20&to=2026-12-20', elapsed,
                       SimpleNamespace(getheader=headers.get), first_byte=elapsed)
    client = SimpleNamespace(diagnostics=observations)
    population = report_latency_breakdown([client], 500)
    assert 'issue-lock-acquire-ms' not in population['below_budget']['metrics']
    slow = population['at_or_above_budget']['metrics']
    assert slow['issue-lock-acquire-ms'] == {'observed': 1, 'median_ms': 19}
    assert slow['issue-lock-hold-ms'] == {'observed': 1, 'median_ms': 0}
    report = request_evidence([client])['report']
    assert report['issue-lock-acquire-ms'] == report['p95_request']['issue-lock-acquire-ms'] == 19
    assert 'issue-lock-acquire-ms' not in report['slowest_requests'][1]


def test_missing_or_fast_reports_never_invent_slow_measurements():
    clients = [SimpleNamespace(diagnostics={}),
               SimpleNamespace(diagnostics={'report': {'wall-ms': [499.999]}})]
    result = report_latency_breakdown(clients, BUDGET_MS['report'])
    assert result['below_budget']['requests'] == 1
    assert result['at_or_above_budget'] == {'requests': 0, 'metrics': {}}
    assert 'worker-queue-ms' not in result['below_budget']['metrics']


def test_report_worker_backlog_excludes_arriving_request_and_matches_queue_times():
    clients = [SimpleNamespace(diagnostics={'report': {
        'wall-ms': [510, 520, 530, 540, 499],
        'threads': [4] * 5,
        'active-at-enqueue': [3, 4, 2, 4, 4],
        'queued-at-enqueue': [1, 1, 3, 5, 2],
        'worker-queue-ms': [2, 150, 350, 450, 40],
    }})]
    result = report_latency_breakdown(clients, 500)
    assert result['at_or_above_budget']['worker_load'] == {
        'below_capacity': {'requests': 1, 'queue_observed': 1, 'median_queue_ms': 2},
        'at_capacity': {'requests': 2, 'queue_observed': 2, 'median_queue_ms': 250},
        'above_capacity': {'requests': 1, 'queue_observed': 1, 'median_queue_ms': 450},
    }
    assert result['below_budget']['worker_load'] == {
        'above_capacity': {'requests': 1, 'queue_observed': 1, 'median_queue_ms': 40},
    }


def test_partial_occupancy_or_queue_headers_cannot_shift_samples():
    clients = [SimpleNamespace(diagnostics={'report': {
        'wall-ms': [510, 530], 'threads': [4], 'active-at-enqueue': [4, 4],
        'queued-at-enqueue': [2, 2], 'worker-queue-ms': [300, 400],
    }}), SimpleNamespace(diagnostics={'report': {
        'wall-ms': [550, 570], 'threads': [4, 4], 'active-at-enqueue': [4, 4],
        'queued-at-enqueue': [1, 1], 'worker-queue-ms': [200],
    }})]
    slow = report_latency_breakdown(clients, 500)['at_or_above_budget']
    assert slow['requests'] == 4
    assert slow['worker_load'] == {'at_capacity': {'requests': 2, 'queue_observed': 0}}


def test_p95_read_correlates_one_request_outside_the_five_slowest():
    from performance_diagnostics import request_evidence

    clients = [
        SimpleNamespace(diagnostics={'report': {
            'wall-ms': list(range(1, 91)), 'opened': [0] * 90,
            'worker-queue-ms': [999] * 89,
        }}),
        SimpleNamespace(diagnostics={'report': {
            'wall-ms': [700, 800, 900, 600, 550, 516.34, 490, 450, 400, 350],
            'opened': [0] * 10, 'worker-queue-ms': list(range(10)),
            'directory-lock-acquire-ms': list(range(20, 30)),
            'directory-lock-hold-ms': [999],
        }}),
    ]
    report = request_evidence(iter(clients))['report']
    assert report['wall-ms'] == 516.34
    assert len(report['slowest_requests']) == 5
    assert report['p95_request'] == {
        'wall-ms': 516.34, 'worker-queue-ms': 5, 'directory-lock-acquire-ms': 25,
    }


def test_date_filter_p95_uses_nearest_rank_before_rounding():
    from performance_diagnostics import request_evidence

    data = {'wall-ms': [499.994, 499.991] + [10] * 19,
            'opened': [0] * 21, 'wsgi-ms': [30, 20] + [1] * 19}
    result = request_evidence([SimpleNamespace(diagnostics={
        'date_filter': data, 'writes': data,
    })])
    assert result['date_filter']['p95_request'] == {'wall-ms': 499.99, 'wsgi-ms': 20}
    assert 'p95_request' not in result['writes']


def test_publication_diagnostics_match_only_complete_read_populations():
    from performance_diagnostics import publication_read_evidence

    client = SimpleNamespace(diagnostics={
        label: {'wall-ms': [elapsed], 'worker-queue-ms': [420], 'opened': [0], 'private': [123]}
        for label, elapsed in [('listing', 503.38), ('date_filter', 486.83), ('report', 558.64), ('writes', 500)]
    })
    measurements = {
        label: {'requests': 1, 'p95_ms': values['wall-ms'][0],
                'budget_p95_ms': 500, 'budget_met': values['wall-ms'][0] < 500}
        for label, values in client.diagnostics.items()
    }
    result = publication_read_evidence([client], measurements, 500)
    reads = result['report_latency']['matched_reads']
    assert set(reads) == {'listing', 'date_filter', 'report'}
    for label, sample in reads.items():
        assert sample == {'wall-ms': measurements[label]['p95_ms'], 'worker-queue-ms': 420}
    assert result['report_latency']['at_or_above_budget']['requests'] == 1
    assert result['request_p95']['report']['wall-ms'] == 558.64

    measurements['listing']['requests'] = 2
    measurements['report']['p95_ms'] = 558.65
    del client.diagnostics['date_filter']
    incomplete = publication_read_evidence([client], measurements, 500)
    assert incomplete['report_latency']['matched_reads'] == dict.fromkeys(reads)


def test_paired_queue_pressure_preserves_gate_and_partial_coverage():
    from performance_diagnostics import publication_read_evidence
    from performance_qualification import summarize

    wall = [550, 500, 620, 650, 499.999, 510, 530]
    clients = [
        SimpleNamespace(diagnostics={'report': {
            'wall-ms': wall[:5], 'opened': [0] * 5,
            'worker-queue-ms': [500, 499, 120, 651, 0],
        }}),
        SimpleNamespace(diagnostics={'report': {
            'wall-ms': wall[5:], 'opened': [0, 0], 'worker-queue-ms': [505],
        }}),
    ]
    measured = {route: summarize([(200, ms) for ms in wall], BUDGET_MS[route])
                for route in ('listing', 'date_filter', 'report')}
    pressure = publication_read_evidence(iter(clients), measured, 500)['report_latency']['queue_pressure']
    assert pressure['report'] == {
        'requests': 7, 'budget_ms': 500, 'p95_ms': 650, 'budget_met': False,
        'observed': 7, 'wall_at_or_over': 6, 'queue_known_for_slow': 3,
        'queue_alone_at_or_over': 1, 'remainder_at_or_over': 1,
    }
    assert pressure['date_filter']['budget_met'] is False
    assert pressure['date_filter']['observed'] == 0
    assert pressure['date_filter']['queue_alone_at_or_over'] is None


def test_queue_counts_do_not_replace_rounded_p95_verdict():
    from performance_diagnostics import publication_read_evidence
    from performance_qualification import summarize

    routes = ('listing', 'date_filter', 'report')
    readings = {'wall-ms': [499.999], 'opened': [0], 'worker-queue-ms': [420]}
    client = SimpleNamespace(diagnostics={route: readings for route in routes})
    measured = {route: summarize([(200, 499.999)], BUDGET_MS[route]) for route in routes}
    result = publication_read_evidence([client], measured, 500)
    for route in routes:
        pressure = result['report_latency']['queue_pressure'][route]
        assert pressure['wall_at_or_over'] == 0
        assert pressure['p95_ms'] == 500 and pressure['budget_met'] is False


def test_queue_and_remainder_percentiles_use_each_requests_own_wait():
    from performance_diagnostics import publication_read_evidence
    from performance_qualification import summarize

    routes = ('listing', 'date_filter', 'report')
    clients = [SimpleNamespace(diagnostics={
        route: {'wall-ms': walls, 'worker-queue-ms': queues, 'opened': [0] * len(walls)}
        for route in routes
    }) for walls, queues in [([600, 590], [550, 10]), ([500], [300])]]
    measured = {route: summarize([(200, ms) for ms in (600, 590, 500)], 500) for route in routes}
    result = publication_read_evidence(iter(clients), measured, 500)['report_latency']
    for route in routes:
        # Subtracting the two independent p95s would incorrectly yield 50 ms.
        assert result['queue_components'][route] == {
            'paired': 3, 'queue_p95_ms': 550, 'nonqueue_p95_ms': 580,
        }
        assert result['queue_pressure'][route]['budget_met'] is False
        assert result['queue_pressure'][route]['p95_ms'] == 600


def test_queue_components_require_full_valid_reconciled_coverage():
    from performance_diagnostics import publication_read_evidence
    from performance_qualification import summarize

    routes = ('listing', 'date_filter', 'report')
    measured = {route: summarize([(200, 10), (200, 510)], 500) for route in routes}
    for waits, paired in [([1], 0), ([-1, 2], 1), ([11, 2], 1), ([1, float('nan')], 1),
                          ([0, 510], 2)]:
        client = SimpleNamespace(diagnostics={
            route: {'wall-ms': [10, 510], 'worker-queue-ms': waits, 'opened': [0, 0]}
            for route in routes
        })
        measured['date_filter']['requests'] = 3
        measured['listing']['p95_ms'] = 511
        latency = publication_read_evidence([client], measured, 500)['report_latency']
        for route in routes:
            component = latency['queue_components'][route]
            assert component['paired'] == paired
            complete = route == 'report' and paired == 2
            assert component['queue_p95_ms'] == (510 if complete else None)
            assert component['nonqueue_p95_ms'] == (10 if complete else None)


def test_worker_queue_distribution_keeps_slots_across_routes_and_omits_identifiers():
    from io import BytesIO
    import json
    from performance_diagnostics import occupancy_evidence

    def record(worker, route, wait):
        return (json.dumps(dict(muk='fixture_occupancy', worker=worker, request_type=route,
                                queue_ms=wait, status=200, occupancy_ms=20,
                                private='secret'), separators=(',', ':')) + '\n').encode()

    log = BytesIO(b'noise\n' + record(98231, 'report', 490) + record(98231, 'report', 420)
                  + record(87123, 'report', 10) + record(98231, 'listing', 60))
    result = occupancy_evidence(log)
    assert result['report']['p95_ms'] == 20
    assert result['report']['requests'] == 3
    assert result['report']['worker_queues'] == [
        {'slot': 1, 'requests': 1, 'queue_p95_ms': 10},
        {'slot': 2, 'requests': 2, 'queue_p95_ms': 490},
    ]
    assert result['listing']['worker_queues'] == [{'slot': 2, 'requests': 1, 'queue_p95_ms': 60}]
    assert all(value not in str(result) for value in ('secret', '98231', '87123'))

    for invalid in (None, True, -1, float('nan'), float('inf')):
        partial = BytesIO(record(98231, 'report', 490) + record(87123, 'report', invalid))
        report = occupancy_evidence(partial)['report']
        assert report['requests'] == 2
        assert 'worker_queues' not in report


def test_slow_read_breakdown_includes_more_than_the_five_slowest():
    from performance_diagnostics import request_evidence

    metrics = {'wall-ms': [600, 550, 540, 530, 520, 500, 499.999],
               'wsgi-ms': [100, 530, 530, 340, 260, 50, 10],
               'sql-ms': [80, 450, 1, 165, 260, 10, 1], 'opened': [0] * 7}
    result = request_evidence([SimpleNamespace(diagnostics={
        name: metrics for name in ('listing', 'date_filter', 'report', 'writes')
    })])
    for name in ('listing', 'date_filter', 'report'):
        assert result[name]['slow_read_breakdown'] == {
            'budget_ms': 500, 'at_or_over': 6, 'outside_wsgi_majority': 2,
            'sql_majority': 1, 'wsgi_non_sql_majority': 1, 'no_majority': 2, 'unknown': 0,
        }
    assert 'slow_read_breakdown' not in result['writes']


def test_slow_read_breakdown_never_pairs_across_clients():
    from performance_diagnostics import request_evidence

    clients = [SimpleNamespace(diagnostics={'report': {
        'wall-ms': [501, 502], 'wsgi-ms': [450, 450], 'sql-ms': sql, 'opened': [0, 0],
    }}) for sql in ([400], [400, 400, 400], [451, -1], [300, 10])]
    assert request_evidence(clients)['report']['slow_read_breakdown'] == {
        'budget_ms': 500, 'at_or_over': 8, 'outside_wsgi_majority': 0,
        'sql_majority': 1, 'wsgi_non_sql_majority': 1, 'no_majority': 0, 'unknown': 6,
    }
