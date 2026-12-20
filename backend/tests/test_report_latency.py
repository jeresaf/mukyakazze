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
