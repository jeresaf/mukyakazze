"""Magazine evidence rules for the offline Q05 release preflight."""
from datetime import datetime, timedelta
import re

REVIEW_WINDOW = timedelta(days=30)
DIGEST = re.compile(r'[0-9a-f]{64}')
IMAGE = re.compile(r'sha256:[0-9a-f]{64}')
RUN_URL = re.compile(r'https://github\.com/jeresaf/mukyakazze/actions/runs/[1-9][0-9]*')
WORKFLOWS = {
    'Admin backup and recovery qualification', 'Admin browser qualification', 'Admin performance baseline',
    'Admin release evidence qualification', 'Dependency security audit', 'Encrypted backup transport qualification',
    'End-to-end magazine qualification', 'Isolated magazine rendering job qualification',
    'Offline magazine export qualification', 'Phase 01 qualification', 'Production HTTPS candidate qualification',
    'Phase 07B infrastructure qualification',
    'Phase 07C operational reliability qualification',
    'Phase 07D disaster recovery qualification',
}
APPROVERS = {'release_owner', 'infrastructure_operator', 'security_reviewer', 'editorial_owner'}
ALERT_UNITS = {
    'https_unavailable': 'count', 'tls_expiry': 'days', 'monitor_silence': 'minutes',
    'queue_age': 'seconds', 'stale_attempt': 'count', 'render_failures': 'count',
    'custody_integrity': 'count', 'custody_capacity': 'percent', 'backup_freshness': 'minutes',
    'restore_drill_age': 'days',
}
ADMIN_BUDGETS = {name: 500 for name in ('statistics', 'listing', 'search', 'date_filter', 'report')}
ADMIN_BUDGETS.update(create=1000, verify=1000)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def fields(data, names):
    require(isinstance(data, dict) and set(data) == set(names), 'Missing or unknown magazine evidence field')
    return data


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def text(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 200 and value == value.strip()


def checked(data, checks):
    require(all(data[name] is True for name in checks), 'Required magazine control is unverified')


def timestamp(value):
    require(isinstance(value, str) and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', value),
            'Use an explicit UTC timestamp for magazine evidence')
    return datetime.fromisoformat(value)


def recent(value, now):
    moment = timestamp(value)
    require(now - REVIEW_WINDOW <= moment <= now, 'Magazine evidence is stale or future-dated')
    return moment


def qualification(details, refs, commit, attachment):
    fields(details, {'hosted_run'})
    require(isinstance(details['hosted_run'], str) and RUN_URL.fullmatch(details['hosted_run']), 'Invalid hosted run link')
    fields(refs, {'hosted_workflows', 'acceptance', 'visual', 'recovery'})
    workflows = attachment(refs['hosted_workflows'], machine_readable=True)
    require(isinstance(workflows, list) and len(workflows) == len(WORKFLOWS), 'Incomplete hosted workflow inventory')
    for entry in workflows:
        fields(entry, {'name', 'status', 'conclusion', 'headSha', 'url'})
        require(entry['status'] == 'completed' and entry['conclusion'] == 'success' and entry['headSha'] == commit
                and isinstance(entry['url'], str) and RUN_URL.fullmatch(entry['url']), 'Unqualified hosted workflow')
    require({item['name'] for item in workflows} == WORKFLOWS and
            len({item['url'] for item in workflows}) == len(WORKFLOWS)
            and next(item['url'] for item in workflows if item['name'] == 'End-to-end magazine qualification')
            == details['hosted_run'], 'Hosted qualification provenance mismatch')
    acceptance = attachment(refs['acceptance'], machine_readable=True)
    fields(acceptance, {'commit', 'renderer_image', 'verified_occurrences', 'editions', 'publication_downloads',
                       'privileged_mfa', 'sensitive_operation_step_up'})
    checked(acceptance, {'privileged_mfa', 'sensitive_operation_step_up'})
    require(acceptance['commit'] == commit and isinstance(acceptance['renderer_image'], str)
            and IMAGE.fullmatch(acceptance['renderer_image']) and acceptance['verified_occurrences'] == 11
            and acceptance['publication_downloads'] == 4, 'Incomplete end-to-end acceptance')
    editions = acceptance['editions']
    require(isinstance(editions, list) and len(editions) == 2, 'Missing original and corrected edition')
    for edition, states in zip(editions, (('EXPIRED', 'WITHDRAWN', 'SUPERSEDED'), ('SUCCEEDED', 'AVAILABLE', 'RELEASED'))):
        fields(edition, {'revision', 'pages', 'manifest', 'bytes', 'files', 'decisions',
                         'job_state', 'custody_state', 'publication_state'})
        files = fields(edition['files'], {'magazine.pdf', 'page-01.png'})
        require(integer(edition['revision'], 1, 2**31 - 1) and edition['pages'] == 6
                and integer(edition['bytes'], 1, 256 * 1024**2)
                and all(isinstance(value, str) and DIGEST.fullmatch(value) for value in (*files.values(), edition['manifest']))
                and (edition['job_state'], edition['custody_state'], edition['publication_state']) == states
                and set(edition['decisions']) == ({'authorize', 'prepare', 'release', 'request', 'supersede'}
                    if states[-1] == 'SUPERSEDED' else {'authorize', 'prepare', 'release', 'request'}),
                'Edition acceptance is incomplete')
    require(editions[0]['revision'] < editions[1]['revision']
            and editions[0]['manifest'] != editions[1]['manifest'], 'Correction evidence does not bind a new revision')
    visual = attachment(refs['visual'], machine_readable=True)
    require(visual['dimensions_px'] == [1080, 1350] and visual['dimensions_pt'] == [810, 1012.5]
            and visual['over_roster_ceiling_rejected'] is True
            and visual['browser_editions'] == [{'revision': row['revision'], 'pages': 6} for row in editions],
            'Visual acceptance does not match the editions')
    for profile, pages in (('minimum', 5), ('typical', 7), ('content_ceiling', 58)):
        require(visual['profiles'][profile]['pages'] == pages, 'Visual evidence omitted a required profile')
    delta = visual['profiles']['minimum']['maximum_pixel_delta_fraction']
    require(type(delta) in (int, float) and 0 <= delta <= .002, 'Visual comparison exceeded tolerance')
    recovery = attachment(refs['recovery'], machine_readable=True)
    require(recovery['restored_versions'] == 2 and set(recovery['post_snapshot_replayed']) ==
            {'withdrawal', 'recipient_revocation', 'editorial_approval_change', 'account_session_change'},
            'Recovery reconciliation evidence is incomplete')
    checked(recovery, {'ciphertext_corruption_rejected', 'missing_artifact_rejected', 'cleared_sessions',
                      'preserved_artifact_hashes', 'quarantine_and_interruption_confirmed',
                      'authentication_state_quarantined'})


def runtime(details, refs, commit, target, attachment):
    checks = {'web_custody_read_only', 'web_docker_unavailable', 'isolated_renderer', 'separate_operator',
              'restricted_runtime_database', 'https_verified', 'production_receipts_disabled',
              'anonymous_access_denied', 'cross_account_access_denied', 'cold_start_probe_passed',
              'privileged_mfa_enforced', 'sensitive_operation_step_up_verified'}
    images = {'web_image', 'admin_image', 'dispatcher_image', 'renderer_image'}
    fields(details, checks | images | {'mode', 'custody_capacity_mib', 'preview_retention_days'})
    checked(details, checks)
    require(details['mode'] == 'preview' and integer(details['custody_capacity_mib'], 257, 262144)
            and integer(details['preview_retention_days'], 1, 3650)
            and all(isinstance(details[key], str) and IMAGE.fullmatch(details[key]) for key in images),
            'Invalid magazine runtime configuration evidence')
    fields(refs, {'runtime_probe', 'image_provenance', 'target_performance'})
    attachment(refs['runtime_probe'])
    attachment(refs['image_provenance'])
    profile = attachment(refs['target_performance'], machine_readable=True)
    fields(profile, {'source_commit', 'target', 'seed_occurrences', 'concurrent_sessions', 'duration_seconds',
                     'correctness_passed', 'administrative_p95_ms'})
    require(profile['source_commit'] == commit and profile['target'] == target
            and integer(profile['seed_occurrences'], 50000, 2**31 - 1) and integer(profile['concurrent_sessions'], 50, 2**31 - 1)
            and integer(profile['duration_seconds'], 120, 86400) and profile['correctness_passed'] is True,
            'Target workload is incomplete or for another release')
    observed = fields(profile['administrative_p95_ms'], ADMIN_BUDGETS)
    require(all(type(observed[name]) in (float, int) and 0 < observed[name] < budget
                for name, budget in ADMIN_BUDGETS.items()), 'Target workload exceeded the original latency budgets')


def backup(details, refs, now, attachment):
    checks = {'joint_encrypted_backup', 'immutability_tested', 'independent_restore_host', 'keys_separated',
              'copied_sessions_cleared', 'publication_quarantine_verified', 'publication_references_preserved'}
    fields(details, checks | {'rpo_minutes', 'rto_minutes', 'backup_interval_minutes', 'observed_rpo_minutes',
                             'observed_rto_minutes', 'offsite_retention_days', 'preview_retention_days', 'restore_tested_at'})
    checked(details, checks)
    for name in ('rpo_minutes', 'rto_minutes', 'backup_interval_minutes'):
        require(integer(details[name], 1, 525600), 'Missing approved backup objective or interval')
    require(integer(details['offsite_retention_days'], 1, 3650) and
            integer(details['preview_retention_days'], 1, details['offsite_retention_days']),
            'Backup retention does not cover preview retention')
    require(details['backup_interval_minutes'] <= details['rpo_minutes'], 'Backup interval exceeds approved RPO')
    for name in ('rpo_minutes', 'rto_minutes'):
        measured = details['observed_' + name]
        require(type(measured) in (int, float) and 0 <= measured <= details[name], 'Observed recovery missed approved objectives')
    recent(details['restore_tested_at'], now)
    fields(refs, {'approved_retention_and_objectives', 'offsite_immutability_probe', 'independent_restore_report'})
    for record in refs.values():
        attachment(record)


def monitoring(details, refs, now, backup_details, attachment):
    fields(details, {'dashboard', 'incident_owner', 'alerts'})
    require(text(details['dashboard']) and text(details['incident_owner']), 'Missing monitoring owner or dashboard')
    for name, alert in fields(details['alerts'], ALERT_UNITS).items():
        fields(alert, {'threshold', 'unit', 'owner', 'severity', 'tested_at'})
        require(alert['unit'] == ALERT_UNITS[name] and integer(alert['threshold'], 1, 525600)
                and text(alert['owner']) and alert['severity'] in ('page', 'ticket'), 'Malformed monitoring threshold')
        recent(alert['tested_at'], now)
    alerts = details['alerts']
    require(alerts['custody_capacity']['threshold'] < 100
            and alerts['backup_freshness']['threshold'] <= backup_details['rpo_minutes']
            and alerts['restore_drill_age']['threshold'] <= REVIEW_WINDOW.days,
            'Monitoring would detect a violation too late')
    for name in ('https_unavailable', 'stale_attempt', 'custody_integrity'):
        require(alerts[name]['threshold'] == 1 and alerts[name]['severity'] == 'page',
                'Critical availability or integrity alerts must page on first breach')
    fields(refs, {'alert_delivery_record', 'monitoring_and_incident_runbook'})
    for record in refs.values():
        attachment(record)


def rollback(details, refs, now, attachment):
    checks = {'previous_images_pinned', 'application_rollback_rehearsed', 'joint_restore_rehearsed',
              'schema_compatibility_verified', 'release_abort_exercised', 'destructive_migration_reversal_disabled'}
    fields(details, checks | {'operator', 'tested_at'})
    checked(details, checks)
    require(text(details['operator']), 'Rollback has no operator')
    recent(details['tested_at'], now)
    fields(refs, {'rollback_runbook', 'rollback_rehearsal'})
    for record in refs.values():
        attachment(record)


def governance(details, refs, now, reviewers, rollback_details, attachment):
    fields(details, {'delivery_policy', 'release_scope', 'approvals'})
    require(details['delivery_policy'] == 'simulation_only' and details['release_scope'] == 'private_preview_operations',
            'Unsupported magazine release scope')
    principals = {}
    for role, approval in fields(details['approvals'], APPROVERS).items():
        fields(approval, {'principal', 'decision', 'approved_at'})
        require(text(approval['principal']) and approval['decision'] == 'approved_for_owner_review',
                'Missing affirmative governance review')
        recent(approval['approved_at'], now)
        principals[role] = approval['principal']
    require(len({name.casefold() for name in principals.values()}) == len(APPROVERS), 'Approval duties are not independent')
    require(reviewers['magazine_governance'] == principals['release_owner']
            and reviewers['magazine_runtime'] == principals['security_reviewer']
            and rollback_details['operator'] == principals['infrastructure_operator']
            and reviewers['magazine_rollback'].casefold() != rollback_details['operator'].casefold(),
            'Release ownership or review separation mismatch')
    fields(refs, APPROVERS)
    for record in refs.values():
        attachment(record)


def verify(reviews, *, commit, target, now, attachment):
    scopes = {'magazine_qualification': 'synthetic', 'magazine_governance': 'governance'}
    documents = {}
    for name, (document, reviewer) in reviews.items():
        fields(document, {'format', 'source_commit', 'target', 'scope', 'reviewed_at', 'details', 'attachments'})
        require(type(document['format']) is int and document['format'] == 1 and document['source_commit'] == commit
                and document['target'] == target and document['scope'] == scopes.get(name, 'target-equivalent')
                and text(reviewer), 'Magazine evidence has the wrong identity, scope or format')
        recent(document['reviewed_at'], now)
        documents[name] = document['details'], document['attachments']
    backup_details, backup_refs = documents['magazine_backup_retention']
    runtime_details, runtime_refs = documents['magazine_runtime']
    rollback_details, rollback_refs = documents['magazine_rollback']
    qualification(*documents['magazine_qualification'], commit, attachment)
    runtime(runtime_details, runtime_refs, commit, target, attachment)
    backup(backup_details, backup_refs, now, attachment)
    require(runtime_details['preview_retention_days'] == backup_details['preview_retention_days'],
            'Runtime and approved preview retention differ')
    monitoring(*documents['magazine_monitoring'], now, backup_details, attachment)
    rollback(rollback_details, rollback_refs, now, attachment)
    governance(*documents['magazine_governance'], now, {key: value[1] for key, value in reviews.items()},
               rollback_details, attachment)
