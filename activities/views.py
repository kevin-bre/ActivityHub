from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Notification, friends_of

from .forms import ActivityFilterForm, ActivityForm, CommentForm, SpontaneousActivityForm
from .models import Activity, Comment, Location


def filter_activities(request):
    """Return the filtered upcoming activities and the template context for the filter form."""
    upcoming = Activity.objects.visible_to(request.user).upcoming().for_list()
    suggestions = {activity.sport.name for activity in upcoming}
    suggestions |= {activity.location.name for activity in upcoming}

    activities = upcoming
    filter_form = ActivityFilterForm(request.GET)
    if not request.user.is_authenticated:
        del filter_form.fields["friends"]
    filter_form.is_valid()
    sport = filter_form.cleaned_data.get("sport")
    words = filter_form.cleaned_data.get("q", "").split()
    level = filter_form.cleaned_data.get("level")
    when = filter_form.cleaned_data.get("when")
    friends = filter_form.cleaned_data.get("friends", False)
    if sport:
        activities = activities.filter(sport=sport)
    for word in words:
        activities = activities.filter(
            Q(sport__name__icontains=word)
            | Q(location__name__icontains=word)
            | Q(location__address__icontains=word)
            | Q(description__icontains=word)
        )
    if when:
        days = 1 if when == "today" else 7
        midnight = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
        activities = activities.filter(start__lt=midnight + timedelta(days=days))
    if level:
        activities = activities.filter(level__in=[level, Activity.Level.ALL])
    if friends:
        activities = activities.filter(organizer__in=friends_of(request.user))
    return activities, {
        "filter_form": filter_form,
        "suggestions": sorted(suggestions),
        "sport": sport,
        "words": words,
        "more_filters": bool(when or level or friends),
        "is_filtered": bool(sport or words or when or level or friends),
    }


def home(request):
    activities, context = filter_activities(request)
    context["activities"] = activities
    if request.user.is_authenticated:
        joined = request.user.joined_activities.upcoming()
        context["next_activity"] = joined.select_related("sport", "location").first()
    return render(request, "activities/home.html", context)


def activity_map(request):
    activities, context = filter_activities(request)
    matching = Location.objects.all()
    if context["sport"]:
        matching = matching.filter(sports=context["sport"])
    for word in context["words"]:
        matching = matching.filter(
            Q(name__icontains=word) | Q(address__icontains=word) | Q(sports__name__icontains=word)
        )
    if context["more_filters"]:
        # These filters only fit activities, so locations without a match are left out
        matching = matching.none()
    matching_ids = set(matching.values_list("pk", flat=True))

    # A location is shown if it matches itself or if one of its activities does
    locations = []
    for location in Location.objects.prefetch_related("sports"):
        location.upcoming = [
            activity for activity in activities if activity.location_id == location.pk
        ]
        if location.upcoming or location.pk in matching_ids:
            locations.append(location)
    return render(request, "activities/map.html", context | {"locations": locations})


def get_visible_activity(request, pk):
    return get_object_or_404(Activity.objects.visible_to(request.user), pk=pk)


def invitable_friends(user, activity):
    friends = friends_of(user).exclude(pk__in=activity.participants.all())
    if activity.group:
        friends = friends.filter(pk__in=activity.group.chat.members.all())
    return friends


def render_detail(request, activity, comment_form):
    context = {
        "invitable": (
            invitable_friends(request.user, activity)
            if request.user.is_authenticated and activity.is_open and activity.free_places
            else []
        ),
        "activity": activity,
        "comments": activity.comments.select_related("author"),
        "comment_form": comment_form,
    }
    return render(request, "activities/activity_detail.html", context)


def activity_detail(request, pk):
    return render_detail(request, get_visible_activity(request, pk), CommentForm())


def preselected(request):
    """Location and group that links from the map or a group already bring along."""
    return {"location": request.GET.get("location"), "group": request.GET.get("group")}


@login_required
def activity_create(request):
    form = ActivityForm(request.POST or None, initial=preselected(request), user=request.user)
    if form.is_valid():
        form.instance.organizer = request.user
        return redirect("activity_detail", pk=form.save().pk)
    return render(
        request, "activities/activity_form.html", {"form": form, "title": "Aktivität anlegen"}
    )


