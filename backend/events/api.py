from datetime import timedelta, time
from functools import cache
from types import SimpleNamespace
from zoneinfo import ZoneInfo
from django.contrib.postgres.expressions import ArraySubquery
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Exists, F, FilteredRelation, OuterRef, Q
from django.utils import timezone
from rest_framework import generics, permissions, serializers
from rest_framework.generics import get_object_or_404
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.serializers import StrictSerializer
from accounts.services import audit
from accounts.models import AuditEvent
from catalog.directory import directory_lock
from catalog.models import Category, Venue, Promoter, MediaAsset
from .models import Event, EventAttachment, Occurrence, Price, Verification, STATES, PRICE_TYPES

KAMPALA = ZoneInfo('Africa/Kampala')
EVENT_FIELDS = ('title','category_id','promoter_id','description')
OCC_FIELDS = ('venue_id','poster_id','editorial_date','starts_at','ends_at','source','notes')
PRICE_FIELDS = {'price_type':'kind','amount_ugx':'amount_ugx','price_note':'note','ticket_url':'ticket_url'}
REFERENCES = {'category_id':Category,'promoter_id':Promoter,'venue_id':Venue,'poster_id':MediaAsset}

class EventInput(StrictSerializer):
    title = serializers.CharField(max_length=200, required=False)
    category_id = serializers.UUIDField(required=False, allow_null=True)
    promoter_id = serializers.UUIDField(required=False, allow_null=True)
    description = serializers.CharField(max_length=5000, required=False, allow_blank=True)
    venue_id = serializers.UUIDField(required=False, allow_null=True)
    poster_id = serializers.UUIDField(required=False, allow_null=True)
    editorial_date = serializers.DateField(required=False, allow_null=True)
    starts_at = serializers.DateTimeField(required=False, allow_null=True, default_timezone=KAMPALA)
    ends_at = serializers.DateTimeField(required=False, allow_null=True, default_timezone=KAMPALA)
    source = serializers.CharField(max_length=500, required=False, allow_blank=True)
    notes = serializers.CharField(max_length=5000, required=False, allow_blank=True)
    price_type = serializers.ChoiceField(choices=PRICE_TYPES, required=False)
    amount_ugx = serializers.IntegerField(min_value=0, max_value=999999999999, required=False, allow_null=True)
    price_note = serializers.CharField(max_length=250, required=False, allow_blank=True)
    ticket_url = serializers.URLField(max_length=500, required=False, allow_blank=True)

    def validate_ticket_url(self, value):
        if value and not value.lower().startswith(('http://','https://')):
            raise serializers.ValidationError('Use an HTTP or HTTPS URL.')
        return value

class CreateInput(EventInput):
    title = serializers.CharField(max_length=200)

class EditInput(EventInput):
    expected_version = serializers.IntegerField(min_value=1)
    def validate(self, attrs):
        if len(attrs) == 1:
            raise serializers.ValidationError('No changes supplied.')
        return attrs

class ActionInput(StrictSerializer):
    expected_version = serializers.IntegerField(min_value=1)
    action = serializers.ChoiceField(choices=['submit','review','verify','return','reject','reopen','cancel','restore'])
    reason = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    method = serializers.CharField(max_length=100, required=False, allow_blank=True)
    evidence = serializers.CharField(max_length=3000, required=False, allow_blank=True)

