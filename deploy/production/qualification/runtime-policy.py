"""Fixture-only effective privilege and functional checks, under real runtime login."""
import os
import sys
from functools import partial
from unittest.mock import patch
from uuid import uuid4

import django
import pyotp

if (os.environ.get('MUK_PRIVILEGE_FIXTURE') != '1' or
        os.environ.get('POSTGRES_DB') != 'muk_prod_fixture' or
        os.environ.get('POSTGRES_HOST') != 'fixture-db' or
        os.environ.get('POSTGRES_USER') != 'fixture_runtime' or
        os.environ.get('DJANGO_SETTINGS_MODULE') != 'config.production'):
    raise SystemExit('Refusing privilege qualification outside disposable fixture')

django.setup()
from django.db import connection, transaction, DatabaseError
from django.test import Client, override_settings

READ = set('accounts_user accounts_user_groups accounts_user_user_permissions accounts_auditevent accounts_loginbucket auth_group auth_group_permissions auth_permission django_content_type django_migrations django_session catalog_category catalog_country catalog_city catalog_area catalog_venue catalog_promoter catalog_sponsor catalog_mediaasset events_event events_occurrence events_price events_verification events_eventattachment editorial_issue editorial_issueevent editorial_comingup editorial_renderjob editorial_renderartifact'.split())
MUTABLE = set('accounts_user accounts_loginbucket catalog_category catalog_country catalog_city catalog_area catalog_venue catalog_promoter catalog_sponsor catalog_mediaasset events_event events_occurrence editorial_issue editorial_renderjob'.split())
READ.update({'editorial_artifactversion', 'editorial_artifactreference'})
MUTABLE.add('editorial_artifactversion')
READ.update({'accounts_accountsecurity', 'accounts_accountrecovery'})
MUTABLE.update({'accounts_accountsecurity', 'accounts_accountrecovery'})
READ.update({'editorial_magazinepublication', 'editorial_publicationversion', 'editorial_publicationdecision',
             'editorial_publicationrecipient', 'editorial_distributionevent'})
MUTABLE.update({'editorial_publicationversion', 'editorial_publicationrecipient'})
REPLACE = set('django_session events_price editorial_issueevent'.split())
REINSERT = set('accounts_user_groups events_eventattachment editorial_comingup'.split())
APPEND = {'accounts_auditevent', 'events_verification', 'editorial_renderartifact', 'editorial_artifactreference',
          'editorial_magazinepublication', 'editorial_publicationdecision', 'editorial_distributionevent'}

with connection.cursor() as cur:
    cur.execute("SELECT current_user, current_database(), ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")
    assert cur.fetchone() == ('fixture_runtime', 'muk_prod_fixture', True)
    cur.execute("SELECT has_database_privilege(current_user,current_database(),'CREATE'), has_database_privilege(current_user,current_database(),'TEMP'), has_schema_privilege(current_user,'public','CREATE')")
    assert cur.fetchone() == (False, False, False)
    cur.execute("SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p')")
    assert {r[0] for r in cur.fetchall()} == READ, 'Schema inventory changed: review policy'
    for table in sorted(READ):
        expected = {'SELECT'}
        if table in MUTABLE | REPLACE | REINSERT | APPEND:
            expected.add('INSERT')
        if table in MUTABLE | REPLACE:
            expected.add('UPDATE')
        if table in REPLACE | REINSERT:
            expected.add('DELETE')
        for privilege in ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER'):
            cur.execute('SELECT has_table_privilege(current_user,%s,%s)', ('public.'+table, privilege))
            assert cur.fetchone()[0] == (privilege in expected), (table, privilege)
    cur.execute("SELECT c.relname, has_sequence_privilege(current_user,c.oid,'USAGE'), has_sequence_privilege(current_user,c.oid,'SELECT'), has_sequence_privilege(current_user,c.oid,'UPDATE') FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='S'")
    sequences = cur.fetchall()
    writable_sequences = {'accounts_user_groups_id_seq', 'events_eventattachment_id_seq', 'editorial_artifactreference_id_seq'}
    assert writable_sequences <= {r[0] for r in sequences}
    for name, usage, select, update in sequences:
        assert (usage, select, update) == (name in writable_sequences, False, False), name

