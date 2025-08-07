from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path, re_path

from huntsite.core.sitemaps import StaticViewSitemap
import huntsite.core.views as views

sitemaps = {
    "static": StaticViewSitemap,
}


def robots_urlpattern():
    if settings.ROBOTS_DISALLOW_ALL:
        return path("robots.txt", views.robots_disallow_all, name="robots_disallow_all")
    else:
        return re_path(r"^robots\.txt$", include("robots.urls"))


urlpatterns = (
    [
        path("", views.home_page, name="home"),
        path("", include("huntsite.content.urls")),
        path("", include("huntsite.teams.urls")),
        path("", include("huntsite.users.urls")),
        path("puzzles/", include("huntsite.puzzles.urls")),
        path("testing/", include("huntsite.testsolving.urls")),
        path("health/", views.health, name="health"),
        path("500/", views.server_error, name="server_error"),
        robots_urlpattern(),
        path(
            "sitemap.xml",
            sitemap,
            {"sitemaps": sitemaps},
            name="django.contrib.sitemaps.views.sitemap",
        ),
        path("trigger-server-error/", views.trigger_server_error, name="trigger_server_error"),
        path("admin/", admin.site.urls),
        path("__debug__/", include("debug_toolbar.urls")),
    ]
    + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
)