class EventAccess(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.has_perm('events.view_occurrence')

def scope(user):
    qs = Occurrence.objects.select_related('event','event__category','event__promoter','venue','venue__area','venue__area__city','poster').defer('poster__content')
    if not user.has_perm('events.manage_all_occurrences'):
        if user.has_perm('events.review_occurrence'):
            qs = qs.filter(Q(event__created_by=user) | Q(assigned_collector=user) | ~Q(status='DRAFT'))
        else:
            qs = qs.filter(Q(event__created_by=user) | Q(assigned_collector=user))
    return qs

def can_edit(user, row):
    return user.has_perm('events.change_occurrence') and (user.has_perm('events.manage_all_occurrences') or user.pk in (row.event.created_by_id, row.assigned_collector_id))

def contribution_audits(user):
    return AuditEvent.objects.filter(actor=user, action__in=[
        'event_updated', 'event_submit', 'event_ticket_tiers_updated', 'event_attachments_updated',
    ])


def is_contributor(user, row, *, historical=None):
    # Conservative series-wide exclusion: shared metadata and repeated content may
    # have been supplied by editors of any sibling. Historical submissions count.
    if user.pk in (row.event.created_by_id, row.submitted_by_id, row.assigned_collector_id):
        return True
    if historical is not None:
        return historical
    return contribution_audits(user).filter(target_id__in=Occurrence.objects.filter(event_id=row.event_id).values('pk')).exists()

def can_review(user, row, *, historical=None):
    return (user.has_perm('events.review_occurrence') and not is_contributor(user, row, historical=historical)
            and row.assigned_reviewer_id in (None, user.pk))

def validate_attachments(row, poster_id, *, ids=None):
    if ids is None:
        ids = list(row.attachments.values_list('asset_id', flat=True))
    if poster_id in ids:
        raise serializers.ValidationError({'poster_id':'The main poster cannot also be an additional image.'})
    if len(list(MediaAsset.objects.select_for_update().filter(pk__in=ids, is_active=True, kind__in=['poster','photo']).values_list('pk', flat=True))) != len(ids):
        raise serializers.ValidationError({'attachments':'Additional images must be active event posters or photos.'})

def output(row, user, *, price=None, shared=None, historical=None, labels=None):
    event = row.event
    if price is None:
        price = row.prices.get(tier='General')
    if shared is None:
        shared = event.occurrences.count() > 1
    if labels is None:
        labels = {
            'category_name': event.category.label if event.category else '',
            'promoter_name': event.promoter.name if event.promoter else '',
            'venue_name': row.venue.name if row.venue else '',
            'area_name': row.venue.area.name if row.venue else '',
            'poster_name': row.poster.name if row.poster else '',
        }
    return {'id':str(row.pk),'event_id':str(event.pk),'title':event.title,'category_id':event.category_id,
            'promoter_id':event.promoter_id,'description':event.description,
            'venue_id':row.venue_id,'poster_id':row.poster_id, **labels,
            'editorial_date':row.editorial_date,'starts_at':row.starts_at.astimezone(KAMPALA).isoformat() if row.starts_at else None,'ends_at':row.ends_at.astimezone(KAMPALA).isoformat() if row.ends_at else None,
            'source':row.source,'notes':row.notes,'price_type':price.kind,'amount_ugx':price.amount_ugx,'price_note':price.note,'ticket_url':price.ticket_url,
            'can_repeat':user.pk == event.created_by_id and user.has_perm('events.add_occurrence') and can_edit(user,row),
            'shared_event':shared, 'status':row.status,'is_cancelled':row.is_cancelled,'version':row.version,'can_edit':can_edit(user,row),
            'can_review':can_review(user,row,historical=historical), 'created_at':row.created_at,'updated_at':row.updated_at}

PAGE_LABELS = {
    'category_name': F('event__category__label'),
    'promoter_name': F('event__promoter__name'),
    'venue_name': F('venue__name'),
    'area_name': F('venue__area__name'),
    'poster_name': F('poster__name'),
}


def page_price(row):
    if row.general_kind is None:
        raise Price.DoesNotExist('Occurrence has no General price')
    return SimpleNamespace(kind=row.general_kind, amount_ugx=row.general_amount,
                           note=row.general_note, ticket_url=row.general_url)


PAGE_EVENT_FIELDS = ('title', 'description', 'created_by_id', 'category_id', 'promoter_id')


def page_occurrence(values):
    """Adapt the page projection for the shared detail and permission functions."""
    event = SimpleNamespace(pk=values['event_id'], **{
        field: values.pop('event__' + field) for field in PAGE_EVENT_FIELDS
    })
    return SimpleNamespace(event=event, **values)


def page_output(rows, user):
    """Batch only the selected page; preserve series-wide contribution checks.

    Scope is applied before this function. Sibling lookup intentionally includes
    siblings outside the visible scope, just like the single-record policy.
    The write path never uses these read-only snapshots.
    """
    if not rows:
        return []
    rows = [page_occurrence(values) for values in rows]
    event_ids = {row.event_id for row in rows}
    # Count siblings and check historical participation in one round trip.
    # Keep the audit predicate inside the aggregate so it never filters the
    # sibling count or multiplies occurrences with several audit entries.
    series = Occurrence.objects.filter(event_id__in=event_ids).order_by().values('event_id')
    aggregates = {'n': Count('pk')}
    # Only global permission flags are shared within this response. Keep
    # ownership, assignment and contribution decisions specific to each row.
    reader = SimpleNamespace(pk=user.pk, has_perm=cache(user.has_perm))
    # History can only disqualify a reviewer. If even one row could pass
    # without it, check every sibling in the series as usual.
    if any(can_review(reader, row, historical=False) for row in rows):
        audits = contribution_audits(user).values('target_id')
        aggregates['contributions'] = Count('pk', filter=Q(pk__in=audits))
    counts = {}
    contributed = set()
    for group in series.annotate(**aggregates):
        counts[group['event_id']] = group['n']
        if group.get('contributions'):
            contributed.add(group['event_id'])
    return [output(row, reader, price=page_price(row), shared=counts[row.event_id] > 1,
                   historical=row.event_id in contributed,
                   labels={key: getattr(row, key) or '' for key in PAGE_LABELS}) for row in rows]


def validate_refs(values):
    refs = {}
    for field, model in REFERENCES.items():
        pk = values.get(field)
        if pk is None:
            continue
        records = model.objects.select_for_update(of=('self',))
        if model is Venue:
            records = records.select_related('area__city__country')
        elif model is MediaAsset:
            records = records.defer('content')
        ref = records.filter(pk=pk, is_active=True).first()
        if ref is None:
            raise serializers.ValidationError({field:'Select an active record.'})
        if field == 'venue_id' and not (ref.area.is_active and ref.area.city.is_active and ref.area.city.country.is_active):
            raise serializers.ValidationError({field:'Venue location must be active.'})
        if field == 'poster_id' and ref.kind != 'poster':
            raise serializers.ValidationError({field:'Select an event poster.'})
        refs[field] = ref
    return refs


def validate_values(values, *, exclude=None, complete=False):
    refs = validate_refs(values)
    start,end,day = (values.get(k) for k in ('starts_at','ends_at','editorial_date'))
    if end and (not start or end <= start):
        raise serializers.ValidationError({'ends_at':'End must be after the actual start, including date.'})
    if start and day:
        local = start.astimezone(KAMPALA)
        allowed = {local.date()}
        if local.time() < time(6):
            allowed.add(local.date()-timedelta(days=1))
        if day not in allowed:
            raise serializers.ValidationError({'editorial_date':'Use actual date or previous night for starts before 06:00 Kampala time.'})
    kind,amount = values.get('price_type','UNKNOWN'),values.get('amount_ugx')
    if not ((kind=='FREE' and amount==0) or (kind=='PAID' and amount is not None and amount>0) or (kind in ('UNKNOWN','CONDITIONAL_FREE') and amount is None)):
        raise serializers.ValidationError({'amount_ugx':'Free requires 0; paid requires a positive amount; unknown/conditional requires blank amount.'})
    if complete:
        missing = [k for k in ('title','category_id','venue_id','editorial_date','starts_at','source') if not values.get(k)]
        if kind=='CONDITIONAL_FREE' and not values.get('price_note'):
            missing.append('price_note')
        if missing:
            raise serializers.ValidationError({k:'Required for submission or review.' for k in missing})
    if start and values.get('venue_id') and values.get('title'):
        same = Occurrence.objects.filter(event__title__iexact=values['title'],venue_id=values['venue_id'],starts_at=start)
        if exclude:
            same = same.exclude(pk=exclude)
        if same.exists():
            raise serializers.ValidationError({'title':'Possible duplicate: same title, venue and actual start. Review the existing record.'})
    return refs


def current(row, *, price=None):
    if price is None:
        price = row.prices.get(tier='General')
    return {**{k:getattr(row.event,k) for k in EVENT_FIELDS}, **{k:getattr(row,k) for k in OCC_FIELDS}, **{k:getattr(price,v) for k,v in PRICE_FIELDS.items()}}

def locked(user, pk, *, action=None):
    # Lock only the occurrence first; joined nullable references cannot be FOR UPDATE locked.
    permitted = scope(user).filter(pk=pk).values('pk')
    rows = Occurrence.objects.filter(pk__in=permitted)
    if action is not None:
        # The directory lock fences series edits. Actions never change event
        # membership. Include hidden siblings just as detail output does.
        siblings = Occurrence.objects.filter(event_id=OuterRef('event_id')).exclude(pk=OuterRef('pk'))
        rows = rows.select_related('event').annotate(has_sibling=Exists(siblings))
        if action in ('submit', 'verify'):
            # Attachment writers also take the directory lock. Read only IDs
            # here and still lock and validate the assets after authorization.
            attachments = EventAttachment.objects.filter(occurrence_id=OuterRef('pk')).order_by()
            rows = rows.annotate(action_asset_ids=ArraySubquery(attachments.values('asset_id')))
        else:
            # The directory lock fences catalog edits. Read only display labels
            # for transitions that do not require locked reference validation.
            rows = rows.annotate(**PAGE_LABELS)
        return get_object_or_404(rows.select_for_update(of=('self',)), pk=pk)
    return get_object_or_404(rows.select_for_update(), pk=pk)

def stale(row, expected):
    return row.version != expected

def conflict():
    return Response({'code':'stale_version','message':'Refresh the event before editing.'},status=409)

SEARCH_CANDIDATE_LIMIT = 256


def filter_search(qs, term):
    """Keep selective searches indexable without truncating broad matches."""
    matching_events = Event.objects.filter(title__icontains=term).order_by().values_list('pk', flat=True)
    matching_venues = Venue.objects.filter(name__icontains=term).order_by().values_list('pk', flat=True)
    event_ids = list(matching_events[:SEARCH_CANDIDATE_LIMIT + 1])
    venue_ids = list(matching_venues[:SEARCH_CANDIDATE_LIMIT + 1])
    if len(event_ids) > SEARCH_CANDIDATE_LIMIT or len(venue_ids) > SEARCH_CANDIDATE_LIMIT:
        # Broad terms retain the exact, unbounded membership predicates.
        return qs.filter(Q(event_id__in=matching_events) | Q(venue_id__in=matching_venues))
    # The candidate lists are request-local and bounded. FK predicates let
    # PostgreSQL use the existing occurrence indexes for count and page queries.
    # Recheck current text to exclude candidates renamed after discovery.
    return qs.filter(Q(event_id__in=event_ids) | Q(venue_id__in=venue_ids)).filter(
        Q(event__title__icontains=term) | Q(venue__name__icontains=term))


class EventPagePaginator(Paginator):
    def page(self, number):
        # Count the scoped queryset before label joins. Django returns a lazy
        # slice, so the projection still runs in the page's single SQL query.
        page = super().page(number)
        page.object_list = page.object_list.select_related(None).defer(None).values(
            'pk', 'event_id', *('event__' + field for field in PAGE_EVENT_FIELDS),
            'venue_id', 'poster_id',
            'editorial_date', 'starts_at', 'ends_at', 'source', 'notes',
            'assigned_collector_id', 'assigned_reviewer_id', 'submitted_by_id',
            'status', 'is_cancelled', 'version', 'created_at', 'updated_at',
        ).annotate(
            # Unique (occurrence, tier) keeps the page one row per occurrence.
            # Filter in the join so extra tiers cannot displace page entries.
            general_price=FilteredRelation('prices', condition=Q(prices__tier='General')),
        ).annotate(
            **PAGE_LABELS, general_kind=F('general_price__kind'),
            general_amount=F('general_price__amount_ugx'), general_note=F('general_price__note'),
            general_url=F('general_price__ticket_url'),
        )
        return page


class EventPagination(PageNumberPagination):
    django_paginator_class = EventPagePaginator


class Events(generics.GenericAPIView):
    pagination_class = EventPagination
    permission_classes = [EventAccess]
    def get(self, request):
        qs = scope(request.user)
        status = request.query_params.get('status','all')
        if status not in ['all',*[s for s,_ in STATES]]:
            raise serializers.ValidationError({'status':'Invalid status.'})
        if status != 'all':
            qs = qs.filter(status=status)
        term = request.query_params.get('search','').strip()[:200]
        if term:
            qs = filter_search(qs, term)
        dates = {key: serializers.DateField().run_validation(request.query_params[key])
                 for key in ('from', 'to') if key in request.query_params}
        # Equality lets PostgreSQL use the day index in pagination order.
        if len(dates) == 2 and dates['from'] == dates['to']:
            qs = qs.filter(editorial_date=dates['from'])
        else:
            if 'from' in dates:
                qs = qs.filter(editorial_date__gte=dates['from'])
            if 'to' in dates:
                qs = qs.filter(editorial_date__lte=dates['to'])
        for key, lookup in [('category','event__category_id'),('venue','venue_id'),('area','venue__area_id'),('promoter','event__promoter_id'),('event','event_id')]:
            if key in request.query_params:
                qs=qs.filter(**{lookup:serializers.UUIDField().run_validation(request.query_params[key])})
        if 'assigned' in request.query_params:
            assignment = request.query_params['assigned']
            if assignment == 'collection': qs = qs.filter(assigned_collector=request.user)
            elif assignment == 'review': qs = qs.filter(assigned_reviewer=request.user)
            elif assignment == 'unassigned_review': qs = qs.filter(assigned_reviewer__isnull=True)
            else: raise serializers.ValidationError({'assigned':'Invalid assignment filter.'})
        if 'cancelled' in request.query_params:
            value=request.query_params['cancelled']
            if value not in ('true','false'):
                raise serializers.ValidationError({'cancelled':'Use true or false.'})
            qs=qs.filter(is_cancelled=value=='true')
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(page_output(page, request.user))

    @transaction.atomic
    def post(self, request):
        if not request.user.has_perm('events.add_occurrence'):
            return Response({'code':'forbidden'},status=403)
        data=CreateInput(data=request.data); data.is_valid(raise_exception=True)
        values=dict(data.validated_data)
        directory_lock()
        refs = validate_values(values)

        def creation_fields(fields):
            # Give Django the locked objects so output can use their relation caches.
            return {key.removesuffix('_id') if key in refs else key: refs.get(key, values[key])
                    for key in fields if key in values}

        event = Event.objects.create(created_by=request.user, **creation_fields(EVENT_FIELDS))
        row = Occurrence.objects.create(event=event, **creation_fields(OCC_FIELDS))
        price = Price.objects.create(occurrence=row, **{v: values[k] for k, v in PRICE_FIELDS.items() if k in values})
        audit(request.user,'event_created',row.pk,event_id=str(event.pk),version=row.version)
        # This transaction created the event and its only occurrence together.
        return Response(output(row, request.user, price=price, shared=False), status=201)

class EventDetail(APIView):
    permission_classes=[EventAccess]
    def get(self,request,pk):
        row=get_object_or_404(scope(request.user),pk=pk)
        return Response(output(row,request.user))
    @transaction.atomic
    def patch(self,request,pk):
        data=EditInput(data=request.data);data.is_valid(raise_exception=True)
        values=dict(data.validated_data); expected=values.pop('expected_version')
        directory_lock(); row=locked(request.user,pk)
        if not can_edit(request.user,row):
            return Response({'code':'forbidden'},status=403)
        if stale(row,expected):return conflict()
        if row.status not in ('DRAFT','RETURNED') or row.is_cancelled:
            return Response({'code':'state_conflict','message':'Only active drafts or returned events can be edited. Reopen first.'},status=409)
        merged={**current(row),**values}; validate_values(merged,exclude=row.pk)
        if merged.get("poster_id") in row.attachments.values_list("asset_id", flat=True):
            raise serializers.ValidationError({"poster_id":"The main poster cannot also be an additional image."})
        if row.event.occurrences.count()!=1 and any(k in values and values[k] != getattr(row.event,k) for k in EVENT_FIELDS):
            raise serializers.ValidationError({'event':'Shared event metadata requires a separate workflow.'})
        event=row.event; price=row.prices.get(tier='General')
        for key,value in values.items():
            if key in EVENT_FIELDS:setattr(event,key,value)
            elif key in OCC_FIELDS:setattr(row,key,value)
            else:setattr(price,PRICE_FIELDS[key],value)
        event.save();price.save();row.version+=1
        # A returned event may be incomplete while edited; it becomes a draft.
        row.status='DRAFT';row.save()
        audit(request.user,'event_updated',row.pk,fields=sorted(values),version=row.version)
        return Response(output(row,request.user))

class EventAction(APIView):
    permission_classes=[EventAccess]
    @transaction.atomic
    def post(self,request,pk):
        data=ActionInput(data=request.data);data.is_valid(raise_exception=True);v=data.validated_data
        directory_lock(); row=locked(request.user,pk,action=v['action'])
        action=v['action']; reason=v.get('reason',''); method=v.get('method',''); evidence=v.get('evidence','')
        reviewer=request.user.has_perm('events.review_occurrence')
        manage=request.user.has_perm('events.manage_all_occurrences')
        historical = None
        if action=='submit':allowed=can_edit(request.user,row)
        elif action=='reopen':allowed=manage
        elif action in ('cancel','restore'):allowed=reviewer
        else:
            # Only reuse within this locked review transition. Its audit entry
            # is not a contribution. Submission must read its own new history.
            if reviewer:
                historical = is_contributor(request.user, row)
            allowed = can_review(request.user, row, historical=historical)
        if not allowed:return Response({'code':'forbidden','message':'This action is not permitted. Self-review is not allowed.'},status=403)
        if stale(row,v['expected_version']):return conflict()
        transitions={'submit':(('DRAFT','RETURNED'),'SUBMITTED'),'review':(('SUBMITTED',),'UNDER_REVIEW'),'verify':(('UNDER_REVIEW',),'VERIFIED'),'return':(('SUBMITTED','UNDER_REVIEW'),'RETURNED'),'reject':(('UNDER_REVIEW',),'REJECTED'),'reopen':(('VERIFIED','REJECTED','SUBMITTED','UNDER_REVIEW'),'DRAFT')}
        if action!='submit' and not reason:
            raise serializers.ValidationError({'reason':'Record a reason for this action.'})
        if action=='verify' and (not method or not evidence):
            raise serializers.ValidationError({'evidence':'Verification requires a method and evidence.'})
        price = None
        refs = None
        if action in ('cancel','restore'):
            if row.is_cancelled != (action=='restore'):
                return Response({'code':'state_conflict','message':'Cancellation state already set.'},status=409)
            row.is_cancelled=action=='cancel'
            if action=='restore':row.status='DRAFT'
        else:
            allowed_states,new=transitions[action]
            if row.is_cancelled or row.status not in allowed_states:
                return Response({'code':'state_conflict','message':'Action not allowed in the current state.'},status=409)
            if action in ('submit','verify'):
                price = row.prices.get(tier='General')
                refs = validate_values(current(row, price=price), exclude=row.pk, complete=True)
                validate_attachments(row, row.poster_id, ids=row.action_asset_ids)
            if action=='submit':row.submitted_by=request.user
            row.status=new
        row.version+=1;row.save()
        Verification.objects.create(occurrence=row,actor=request.user,action=action,reason=reason,method=method,evidence=evidence,version=row.version)
        audit(request.user,'event_'+action,row.pk,version=row.version,status=row.status,is_cancelled=row.is_cancelled)
        if refs is not None:
            # Submission and verification only change workflow state. Populate
            # response relations from this transaction's validated rows after
            # saving, without rereading catalog records or poster bytes.
            row.event.category = refs['category_id']
            row.event.promoter = refs.get('promoter_id')
            row.venue = refs['venue_id']
            row.poster = refs.get('poster_id')
        labels = None if refs is not None else {key: getattr(row, key) or '' for key in PAGE_LABELS}
        return Response(output(row, request.user, price=price, shared=row.has_sibling,
                               historical=historical, labels=labels))

class EventHistory(generics.GenericAPIView):
    permission_classes=[EventAccess]
    def get(self,request,pk):
        row=get_object_or_404(scope(request.user),pk=pk)
        page=self.paginate_queryset(row.decisions.all())
        return self.get_paginated_response([{'id':x.pk,'actor_id':x.actor_id,'action':x.action,'reason':x.reason,'method':x.method,'evidence':x.evidence,'version':x.version,'created_at':x.created_at} for x in page])
