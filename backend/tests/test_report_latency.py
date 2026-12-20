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
