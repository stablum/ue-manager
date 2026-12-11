from django.urls import path

from . import team, views

urlpatterns = [
    path("", views.home, name="home"),
    path("join/", team.join_team, name="join-team"),
    path("team/invites/", team.team_invites, name="team-invites"),
    path("team/invites/<int:pk>/revoke/", team.revoke_invite, name="team-invite-revoke"),
    path("activity/", team.activity_feed, name="activity"),
    path("editions/new/", views.edit_edition, name="edition-new"),
    path("editions/<int:number>/", views.overview, name="overview"),
    path("editions/<int:number>/edit/", views.edit_edition, name="edition-edit"),
    path("editions/<int:number>/checklist/", views.checklist, name="checklist"),
    path("editions/<int:number>/checklist/<int:pk>/skip/", views.skip_checklist_item, name="checklist-skip"),
    path("editions/<int:number>/checklist/<int:pk>/restore/", views.restore_checklist_item, name="checklist-restore"),
    path("editions/<int:number>/channels/", views.channels, name="channels"),
    path("editions/<int:number>/publications/", views.publications, name="publications"),
    path("editions/<int:number>/publications/new/", views.edit_publication, name="publication-new"),
    path("editions/<int:number>/publications/<int:pk>/", views.edit_publication, name="publication-edit"),
    path("editions/<int:number>/lineup/", views.roster, name="roster"),
    path("editions/<int:number>/lineup/new/", views.edit_engagement, name="engagement-new"),
    path("editions/<int:number>/lineup/<int:pk>/", views.edit_engagement, name="engagement-edit"),
    path("editions/<int:number>/lineup/requirements/<slug:slug>/", views.edit_requirement, name="requirement-edit"),
    path("editions/<int:number>/posters/", views.posters, name="posters"),
    path("editions/<int:number>/activity/", team.activity_feed, name="edition-activity"),
    path("editions/<int:number>/posters/new/", views.edit_location, name="poster-new"),
    path("editions/<int:number>/posters/<int:pk>/", views.poster_detail, name="poster-detail"),
    path("editions/<int:number>/posters/<int:pk>/edit/", views.edit_location, name="poster-edit"),
    path("editions/<int:number>/posters/<int:pk>/visit/", views.log_visit, name="poster-visit"),
    path("editions/<int:number>/posters/<int:pk>/permission/", views.log_permission, name="poster-permission"),
]
