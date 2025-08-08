from django.urls import include, path

import huntsite.users.views as views

urlpatterns = [
    path("accounts/", views.account_manage, name="account_manage"),
    path("accounts/username/", views.account_username_update, name="account_username"),
    path("accounts/", include("allauth.urls")),
]
