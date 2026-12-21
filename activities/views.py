from django.shortcuts import render
from django.utils import timezone

from .models import Activity


def home(request):
    activities = Activity.objects.filter(start__gte=timezone.now()).select_related(
        "sport", "location", "organizer"
    )
    return render(request, "activities/home.html", {"activities": activities})
