from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("registrieren/", views.register, name="register"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="accounts/login.html", redirect_authenticated_user=True
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("profil/", views.profile, name="profile"),
    path("profil/einstellungen/", views.settings, name="settings"),
    path("profil/passwort/", views.PasswordChange.as_view(), name="password_change"),
    path("nutzer/<str:username>/", views.user_page, name="user_page"),
    path("nutzer/<str:username>/anfragen/", views.friend_request, name="friend_request"),
    path("nutzer/<str:username>/annehmen/", views.friend_accept, name="friend_accept"),
    path("nutzer/<str:username>/entfernen/", views.friend_remove, name="friend_remove"),
    path("freunde/", views.friends, name="friends"),
    path("mitteilungen/", views.notifications, name="notifications"),
]
