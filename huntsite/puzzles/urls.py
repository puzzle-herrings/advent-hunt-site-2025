from django.urls import path

import huntsite.puzzles.views as views

puzzles_urlpatterns = [
    path("", views.puzzle_list, name="puzzle_list"),
    path("<str:slug>/", views.puzzle_detail, name="puzzle_detail"),
    path("<str:slug>/solution/", views.puzzle_solution, name="puzzle_solution"),
    path(
        "<str:slug>/past-guesses/",
        views.puzzle_past_guesses_partial,
        name="puzzle_past_guesses_partial",
    ),
]

unlock_urlpatterns = [
    path("unlock/supermeta/", views.supermeta_toggle_unlock, name="supermeta_toggle_unlock"),
    path("unlock/secret-meta/", views.secret_meta_toggle_unlock, name="secret_meta_toggle_unlock"),
    path(
        "unlock/discovered-secrets/",
        views.discovered_secrets_toggle_status,
        name="discovered_secrets_toggle_status",
    ),
    path(
        "unlock/secret-meta-solved/",
        views.secret_meta_toggle_solved,
        name="secret_meta_toggle_solved",
    ),
]

notifications_urlpatterns = [
    path(
        "supermeta-unlocked/",
        views.notification_supermeta_unlocked,
        name="notification_supermeta_unlocked",
    ),
    path(
        "secret-meta-unlocked/",
        views.notification_secret_meta_unlocked,
        name="notification_secret_meta_unlocked",
    ),
]
