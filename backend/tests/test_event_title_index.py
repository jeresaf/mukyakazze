"""Verify the actual PostgreSQL index, not merely Django's migration state."""
import pytest
from django.db import connection


@pytest.mark.django_db
def test_event_title_trigram_index_is_valid():
    with connection.cursor() as cursor:
        cursor.execute('''
            SELECT am.amname, opc.opcname, i.indisvalid, i.indisready,
                   pg_get_expr(i.indexprs, i.indrelid)
            FROM pg_index i
            JOIN pg_class idx ON idx.oid = i.indexrelid
            JOIN pg_am am ON am.oid = idx.relam
            JOIN pg_opclass opc ON opc.oid = i.indclass[0]
            WHERE i.indrelid = 'events_event'::regclass
              AND idx.relname = 'events_title_trgm_idx'
        ''')
        rows = cursor.fetchall()
    assert len(rows) == 1
    method, operator_class, valid, ready, expression = rows[0]
    assert (method, operator_class, valid, ready) == ('gin', 'gin_trgm_ops', True, True)
    assert expression and 'upper(' in expression.lower() and 'title' in expression.lower()
