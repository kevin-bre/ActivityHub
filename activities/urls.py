from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("aktivitaeten/<int:pk>/", views.activity_detail, name="activity_detail"),
]