@login_required
def activity_spontaneous(request):
    form = SpontaneousActivityForm(
        request.POST or None, initial=preselected(request), user=request.user
    )
    if form.is_valid():
        form.instance.organizer = request.user
        return redirect("activity_detail", pk=form.save().pk)
    return render(request, "activities/activity_form.html", {"form": form, "title": "Jetzt spontan"})


def notify_others(request, activity, text):
    Notification.objects.send(
        activity.participants.exclude(pk=request.user.pk),
        text,
        reverse("activity_detail", args=[activity.pk]),
    )


def notify_organizer(request, activity, text):
    if activity.organizer != request.user:
        url = reverse("activity_detail", args=[activity.pk])
        Notification.objects.send([activity.organizer], text, url)


def get_own_editable_activity(request, pk):
    activity = get_object_or_404(Activity, pk=pk, organizer=request.user)
    if not activity.is_open or activity.is_running:
        raise Http404
    return activity


@login_required
def activity_edit(request, pk):
    activity = get_own_editable_activity(request, pk)
    form = ActivityForm(request.POST or None, instance=activity, user=request.user)
    if form.is_valid():
        form.save()
        if {"sport", "location", "start"} & set(form.changed_data):
            notify_others(request, activity, f"{request.user} hat „{activity}“ geändert.")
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
        notify_others(request, activity, f"{request.user} hat „{activity}“ abgesagt.")
        return redirect("activity_detail", pk=pk)
    return render(request, "activities/activity_cancel.html", {"activity": activity})


@login_required
@require_POST
def activity_end(request, pk):
    activity = get_object_or_404(Activity, pk=pk, organizer=request.user)
    if not activity.is_running:
        raise Http404
    activity.end = timezone.now()
    activity.save()
    return redirect("activity_detail", pk=pk)


@login_required
@require_POST
def activity_join(request, pk):
    # Check and join in one transaction, so two people cannot take the last place
    with transaction.atomic():
        activity = get_visible_activity(request, pk)
        already_joined = request.user in activity.participants.all()
        if activity.is_open and activity.free_places and not already_joined:
            activity.participants.add(request.user)
            notify_organizer(request, activity, f"{request.user} macht mit: {activity}")
    return redirect("activity_detail", pk=pk)


@login_required
@require_POST
def activity_leave(request, pk):
    activity = get_visible_activity(request, pk)
    if activity.is_open and activity.organizer != request.user:
        activity.participants.remove(request.user)
    return redirect("activity_detail", pk=pk)


@login_required
@require_POST
def activity_invite(request, pk):
    activity = get_visible_activity(request, pk)
    if activity.is_open:
        text = f"{request.user} lädt dich ein: {activity}"
        url = reverse("activity_detail", args=[pk])
        friends = invitable_friends(request.user, activity)
        friends = friends.filter(username__in=request.POST.getlist("friends"))
        # Nobody gets the same invitation twice
        friends = friends.exclude(
            pk__in=Notification.objects.filter(text=text, url=url).values("user")
        )
        Notification.objects.send(friends, text, url)
        messages.success(request, "Deine Einladung ist unterwegs.")
    return redirect("activity_detail", pk=pk)


def redirect_to_comments(activity_pk):
    return redirect(reverse("activity_detail", args=[activity_pk]) + "#kommentare")


@login_required
@require_POST
def comment_create(request, pk):
    activity = get_visible_activity(request, pk)
    form = CommentForm(request.POST)
    if not form.is_valid():
        return render_detail(request, activity, form)
    form.instance.activity = activity
    form.instance.author = request.user
    form.save()
    notify_organizer(request, activity, f"{request.user} hat kommentiert: {activity}")
    return redirect_to_comments(pk)


@login_required
@require_POST
def comment_delete(request, pk):
    comment = get_object_or_404(Comment, pk=pk)
    if request.user not in (comment.author, comment.activity.organizer):
        raise Http404
    comment.delete()
    return redirect_to_comments(comment.activity_id)
