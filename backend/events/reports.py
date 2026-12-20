"""Bounded operational reports; editorial dates select the occurrence cohort."""
from collections import Counter, defaultdict
from io import BytesIO
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell.cell import Cell, ILLEGAL_CHARACTERS_RE
from rest_framework import permissions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.models import User
from catalog.directory import directory_lock, report_issue_lock
from editorial.models import Issue
from editorial.readiness import review_state
from .api import scope, KAMPALA
from .models import STATES, Verification

REPORT_DIMENSIONS = ('status', 'is_cancelled', 'editorial_date', 'event__category_id', 'event__category__label',
                     'venue_id', 'venue__name', 'venue__area_id', 'venue__area__name', 'venue__area__city__name')


STAFF_DIMENSIONS = (('event__created_by_id', 'creator_occurrences'), ('submitted_by_id', 'current_submissions'),
                    ('assigned_collector_id', 'collection_assignments'), ('assigned_reviewer_id', 'review_assignments'))


class ReportAccess(permissions.BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return u.is_authenticated and u.has_perm('events.view_occurrence') and u.has_perm('events.manage_all_occurrences')


def period(params):
    if set(params) - {'from', 'to'} or any(len(params.getlist(k)) != 1 for k in params):
        raise serializers.ValidationError('Use one from and one to editorial date.')
    today = timezone.now().astimezone(KAMPALA).date()
    field = serializers.DateField(input_formats=['%Y-%m-%d'])
    start = field.run_validation(params.get('from', today.replace(day=1).isoformat()))
    end = field.run_validation(params.get('to', today.isoformat()))
    if start > end or (end-start).days > 365:
        raise serializers.ValidationError('Choose an inclusive date range of 1–366 days.')
    return start, end


def breakdown(rows, id_key, label_keys):
    counts = Counter()
    for r in rows:
        key = (str(r[id_key]) if r[id_key] else None, ' / '.join(str(r[k]) for k in label_keys if r[k]) or 'Not specified')
        counts[key] += r['occurrence_count']
    return [{'id':key, 'label':label, 'count':n} for (key,label),n in sorted(counts.items(),key=lambda x:(-x[1],x[0][1],x[0][0] or ''))]


@transaction.atomic
def report_snapshot(user, start, end):
    """Materialize report inputs while occurrence and issue updates are fenced."""
    directory_lock(shared=True)
    qs = scope(user).filter(editorial_date__range=(start,end))
    # Aggregate identical report dimensions in PostgreSQL; do not transmit
    # one dictionary (or UUID in a large IN list) per occurrence.
    include_staff = user.has_perm('accounts.manage_accounts')
    dimensions = list(REPORT_DIMENSIONS)
    if include_staff:
        dimensions.extend(key for key, _ in STAFF_DIMENSIONS)
    # The shared directory lock keeps the same scoped cohort across reads.
    # Probe at most 5001 rows before grouping so oversized requests cannot
    # trigger a full aggregation. Accepted cohorts need no UUID self-join.
    cohort = qs.order_by()
    size = cohort.values('pk')[:5001].count()
    if size > 5000:
        raise serializers.ValidationError('More than 5000 occurrences; narrow the report dates.')
    rows = list(cohort.values(*dimensions).annotate(occurrence_count=Count('pk'))) if size else []
    total = sum(r['occurrence_count'] for r in rows)
    if total != size:
        raise serializers.ValidationError('Report cohort changed; request the report again.')
    active = [r for r in rows if not r['is_cancelled']]
    # Keep review history per occurrence, not per aggregate group. The shared
    # directory lock continues to fence occurrence writers across both reads.
    active_ids = qs.filter(is_cancelled=False).order_by().values('pk')
    decisions = list(Verification.objects.filter(occurrence_id__in=active_ids,action__in=['submit','review','verify','return','reject','reopen']).order_by('occurrence_id','version').values('occurrence_id','actor_id','action','created_at')[:20001])
    if len(decisions)>20000:
        raise serializers.ValidationError('More than 20000 review actions; narrow the report dates.')
    users = None
    if include_staff:
        actor_ids = {r[key] for r in active for key, _ in STAFF_DIMENSIONS if r[key]}
        actor_ids.update(d['actor_id'] for d in decisions if d['action'] == 'verify')
        users = dict(User.objects.filter(pk__in=actor_ids).values_list('pk', 'display_name'))
    issue_rows = None
    if user.has_perm('editorial.view_issue'):
        cohort = Issue.objects.filter(week_start__range=(start,end))
        # The shared directory lock prevents issue writers from changing this
        # cohort between the existence check and the locked readiness scan.
        if cohort.exists():
            report_issue_lock()
            issues = list(cohort.select_for_update().order_by('week_start','pk'))
        else:
            issues = []
        issue_rows = []
        for i in issues:
            state=review_state(i,user)
            counts = i.entries.aggregate(selected=Count('pk'), picks=Count('pk', filter=Q(rank__isnull=False)),
                                         paid_disclosures=Count('pk', filter=Q(paid_feature=True)))
            issue_rows.append({'number':i.number,'week_start':i.week_start.isoformat(),'state':state['state'],'ready':state['ready'], 'checks_passed':sum(c['passed'] for c in state['checks']),'checks_total':len(state['checks']), **counts})
    return total, active, decisions, users, issue_rows


def build_report(user, params):
    start, end = period(params)
    total, active, decisions, users, issues = report_snapshot(user, start, end)
    active_count = sum(r['occurrence_count'] for r in active)
    statuses = Counter(); dates = Counter()
    for r in active:
        statuses[r['status']] += r['occurrence_count']
        dates[r['editorial_date']] += r['occurrence_count']
    last_submit = {}; durations = []; actions = Counter()
    for d in decisions:
        key,action = d['occurrence_id'],d['action']; actions[action]+=1
        if action=='submit': last_submit[key]=d['created_at']
        elif action in ('verify','return','reject','reopen'):
            submitted = last_submit.pop(key,None)
            if action=='verify' and submitted is not None and submitted<=d['created_at']:
                durations.append((d['created_at']-submitted).total_seconds()/3600)
    report = {'from':start.isoformat(),'to':end.isoformat(),'active':active_count,'cancelled':total-active_count,
              'by_status':[{'label':s,'count':statuses[s]} for s,_ in STATES],
              'categories':breakdown(active,'event__category_id',['event__category__label']),
              'venues':breakdown(active,'venue_id',['venue__name','venue__area__name']),
              'areas':breakdown(active,'venue__area_id',['venue__area__city__name','venue__area__name']),
              'by_date':[{'label':d.isoformat(),'count':n} for d,n in sorted(dates.items())],
              'verification':{'actions':[{'label':s,'count':actions[s]} for s in ('submit','review','verify','return','reject','reopen')], 'completed_cycles':len(durations),'mean_hours':round(sum(durations)/len(durations),2) if durations else None},
              'staff':None,'issues':issues}
    if users is not None:
        staff = defaultdict(Counter)
        for r in active:
            for key,label in STAFF_DIMENSIONS:
                if r[key]: staff[r[key]][label]+=r['occurrence_count']
        for d in decisions:
            if d['action']=='verify': staff[d['actor_id']]['verify_actions']+=1
        fields = ('creator_occurrences','current_submissions','collection_assignments','review_assignments','verify_actions')
        report['staff']=[{'id':str(k),'label':users[k] or str(k),**{f:v[f] for f in fields}} for k,v in sorted(staff.items(),key=lambda x:str(x[0])) if k in users]
    return report


def report_workbook(report):
    wb=Workbook(); summary=wb.active; summary.title='Summary'
    def write(sheet, values):
        # Type untrusted labels before append. Looking up sheet.max_row and
        # indexing the last row on every append scans all previous cells.
        cells = []
        for value in values:
            if isinstance(value, str):
                cell = Cell(sheet, value=ILLEGAL_CHARACTERS_RE.sub('', value))
                cell.data_type = 's'
                cells.append(cell)
            else:
                cells.append(value)
        sheet.append(cells)
    for row in [('Metric','Value'),('From editorial date',report['from']),('To editorial date',report['to']),('Active occurrences',report['active']),('Cancelled occurrences',report['cancelled']),('Verified cycles',report['verification']['completed_cycles']),('Mean hours, submit to verify',report['verification']['mean_hours']),('Definition','Active occurrences by editorial date; historical review actions in that cohort; issue reports by week start. Paid disclosures are not revenue.')]: write(summary,row)
    for key,title in [('by_status','Statuses'),('categories','Categories'),('venues','Venues'),('areas','Areas'),('by_date','Dates')]:
        sheet=wb.create_sheet(title); write(sheet,['Label','Count'])
        for row in report[key]: write(sheet,[row['label'],row['count']])
    sheet=wb.create_sheet('Review actions'); write(sheet,['Action','Count'])
    for row in report['verification']['actions']: write(sheet,[row['label'],row['count']])
    for key,title,cols in [('staff','Staff',['id','label','creator_occurrences','current_submissions','collection_assignments','review_assignments','verify_actions']),('issues','Issues',['number','week_start','state','ready','checks_passed','checks_total','selected','picks','paid_disclosures'])]:
        if report[key] is not None:
            sheet=wb.create_sheet(title); write(sheet,cols)
            for row in report[key]: write(sheet,[row[c] for c in cols])
    for sheet in wb:
        sheet.freeze_panes='A2'; sheet.auto_filter.ref=sheet.dimensions
        for col in sheet.columns:
            sheet.column_dimensions[col[0].column_letter].width=min(60,max(14,max(len(str(c.value or '')) for c in col)+2))
    out=BytesIO(); wb.save(out); return out.getvalue()


class OperationalReports(APIView):
    permission_classes=[ReportAccess]
    def get(self,request):
        response=Response(build_report(request.user,request.query_params)); response['Cache-Control']='no-store'; return response


class OperationalReportExport(APIView):
    permission_classes=[ReportAccess]
    def get(self,request):
        response=HttpResponse(report_workbook(build_report(request.user,request.query_params)),content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition']='attachment; filename="mukyakazze-operational-report.xlsx"'; response['Cache-Control']='no-store'; return response
