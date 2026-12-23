from django.urls import path

from . import views

urlpatterns = [
    path("chats/", views.chat_list, name="chats"),
    path("chats/<int:pk>/", views.chat_detail, name="chat_detail"),
    path("chats/<int:pk>/neu/", views.chat_new_messages, name="chat_new_messages"),
    path("nutzer/<str:username>/schreiben/", views.chat_direct, name="chat_direct"),
    path("gruppen/", views.group_list, name="groups"),
    path("gruppen/neu/", views.group_create, name="group_create"),
    path("gruppen/<int:pk>/", views.group_detail, name="group_detail"),
    path("gruppen/<int:pk>/bearbeiten/", views.group_edit, name="group_edit"),
    path("gruppen/<int:pk>/loeschen/", views.group_delete, name="group_delete"),
    path("gruppen/<int:pk>/beitreten/", views.group_join, name="group_join"),
    path("gruppen/<int:pk>/verlassen/", views.group_leave, name="group_leave"),
    path("gruppen/<int:pk>/hinzufuegen/", views.group_add, name="group_add"),
    path("gruppen/<int:pk>/entfernen/", views.group_remove, name="group_remove"),
]
