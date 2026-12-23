from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_POST

from .forms import SettingsForm
from .models import Friendship, Notification, Profile, friends_of


def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = UserCreationForm(request.POST or None)
    if form.is_valid():
        login(request, form.save())
        return redirect("home")
    return render(request, "accounts/register.html", {"form": form})


def render_person(request, person, **context):
    joined = person.joined_activities.filter(cancelled=False)
    context |= {
        "person": person,
        "past_count": joined.over().count(),
        "organized_count": person.organized_activities.filter(cancelled=False).count(),
        "friend_count": friends_of(person).count(),
    }
    return render(request, "accounts/person.html", context)


@login_required
def profile(request):
    show_past = request.GET.get("ansicht") == "vergangen"
    # Organizers always take part, so this includes their own activities
    activities = request.user.joined_activities.for_list()
    return render_person(
        request,
        request.user,
        is_self=True,
        show_past=show_past,
        activities=activities.over().order_by("-start") if show_past else activities.not_over(),
    )


@login_required
def user_page(request, username):
    person = get_object_or_404(get_user_model(), username=username)
    if person == request.user:
        return redirect("profile")
    return render_person(
        request,
        person,
        friendship=Friendship.objects.between(request.user, person),
        activities=person.organized_activities.visible_to(request.user).upcoming().for_list(),
    )


@login_required
def settings(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    form = SettingsForm(request.POST or None, instance=profile)
    if form.is_valid():
        form.save()
        messages.success(request, "Deine Einstellungen wurden gespeichert.")
        return redirect("settings")
    return render(request, "accounts/settings.html", {"form": form})


class PasswordChange(SuccessMessageMixin, PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("settings")
    success_message = "Dein Passwort wurde geändert."


@login_required
def friends(request):
    query = request.GET.get("q", "").strip()
    found = get_user_model().objects.none()
    if query:
        found = get_user_model().objects.filter(username__icontains=query)
        found = found.exclude(pk=request.user.pk).order_by("username")[:20]
    requests = Friendship.objects.filter(accepted=False).select_related("from_user", "to_user")
    context = {
        "query": query,
        "found": found,
        "received": requests.filter(to_user=request.user),
        "sent": requests.filter(from_user=request.user),
        "friends": friends_of(request.user),
    }
    return render(request, "accounts/friends.html", context)


def accept_friendship(friendship):
    friendship.accepted = True
    friendship.save()
    Notification.objects.send(
        [friendship.from_user],
        f"{friendship.to_user} hat deine Freundschaftsanfrage angenommen.",
        reverse("user_page", args=[friendship.to_user.username]),
    )


@login_required
@require_POST
def friend_request(request, username):
    person = get_object_or_404(get_user_model(), username=username)
    with transaction.atomic():
        friendship = Friendship.objects.between(request.user, person)
        if friendship and not friendship.accepted and friendship.to_user == request.user:
            # Both want to be friends, so there is nothing left to ask
            accept_friendship(friendship)
        elif not friendship and person != request.user:
            Friendship.objects.create(from_user=request.user, to_user=person)
            Notification.objects.send(
                [person], f"{request.user} möchte mit dir befreundet sein.", reverse("friends")
            )
    return redirect("user_page", username=username)


@login_required
@require_POST
def friend_accept(request, username):
    friendship = get_object_or_404(
        Friendship, from_user__username=username, to_user=request.user, accepted=False
    )
    accept_friendship(friendship)
    return redirect("friends")


@login_required
@require_POST
def friend_remove(request, username):
    """Ends a friendship, declines a request or takes back the own request."""
    person = get_object_or_404(get_user_model(), username=username)
    friendship = Friendship.objects.between(request.user, person)
    if friendship:
        friendship.delete()
    return redirect("friends")


@login_required
def notifications(request):
    # Read the list first, so that new entries are still highlighted this one time
    entries = list(request.user.notifications.all()[:50])
    request.user.notifications.filter(read=False).update(read=True)
    return render(request, "accounts/notifications.html", {"notifications": entries})
