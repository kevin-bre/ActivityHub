from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import ActivityForm, SportFilterForm
from .models import Activity


def home(request):
    activities = Activity.objects.filter(
        start__gte=timezone.now(), cancelled=False
    ).select_related("sport", "location")
    filter_form = SportFilterForm(request.GET)
    if filter_form.is_valid() and filter_form.cleaned_data["sport"]:
        activities = activities.filter(sport=filter_form.cleaned_data["sport"])
    return render(
        request, "activities/home.html", {"activities": activities, "filter_form": filter_form}
    )


def activity_detail(request, pk):
    activity = get_object_or_404(Activity, pk=pk)
    return render(request, "activities/activity_detail.html", {"activity": activity})


@login_required
def activity_create(request):
    form = ActivityForm(request.POST or None)
    if form.is_valid():
        form.instance.organizer = request.user
        return redirect("activity_detail", pk=form.save().pk)
    return render(
        request, "activities/activity_form.html", {"form": form, "title": "Aktivität anlegen"}
    )


def get_own_editable_activity(request, pk):
    activity = get_object_or_404(Activity, pk=pk, organizer=request.user)
    if not activity.is_editable:
        raise Http404
    return activity


@login_required
def activity_edit(request, pk):
    activity = get_own_editable_activity(request, pk)
    form = ActivityForm(request.POST or None, instance=activity)
    if form.is_valid():
        form.save()
        return redirect("activity_detail", pk=pk)
    return render(
        request, "activities/activity_form.html", {"form": form, "title": "Aktivität bearbeiten"}
    )


@login_required
def activity_cancel(request, pk):
    activity = get_own_editable_activity(request, pk)
    if request.method == "POST":
        activity.cancelled = True
        activity.save()
        return redirect("activity_detail", pk=pk)
    return render(request, "activities/activity_cancel.html", {"activity": activity})