# Roll back every attempted statement, including unexpected success. No destructive
# statement is ever committed. SQLSTATE 42501 proves the database refused it.
for statement in (
    'UPDATE accounts_auditevent SET action=action WHERE false',
    'DELETE FROM accounts_auditevent WHERE false',
    'UPDATE events_verification SET action=action WHERE false',
    'DELETE FROM events_verification WHERE false',
    'DELETE FROM events_occurrence WHERE false',
    'DELETE FROM accounts_user WHERE false',
    'DELETE FROM accounts_accountsecurity WHERE false',
    'DELETE FROM accounts_accountrecovery WHERE false',
    'UPDATE auth_permission SET codename=codename WHERE false',
    'DELETE FROM django_migrations WHERE false',
    'DELETE FROM editorial_renderjob WHERE false',
    'UPDATE editorial_renderartifact SET name=name WHERE false',
    'DELETE FROM editorial_renderartifact WHERE false',
    'DELETE FROM editorial_artifactversion WHERE false',
    'DELETE FROM editorial_artifactreference WHERE false',
    'UPDATE editorial_publicationdecision SET reason=reason WHERE false',
    'DELETE FROM editorial_publicationversion WHERE false',
    'DELETE FROM editorial_distributionevent WHERE false',
    'TRUNCATE accounts_auditevent',
    'ALTER TABLE events_verification DISABLE TRIGGER ALL',
    'CREATE TABLE public.privilege_probe (id integer)',
    'CREATE TEMP TABLE privilege_probe (id integer)',
):
    try:
        with transaction.atomic():
            with connection.cursor() as cur:
                cur.execute(statement)
            transaction.set_rollback(True)
    except DatabaseError as exc:
        assert getattr(exc.__cause__, 'sqlstate', None) == '42501', statement
    else:
        raise AssertionError('Unexpected authority: '+statement)

# Reuse the already-qualified real API acceptance with the production settings,
# actual restricted DB login and secure same-origin Django test requests.
# No pytest DB setup: all data is intentionally persisted in the disposable DB.
sys.path.insert(0, '/app/tests')
import test_editorial
import test_weekly_acceptance
from django.contrib.auth.models import Group
from django.utils import timezone
from accounts.models import AccountSecurity, User
from accounts.strong_auth import authorize_enrollment
from editorial.models import Issue
from editorial.render_jobs import claim_job, fail_job

assert not User.objects.exists(), 'Fixture must start without users'
secure_client = partial(Client, HTTP_HOST=os.environ['MUK_ADMIN_HOST'],
                        HTTP_X_FORWARDED_PROTO='https',
                        HTTP_REFERER='https://'+os.environ['MUK_ADMIN_HOST']+'/')
base = test_editorial.BASE
password = test_editorial.PASSWORD
seeds = {}


def fixture_staff(role):
    user = User.objects.create_user(role.lower()+'@example.test', password)
    user.groups.add(Group.objects.get(name=role))
    browser = secure_client(enforce_csrf_checks=True)
    token = browser.get(base+'auth/session/').json()['csrf_token']
    assert test_editorial.write(browser, token, 'post', base+'auth/login/',
                                {'email': user.email, 'password': password}).status_code == 403
    authorization = authorize_enrollment(user, AccountSecurity.objects.create(user=user))
    stage = test_editorial.write(browser, token, 'post', base+'auth/login/',
                                 {'email': user.email, 'password': password})
    assert stage.status_code == 202 and stage.json()['stage'] == 'enrollment'
    token = stage.json()['csrf_token']
    assert browser.get(base+'auth/session/').json()['user'] is None
    setup = test_editorial.write(browser, token, 'post', base+'auth/factor/', {'authorization': authorization})
    assert setup.status_code == 200, setup.content
    seed = seeds[role] = setup.json()['setup_key']
    request_time = timezone.now()
    code = pyotp.TOTP(seed).at(int(request_time.timestamp()) - 30)
    with patch('django.utils.timezone.now', return_value=request_time):
        enrolled = test_editorial.write(browser, token, 'put', base+'auth/factor/', {'code': code})
    assert enrolled.status_code == 200 and len(enrolled.json()['recovery_codes']) == 8, enrolled.content
    user.refresh_from_db()
    return browser, enrolled.json()['csrf_token'], user


