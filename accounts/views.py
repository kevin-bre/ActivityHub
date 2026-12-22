from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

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
        "activities": organized.select_related("sport", "location").prefetch_related("participants"),
        "joined_activities": joined.select_related("sport", "location").prefetch_related(
            "participants"
        ),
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
