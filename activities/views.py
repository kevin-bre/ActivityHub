from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from .forms import SportFilterForm
from .models import Activity


def home(request):
    activities = Activity.objects.filter(start__gte=timezone.now()).select_related(
        "sport", "location", "organizer"
    )
    filter_form = SportFilterForm(request.GET)
    if filter_form.is_valid() and filter_form.cleaned_data["sport"]:
        activities = activities.filter(sport=filter_form.cleaned_data["sport"])
    return render(
        request, "activities/home.html", {"activities": activities, "filter_form": filter_form}
    )


def activity_detail(request, pk):
    activity = get_object_or_404(Activity, pk=pk)
    return render(request, "activities/activity_detail.html", {"activity": activity})
