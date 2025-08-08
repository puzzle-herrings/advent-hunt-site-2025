from django.urls import path

import huntsite.teams.views as views

teams_urlpatterns = [
    path("teams/", views.team_list, name="team_list"),
    path("teams/<int:pk>/", views.team_detail, name="team_detail"),
]

secret_urlpatterns = [
    path("secret/", views.secret_leaderboard, name="secret_leaderboard"),
]
