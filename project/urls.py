"""
URL configuration for project project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path, re_path

from huntsite.sitemaps import StaticViewSitemap
import huntsite.views as views

sitemaps = {
    "static": StaticViewSitemap,
}

urlpatterns = (
    [
        path("", views.home_page, name="home"),
        path("", include("huntsite.content.urls")),
        path("", include("huntsite.teams.urls")),
        path("puzzles/", include("huntsite.puzzles.urls")),
        path("testing/", include("huntsite.tester_utils.urls")),
        path("health/", views.health, name="health"),
        path("500/", views.server_error, name="server_error"),
        (
            path("robots.txt", views.robots_disallow_all, name="robots_disallow_all")
            if settings.ROBOTS_DISALLOW_ALL
            else re_path(r"^robots\\.txt", include("robots.urls"))
        ),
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
