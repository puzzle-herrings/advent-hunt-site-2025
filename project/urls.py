from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from huntsite.puzzles.urls import (
    notifications_urlpatterns,
    puzzles_urlpatterns,
    unlock_urlpatterns,
)
from huntsite.teams.urls import (
    clientside_controls_urlpatterns,
    secret_urlpatterns,
    teams_urlpatterns,
)

urlpatterns = (
    [
        path("", include("huntsite.content.urls")),
        path("teams/", include(teams_urlpatterns)),
        path("secret/", include(secret_urlpatterns)),
        path("controls/", include(clientside_controls_urlpatterns)),
        path("organizers/", include("huntsite.organizers.urls")),
        path("accounts/", include("huntsite.users.urls")),
        path("puzzles/", include(puzzles_urlpatterns)),
        path("notifications/", include(notifications_urlpatterns)),
        path("testing/", include(unlock_urlpatterns)),
        path("", include("huntsite.core.urls")),
        path("admin/", admin.site.urls),
    ]
    + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
)

if settings.DEBUG_TOOLBAR_ENABLED:
    urlpatterns = [path("__debug__/", include("debug_toolbar.urls"))] + urlpatterns
