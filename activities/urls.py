from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("karte/", views.activity_map, name="map"),
    path("aktivitaeten/<int:pk>/", views.activity_detail, name="activity_detail"),
    path("aktivitaeten/neu/", views.activity_create, name="activity_create"),
    path("aktivitaeten/spontan/", views.activity_spontaneous, name="activity_spontaneous"),
    path("aktivitaeten/<int:pk>/bearbeiten/", views.activity_edit, name="activity_edit"),
    path("aktivitaeten/<int:pk>/absagen/", views.activity_cancel, name="activity_cancel"),
    path("aktivitaeten/<int:pk>/beenden/", views.activity_end, name="activity_end"),
    path("aktivitaeten/<int:pk>/beitreten/", views.activity_join, name="activity_join"),
    path("aktivitaeten/<int:pk>/verlassen/", views.activity_leave, name="activity_leave"),
    path("aktivitaeten/<int:pk>/einladen/", views.activity_invite, name="activity_invite"),
    path("aktivitaeten/<int:pk>/kommentieren/", views.comment_create, name="comment_create"),
    path("kommentare/<int:pk>/loeschen/", views.comment_delete, name="comment_delete"),
]
