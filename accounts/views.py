from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.shortcuts import redirect, render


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
