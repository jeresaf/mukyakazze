from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connection, connections, transaction
from catalog.directory import directory_lock, report_issue_lock


def try_lock(shared, key):
    # Independent database connection; the calling transaction must remain open.
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            if shared:
                cursor.execute('SELECT pg_try_advisory_xact_lock_shared(%s)', [key])
            else:
                cursor.execute('SELECT pg_try_advisory_xact_lock(%s)', [key])
            return cursor.fetchone()[0]
    finally:
        connections.close_all()


@pytest.mark.django_db
def test_report_readers_coexist_but_writers_are_fenced():
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            directory_lock(shared=True)
            assert pool.submit(try_lock, True, 726202602).result(timeout=10)
            assert not pool.submit(try_lock, False, 726202602).result(timeout=10)
            report_issue_lock()
            assert not pool.submit(try_lock, False, 726202603).result(timeout=10)


@pytest.mark.django_db
def test_writer_excludes_report_readers():
    with ThreadPoolExecutor(max_workers=1) as pool:
        directory_lock()
        assert not pool.submit(try_lock, True, 726202602).result(timeout=10)
