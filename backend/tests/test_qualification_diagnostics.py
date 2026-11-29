from performance_qualification import summarize_plan
from recovery_qualification import snapshot_differences


def test_execution_plan_does_not_disclose_predicates():
    data = [{'Planning Time': 1.1, 'Execution Time': 2.2, 'Plan': {
        'Node Type': 'Bitmap Heap Scan', 'Filter': 'private search term',
        'Actual Rows': 1, 'Plans': [{'Node Type': 'Bitmap Index Scan',
        'Index Name': 'events_title_trgm_idx', 'Index Cond': 'private predicate'}]}}]
    result = summarize_plan(data)
    assert result['execution_ms'] == 2.2
    assert result['plan']['children'][0]['Index Name'] == 'events_title_trgm_idx'
    assert 'private' not in str(result)


def test_recovery_diagnostics_keep_strict_object_comparison():
    before = {'tables': {'accounts_user': [2, 'private_hash'], 'events_event': [1, 'same']},
              'sequences': [('example_seq', 1, False)],
              'indexes': [('events_event', 'idx', 'old definition')]}
    after = {'tables': {'accounts_user': [2, 'different_hash'], 'events_event': [1, 'same']},
             'sequences': [('example_seq', 1, True)],
             'indexes': [('events_event', 'other_idx', 'new definition')]}
    assert snapshot_differences(before, before) == {}
    diff = snapshot_differences(before, after)
    assert diff['tables']['different'] == ['accounts_user']
    assert diff['sequences']['different'] == [['example_seq']]
    assert diff['indexes']['missing'] == [['events_event', 'idx']]
    assert diff['indexes']['unexpected'] == [['events_event', 'other_idx']]
    assert 'private_hash' not in str(diff) and 'definition' not in str(diff)
