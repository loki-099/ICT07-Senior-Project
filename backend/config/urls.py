from django.contrib import admin
from django.urls import include, path

from app.accounts import views as account_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("app.accounts.urls")),
    path("", account_views.home, name="home"),
    path("", include("app.tracking.urls")),
    path("", include("app.reports.urls")),
]
