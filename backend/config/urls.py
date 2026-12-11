from django.urls import path
from accounts import security_views, views
from catalog import views as catalog_views

base = 'api/v1/admin/'
urlpatterns = [path('health/live/', views.live), path('health/ready/', views.ready), path(base + 'auth/session/', views.Session.as_view()), path(base + 'auth/login/', views.Login.as_view()), path(base + 'auth/logout/', views.Logout.as_view()), path(base + 'roles/', views.Roles.as_view()), path(base + 'users/', views.Users.as_view()), path(base + 'users/<uuid:pk>/', views.UserDetail.as_view()), path(base + 'users/<uuid:pk>/revoke/', views.Revoke.as_view()), path(base + 'audit/', views.Audit.as_view()), path(base + 'categories/', catalog_views.Categories.as_view()), path(base + 'categories/<uuid:pk>/', catalog_views.CategoryDetail.as_view())]

from catalog.directory import RESOURCES, DirectoryList, DirectoryDetail

urlpatterns += [
    path(base+'auth/challenge/', security_views.Challenge.as_view()),
    path(base+'auth/factor/', security_views.Factor.as_view()),
    path(base+'auth/step-up/', security_views.StepUp.as_view()),
    path(base+'auth/recovery/', security_views.RecoveryStart.as_view()),
    path(base+'auth/recovery-codes/', security_views.RecoveryCodes.as_view()),
    path(base+'auth/password/', security_views.Password.as_view()),
    path(base+'auth/notices/', security_views.Notices.as_view()),
    path(base+'security/recovery/', security_views.RecoveryReview.as_view()),
    path(base+'security/recovery/<uuid:pk>/', security_views.RecoveryApproval.as_view()),
    path(base+'users/<uuid:pk>/enrollment/', security_views.EnrollmentAuthorization.as_view()),
]

for resource in RESOURCES:
    urlpatterns += [path(base + resource + "/", DirectoryList.as_view(resource=resource)), path(base + resource + "/<uuid:pk>/", DirectoryDetail.as_view(resource=resource))]

from catalog.media import MediaList, MediaDetail, MediaContent
urlpatterns += [path(base+'media/', MediaList.as_view()), path(base+'media/<uuid:pk>/', MediaDetail.as_view()), path(base+'media/<uuid:pk>/content/', MediaContent.as_view())]

from events.api import Events, EventDetail, EventAction, EventHistory
urlpatterns += [path(base+'events/', Events.as_view()), path(base+'events/<uuid:pk>/', EventDetail.as_view()), path(base+'events/<uuid:pk>/actions/', EventAction.as_view()), path(base+'events/<uuid:pk>/history/', EventHistory.as_view())]

from events.advanced import RepeatOccurrences, TicketTiers, EventStatistics
urlpatterns += [path(base+'events/statistics/', EventStatistics.as_view()), path(base+'events/<uuid:pk>/repeat/', RepeatOccurrences.as_view()), path(base+'events/<uuid:pk>/ticket-tiers/', TicketTiers.as_view())]

from events.assignments import AssignmentChoices, Assignments, Attachments
urlpatterns += [path(base+'events/assignment-choices/', AssignmentChoices.as_view()), path(base+'events/<uuid:pk>/assignments/', Assignments.as_view()), path(base+'events/<uuid:pk>/attachments/', Attachments.as_view())]

from events.workbooks import WorkbookImport, WorkbookExport
urlpatterns += [path(base+'events/workbook/import/', WorkbookImport.as_view()), path(base+'events/workbook/export/', WorkbookExport.as_view())]

from editorial.workbooks import EditorialWorkbook
urlpatterns += [path(base+'issues/workbook/', EditorialWorkbook.as_view())]

from editorial.api import Issues, IssueDetail, Candidates, IssueRoster
urlpatterns += [path(base+'issues/', Issues.as_view()), path(base+'issues/<uuid:pk>/', IssueDetail.as_view()), path(base+'issues/<uuid:pk>/candidates/', Candidates.as_view()), path(base+'issues/<uuid:pk>/roster/', IssueRoster.as_view())]

from editorial.presentation import Cover, Grid
urlpatterns += [path(base+'issues/<uuid:pk>/cover/', Cover.as_view()), path(base+'issues/<uuid:pk>/grid/', Grid.as_view())]

