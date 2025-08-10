from django.urls import path

import huntsite.content.views as views

urlpatterns = [
    path("", views.home_page, name="home"),
    path("about/", views.about_page, name="about"),
    path("attributions/", views.attributions_page, name="attributions"),
    path("updates/", views.updates_page, name="updates"),
    path("wrapup/", views.wrapup_page, name="wrapup"),
]
