from django.conf import settings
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
        return re_path(r"^robots\.txt", include("robots.urls"))


urlpatterns = [
    path("favicon.ico", views.favicon_redirect, name="favicon_redirect"),
    path("health/", views.health, name="health"),
    path("500/", views.server_error, name="server_error"),
    path("500/trigger/", views.trigger_server_error, name="server_error_trigger"),
    path("500/log/", views.trigger_logger_error, name="logger_error_trigger"),
    path(
        "sitemap.xml",
        sitemap,
        {"sitemaps": sitemaps},
        name="django.contrib.sitemaps.views.sitemap",
    ),
    robots_urlpattern(),
    path("time_travel/set/", views.time_travel_set, name="time_travel_set"),
    path("time_travel/reset/", views.time_travel_reset, name="time_travel_reset"),
    path("post-hunt-survey/", views.post_hunt_survey_redirect, name="post_hunt_survey_redirect"),
    path(
        "bravo-nominations-redirect/",
        views.bravo_nominations_redirect,
        name="bravo_nominations_redirect",
    ),
]