from editorial.features import Feature, Teasers
urlpatterns += [path(base+'issues/<uuid:pk>/feature/', Feature.as_view()), path(base+'issues/<uuid:pk>/teasers/', Teasers.as_view())]

from editorial.readiness import IssueReview
urlpatterns += [path(base+'issues/<uuid:pk>/review/', IssueReview.as_view())]

from events.reports import OperationalReports, OperationalReportExport
urlpatterns += [path(base+'reports/', OperationalReports.as_view()), path(base+'reports/export/', OperationalReportExport.as_view())]

from editorial.bundle_api import MagazineCompilation
urlpatterns += [path(base+'issues/<uuid:pk>/compile/', MagazineCompilation.as_view())]

from editorial.render_api import CustodyDetail, CustodyList, CustodyUsage, RenderDownload, RenderJobs, RenderStatus
render_jobs = base + 'issues/<uuid:issue_id>/render-jobs/'
urlpatterns += [path(render_jobs, RenderJobs.as_view()),
                path(render_jobs+'<uuid:job_id>/', RenderStatus.as_view()),
                path(render_jobs+'<uuid:job_id>/artifacts/<str:name>/', RenderDownload.as_view()),
                path(render_jobs+'<uuid:job_id>/custody/', CustodyDetail.as_view()),
                path(base+'issues/<uuid:issue_id>/artifact-custody/', CustodyList.as_view()),
                path(base+'artifact-custody/usage/', CustodyUsage.as_view())]

from editorial.publication_api import (IssuePublications, PublicationDetail, PublicationHistory, PublicationIndex,
                                       PublicationReadiness, PublicationRecipients, PublicationRenders,
                                       ReceivedArtifact, ReceivedEditions)
editions = base + 'issues/<uuid:issue_id>/publications/'
edition = editions + '<uuid:version_id>/'
receipts = 'api/v1/magazine-receipts/'
urlpatterns += [path(base+'magazine-publications/', PublicationIndex.as_view()),
                path(editions, IssuePublications.as_view()), path(editions+'renders/', PublicationRenders.as_view()),
                path(edition, PublicationDetail.as_view()), path(edition+'readiness/', PublicationReadiness.as_view()),
                path(edition+'recipients/', PublicationRecipients.as_view()), path(edition+'distribution/', PublicationHistory.as_view()),
                path(receipts, ReceivedEditions.as_view()),
                path(receipts+'<uuid:grant_id>/artifacts/<str:name>/', ReceivedArtifact.as_view())]

from django.conf import settings
if settings.EVENT_PUBLICATION:
    from publishing.api import Events as PublicEventQueue, PreviewImage, Publication as PublicEventPublication
    urlpatterns += [
        path(base+'public-events/', PublicEventQueue.as_view()),
        path(base+'public-events/<uuid:pk>/', PublicEventPublication.as_view()),
        path(base+'public-events/<uuid:pk>/preview/<uuid:revision>/image/', PreviewImage.as_view()),
    ]

if settings.PUBLIC_MAGAZINE:
    from publishing.magazine_api import CoverPreview, MagazinePublication as OperationalMagazinePublication, MagazineQueue
    urlpatterns += [
        path(base+'public-magazine/', MagazineQueue.as_view()),
        path(base+'issues/<uuid:pk>/public-magazine/', OperationalMagazinePublication.as_view()),
        path(base+'issues/<uuid:pk>/public-magazine/<uuid:revision>/cover/', CoverPreview.as_view()),
        path(base+'issues/<uuid:pk>/public-magazine/<uuid:revision>/pdf/', CoverPreview.as_view(pdf=True)),
    ]

if settings.EVENT_PUBLICATION or settings.PUBLIC_MAGAZINE:
    from publishing.workspace_api import ProjectionStatus, PublicRevisionStatus, Workspace as PublicPublicationWorkspace

    urlpatterns += [
        path(base+'publication-workspace/', PublicPublicationWorkspace.as_view()),
        path(base+'publication-workspace/<str:stream>/projection/', ProjectionStatus.as_view()),
        path(base+'publication-workspace/<str:stream>/<uuid:source_id>/<uuid:revision_id>/public/',
             PublicRevisionStatus.as_view()),
    ]
