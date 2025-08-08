from django.urls import include, path

import huntsite.users.views as views

urlpatterns = [
    path("", views.account_manage, name="account_manage"),
    path("username/", views.account_username_update, name="account_username"),
    path("", include("allauth.urls")),
]
