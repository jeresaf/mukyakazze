"""Mixed-load acceptance, using only the guarded synthetic performance database."""
from collections import defaultdict
from datetime import timedelta
from urllib.parse import urlencode

OPERATIONS = ('statistics', 'listing', 'search', 'date_filter', 'report', 'create', 'verify')
BUDGETS = {name: 1000 if name in ('create', 'verify') else 500 for name in OPERATIONS}


def operation_for(client_index, wave):
    return OPERATIONS[(client_index + wave) % len(OPERATIONS)]


def run_mixed(clients, category, venue, total, report):
    from performance_qualification import DAY, guard, require, expect_json, cohort, summarize
    from accounts.models import AuditEvent
    from events.models import Occurrence, Verification

    guard()
    require(len(clients) == 50 and total == 50000, 'Mixed workload requires full scale')
    # Prepare independent review-ready records using public APIs, not direct state writes.
    # Use dates outside the measured report cohort; each writer verifies only once.
    targets = {}
    review_day = (DAY + timedelta(days=150)).isoformat()
    for i, client in enumerate(clients):
        author = clients[(i+1) % len(clients)]
        _, draft = expect_json(author, 'POST', 'events/', 201, {
            'title': f'Synthetic mixed review {i}', 'category_id': str(category.pk),
            'venue_id': str(venue.pk), 'editorial_date': review_day,
            'starts_at': review_day+'T19:00:00+03:00', 'source': 'Synthetic mixed fixture'})
        path = f"events/{draft['id']}/actions/"
        _, submitted = expect_json(author, 'POST', path, 200, {'action':'submit','expected_version':1})
        _, reviewed = expect_json(client, 'POST', path, 200, {
            'action':'review','expected_version':submitted['version'],'reason':'Synthetic review'})
        targets[client.user_id] = (draft['id'], reviewed['version'])

    day = DAY.isoformat()
    query = urlencode({'from':day, 'to':day})
    # The homogeneous workload has already added records; use actual baselines.
    baseline = Occurrence.objects.count()
    day_count = Occurrence.objects.filter(editorial_date=DAY).count()
    day_active = Occurrence.objects.filter(editorial_date=DAY, is_cancelled=False).count()
    active = Occurrence.objects.filter(is_cancelled=False).count()
    indexes = {client.user_id:i for i,client in enumerate(clients)}
    samples = defaultdict(list)
    mixed = {'measurements':{}, 'waves_completed':0, 'expected_requests':len(clients)*len(OPERATIONS),
             'correctness_passed':False, 'latency_targets_met':False}
    report['mixed'] = mixed

    def reconcile():
        created = list(Occurrence.objects.filter(event__title__startswith='Synthetic mixed create ').values_list('pk', flat=True))
        ids = [x[0] for x in targets.values()]
        return {'created':len(created), 'creation_audits':AuditEvent.objects.filter(action='event_created', target_id__in=created).count(),
                'distinct_creation_titles':Occurrence.objects.filter(pk__in=created).order_by().values('event__title').distinct().count(),
                'verified':Occurrence.objects.filter(pk__in=ids, status='VERIFIED').count(),
                'verification_history':Verification.objects.filter(occurrence_id__in=ids, action='verify').count(),
                'verification_audits':AuditEvent.objects.filter(action='event_verify', target_id__in=ids).count(),
                'final_occurrences':Occurrence.objects.count()}

    try:
        for wave in range(len(OPERATIONS)):
            def operation(client):
                i = indexes[client.user_id]
                name = operation_for(i, wave)
                if name == 'create':
                    sample, data = expect_json(client, 'POST', 'events/', 201, {'title':f'Synthetic mixed create {i}'})
                    require(data['status']=='DRAFT' and data['version']==1, 'Mixed creation state mismatch')
                elif name == 'verify':
                    target, version = targets[client.user_id]
                    sample, data = expect_json(client, 'POST', f'events/{target}/actions/', 200, {
                        'action':'verify','expected_version':version,'reason':'Synthetic mixed verification',
                        'method':'Synthetic call','evidence':'Synthetic evidence'})
                    require(data['status']=='VERIFIED' and data['version']==version+1, 'Mixed verification state mismatch')
                elif name == 'statistics':
                    sample, data = expect_json(client, 'GET', 'events/statistics/', 200)
                    require(active <= data['active'] <= active+len(clients), 'Mixed statistics total outside write bounds')
                elif name == 'report':
                    sample, data = expect_json(client, 'GET', 'reports/?'+query, 200)
                    require(data['active']==day_active and sum(x['count'] for x in data['by_status'])==day_active,
                            'Mixed report total mismatch')
                else:
                    path = 'events/'
                    if name == 'search':
                        # Distinct selective terms distributed across the seeded dataset.
                        title = f'Performance seed {(i*997+wave*71)%total:06d}'
                        path += '?'+urlencode({'search':title})
                    elif name == 'date_filter':
                        path += '?'+query
                    sample, data = expect_json(client, 'GET', path, 200)
                    if name == 'search':
                        require(data['count']==1 and len(data['results'])==1 and data['results'][0]['title']==title,
                                'Mixed search identity mismatch')
                    elif name == 'date_filter':
                        require(data['count']==day_count, 'Mixed date count mismatch')
                    else:
                        require(baseline <= data['count'] <= baseline+len(clients), 'Mixed listing total outside write bounds')
                    require(len(data['results'])==min(25,data['count']) and
                            len({r['id'] for r in data['results']})==len(data['results']), 'Mixed pagination mismatch')
                return name, sample
            for name, sample in cohort(clients, operation):
                samples[name].append(sample)
            mixed['waves_completed'] += 1
            mixed['measurements'] = {name:summarize(values, BUDGETS[name]) for name,values in samples.items()}
    finally:
        # No write retries, even when the server loses an acknowledgement.
        mixed['reconciliation'] = reconcile()
    counts = mixed['reconciliation']
    n = len(clients)
    require(all(counts[key]==n for key in ('created','creation_audits','distinct_creation_titles','verified',
                                          'verification_history','verification_audits')), 'Mixed write reconciliation failed')
    require(counts['final_occurrences']==baseline+n, 'Mixed final occurrence count mismatch')
    require(all(Occurrence.objects.filter(pk=pk, version=version+1, status='VERIFIED').exists()
                for pk,version in targets.values()), 'Mixed final verification version mismatch')
    require(all(len(samples[name])==n for name in OPERATIONS), 'Mixed workload sample count mismatch')
    mixed['correctness_passed'] = True
    mixed['latency_targets_met'] = all(mixed['measurements'][name]['budget_met'] for name in OPERATIONS)
