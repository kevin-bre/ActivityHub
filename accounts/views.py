from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from .forms import SettingsForm
from .models import Profile


def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = UserCreationForm(request.POST or None)
    if form.is_valid():
        login(request, form.save())
        return redirect("home")
    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile(request):
    organized = request.user.organized_activities.all()
    joined = request.user.joined_activities.exclude(organizer=request.user)
    context = {
        "activities": organized.not_over().for_list(),
        "joined_activities": joined.not_over().for_list(),
        # Organizers always take part, so this includes their own activities
        "past_activities": request.user.joined_activities.over().for_list().order_by("-start"),
        "following": get_user_model().objects.filter(followers__user=request.user).order_by("username"),
    }
    return render(request, "accounts/profile.html", context)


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
def user_page(request, username):
    person = get_object_or_404(get_user_model(), username=username)
    if person == request.user:
        return redirect("profile")
    context = {
        "person": person,
        "is_followed": person.followers.filter(user=request.user).exists(),
        "activities": person.organized_activities.upcoming().for_list(),
    }
    return render(request, "accounts/user_page.html", context)


@login_required
@require_POST
def follow(request, username):
    person = get_object_or_404(get_user_model(), username=username)
    if person != request.user:
        profile, _ = Profile.objects.get_or_create(user=request.user)
        profile.following.add(person)
    return redirect("user_page", username=username)


@login_required
@require_POST
def unfollow(request, username):
    person = get_object_or_404(get_user_model(), username=username)
    profile, _ = Profile.objects.get_or_create(user=request.user)
    profile.following.remove(person)
    return redirect("user_page", username=username)
