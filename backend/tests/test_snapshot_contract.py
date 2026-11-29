import hashlib
import pytest
from editorial.snapshot_contract import canonical_bytes, envelope, SnapshotConflict


def test_canonical_bytes_and_digest():
    a = {'z': ['Kampala', 'é'], 'a': 1}
    b = {'a': 1, 'z': ['Kampala', 'é']}
    expected = '{"a":1,"z":["Kampala","é"]}'.encode('utf-8')
    assert canonical_bytes(a) == canonical_bytes(b) == expected
    assert envelope(a)['sha256'] == hashlib.sha256(expected).hexdigest()
    assert envelope(a)['sha256'] != envelope({'a': 1, 'z': ['é', 'Kampala']})['sha256']


@pytest.mark.parametrize('number', [float('nan'), float('inf'), -float('inf')])
def test_nonfinite_values_rejected(number):
    with pytest.raises(ValueError):
        canonical_bytes({'n': number})


def test_size_bound(monkeypatch):
    monkeypatch.setattr('editorial.snapshot_contract.MAX_SNAPSHOT_BYTES', 10)
    with pytest.raises(SnapshotConflict):
        envelope({'text': 'a'*10})
