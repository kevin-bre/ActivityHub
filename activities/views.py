from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import ActivityFilterForm, ActivityForm
from .models import Activity


def home(request):
    upcoming = Activity.objects.filter(
        start__gte=timezone.now(), cancelled=False
    ).select_related("sport", "location").prefetch_related("participants")
    suggestions = {activity.sport.name for activity in upcoming}
    suggestions |= {activity.location.name for activity in upcoming}

    activities = upcoming
    filter_form = ActivityFilterForm(request.GET)
    filter_form.is_valid()
    sport = filter_form.cleaned_data.get("sport")
    words = filter_form.cleaned_data.get("q", "").split()
    if sport:
        activities = activities.filter(sport=sport)
    for word in words:
        activities = activities.filter(
            Q(sport__name__icontains=word)
            | Q(location__name__icontains=word)
            | Q(location__address__icontains=word)
            | Q(description__icontains=word)
        )
    context = {
        "activities": activities,
        "filter_form": filter_form,
        "suggestions": sorted(suggestions),
        "is_filtered": bool(sport or words),
    }
    return render(request, "activities/home.html", context)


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
    if not activity.is_open:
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


@login_required
@require_POST
def activity_join(request, pk):
    # Check and join in one transaction, so two people cannot take the last place
    with transaction.atomic():
        activity = get_object_or_404(Activity, pk=pk)
        if activity.is_open and activity.free_places:
            activity.participants.add(request.user)
    return redirect("activity_detail", pk=pk)


@login_required
@require_POST
def activity_leave(request, pk):
    activity = get_object_or_404(Activity, pk=pk)
    if activity.is_open and activity.organizer != request.user:
        activity.participants.remove(request.user)
    return redirect("activity_detail", pk=pk)
