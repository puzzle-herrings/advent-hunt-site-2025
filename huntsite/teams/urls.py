from django.urls import path

import huntsite.teams.views as views

teams_urlpatterns = [
    path("", views.team_list, name="team_list"),
    path("<int:pk>/", views.team_detail, name="team_detail"),
]

secret_urlpatterns = [
    path("", views.secret_content, name="secret_content"),
]

clientside_controls_urlpatterns = [
    path("", views.clientside_controls, name="clientside_controls"),
]
