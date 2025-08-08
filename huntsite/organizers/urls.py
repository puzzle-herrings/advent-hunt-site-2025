from django.urls import path

import huntsite.organizers.views as views

urlpatterns = [
    path("dashboard/", views.organizer_dashboard_view, name="organizer_dashboard"),
]
