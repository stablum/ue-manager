from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import include, path
from campaigns import views

urlpatterns = [
    path("setup/", views.setup_owner, name="setup-owner"),
    path("login/", auth.LoginView.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("admin/", admin.site.urls),
    path("", include("campaigns.urls")),
]
