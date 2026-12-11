from copy import deepcopy

import pytest

from publishing.public_pdf import render_public_pdf
from publishing.source import Conflict


def test_public_pdf_is_deterministic_and_uses_only_public_reading():
    public = {
        'detail': {'title': 'Invented Café', 'date': '2026-12-10', 'summary': 'A synthetic edition'},
        'reading': {'sections': [{'heading': 'Public reading', 'blocks': [{
            'kind': 'paragraph', 'text': 'Synthetic text containing (parentheses) and /JavaScript as literal text.',
        }]}]},
    }
    extended = deepcopy(public)
    extended['private'] = {'notes': 'DO NOT EXPORT', 'email': 'private@example.test'}
    data = render_public_pdf(public)
    assert data == render_public_pdf(extended)
    assert data.startswith(b'%PDF-1.4\n')
    assert b'/Info' not in data and b'/OpenAction' not in data and b'/JavaScript' not in data
    assert b'/EmbeddedFiles' not in data and b'/Annots' not in data
    offset = int(data.rsplit(b'startxref\n', 1)[1].splitlines()[0])
    assert data[offset:].startswith(b'xref\n')
    assert b'496e76656e74656420436166e9' in data
    public['detail']['title'] = 'Unsupported 🗓'
    with pytest.raises(Conflict, match='character set'):
        render_public_pdf(public)