test_weekly_acceptance.staff = fixture_staff
test_weekly_acceptance.test_weekly_edition_from_collection_to_independent_approval()

# Exercise ordinary staff administration, group replacement, session revocation
# and logout under the restricted principal as well.
c = secure_client(enforce_csrf_checks=True)
token = c.get(base+'auth/session/').json()['csrf_token']
r = test_editorial.write(c, token, 'post', base+'auth/login/', {'email':'administrator@example.test','password':password})
assert r.status_code == 202 and r.json()['stage'] == 'challenge'
code = pyotp.TOTP(seeds['Administrator'])
request_time = timezone.now()
current = int(request_time.timestamp())
with patch('django.utils.timezone.now', return_value=request_time):
    r = test_editorial.write(c, r.json()['csrf_token'], 'post', base+'auth/challenge/', {'code': code.at(current)})
    assert r.status_code == 200, r.content
    r = test_editorial.write(c, r.json()['csrf_token'], 'post', base+'auth/step-up/',
                             {'password': password, 'code': code.at(current + 30)})
assert r.status_code == 200, r.content
token = r.json()['csrf_token']
assert not c.get(base+'auth/session/').json()['permissions']['magazine_receipts']
receipt = c.get('/api/v1/magazine-receipts/')
assert receipt.status_code == 404 and 'no-store' in receipt['Cache-Control']
r = test_editorial.write(c, token, 'post', base+'users/', {'email':'privilege-probe@example.test','display_name':'Fixture probe','password':'Fixture-only-privilege-57!','roles':['Collector']})
assert r.status_code == 201, r.content
user = r.json(); path = base+'users/'+user['id']+'/'
r = test_editorial.write(c, token, 'patch', path, {'expected_version':user['session_version'],'roles':['Verifier']})
assert r.status_code == 200 and r.json()['roles']==['Verifier'], r.content
r = test_editorial.write(c, token, 'post', path+'revoke/', {'expected_version':r.json()['session_version']})
assert r.status_code == 200, r.content
# Exercise the attachment identity sequence and replacement/deletion paths.
r = test_editorial.write(c, token, 'post', base+'events/', {'title':'Fixture attachment probe'})
assert r.status_code == 201, r.content
row = r.json(); event_path = base+'events/'+row['id']+'/'
photo = test_editorial.create_image(c, token, 'photo')
for ids in ([photo], []):
    r = test_editorial.write(c, token, 'put', event_path+'attachments/', {'expected_version':row['version'],'asset_ids':ids})
    assert r.status_code == 200, r.content
    row = r.json()
    assert len(c.get(event_path+'attachments/').json()['images']) == len(ids)
for tiers in ([{'tier':'VIP','kind':'PAID','amount_ugx':20000}], []):
    r = test_editorial.write(c, token, 'put', event_path+'ticket-tiers/', {'expected_version':row['version'],'tiers':tiers})
    assert r.status_code == 200, r.content
    row = r.json()
    assert len(c.get(event_path+'ticket-tiers/').json()['tiers']) == len(tiers)
issue_path = base + f'issues/{Issue.objects.get().pk}/'
decision = c.get(issue_path + 'review/').json()
assert decision['state'] == 'APPROVED'
with override_settings(RENDER_ARTIFACT_ROOT='/fixture-only/no-artifacts'):
    r = test_editorial.write(c, token, 'post', issue_path + 'render-jobs/', {
        'expected_version': decision['version'], 'fingerprint': decision['fingerprint'],
        'decision_id': decision['decision_id'], 'request_id': str(uuid4()),
    })
    assert r.status_code == 202, r.content
    render = claim_job('synthetic-privilege-fixture', 'sha256:' + 'a' * 64)
    assert str(render.pk) == r.json()['id']
    assert fail_job(render.pk, render.attempt, 'RENDER_FAILED')
    assert c.get(issue_path + f'render-jobs/{render.pk}/').json()['state'] == 'FAILED'
assert test_editorial.write(c, token, 'post', base+'auth/logout/', {}).status_code == 204
print('Runtime ACL inventory, 22 denied SQL operations, privileged MFA and step-up, and seven-event editorial acceptance passed.')
