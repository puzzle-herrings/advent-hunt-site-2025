from django.urls import path

import huntsite.organizers.views as views

urlpatterns = [
    path("dashboard/", views.organizer_dashboard_view, name="organizer_dashboard"),
    path("solves/", views.OrganizerSolveListView.as_view(), name="organizer_solves"),
    path("guesses/", views.OrganizerGuessListView.as_view(), name="organizer_guesses"),
    path("side-quest-dashboard/", views.side_quest_dashboard_view, name="side_quest_dashboard"),
]
