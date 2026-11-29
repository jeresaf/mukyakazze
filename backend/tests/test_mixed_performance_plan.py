from collections import Counter
from mixed_performance import BUDGETS, OPERATIONS, operation_for


def test_mixed_workload_rotates_every_session_through_every_operation():
    assert len(OPERATIONS) == 7
    for client in range(50):
        assert set(operation_for(client, wave) for wave in range(7)) == set(OPERATIONS)
    for wave in range(7):
        assert set(Counter(operation_for(i, wave) for i in range(50)).values()) == {7, 8}
    assert Counter(operation_for(i, wave) for i in range(50) for wave in range(7)) == {name: 50 for name in OPERATIONS}
    assert BUDGETS == {name: 1000 if name in ('create', 'verify') else 500 for name in OPERATIONS}
