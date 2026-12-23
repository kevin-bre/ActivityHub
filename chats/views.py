from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.models import Friendship, Notification, friends_of

from .forms import GroupForm, MessageForm
from .models import Chat, Group, groups_of


@login_required
def chat_list(request):
    chats = Chat.objects.for_list(request.user)
    for chat in chats:
        chat.partner = chat.partner_of(request.user)
    return render(request, "chats/chat_list.html", {"chats": chats})


@login_required
def chat_detail(request, pk):
    chat = get_object_or_404(Chat, pk=pk, members=request.user)
    can_write = chat.can_write(request.user)
    form = MessageForm(request.POST or None)
    if request.method == "POST":
        if not can_write:
            raise PermissionDenied
        if form.is_valid():
            form.instance.chat = chat
            form.instance.author = request.user
            form.save()
            return redirect("chat_detail", pk=pk)
    # Only the latest messages, in reading order
    messages = list(chat.messages.select_related("author").order_by("-pk")[:100])[::-1]
    chat.mark_as_read(request.user)
    context = {
        "chat": chat,
        "chat_messages": messages,
        "partner": chat.partner_of(request.user),
        "can_write": can_write,
        "form": form,
    }
    return render(request, "chats/chat_detail.html", context)


@login_required
def chat_new_messages(request, pk):
    """The messages after a given one, chat.js asks for them every few seconds."""
    chat = get_object_or_404(Chat, pk=pk, members=request.user)
    after = request.GET.get("after", "")
    if not after.isdecimal():
        raise Http404
    messages = chat.messages.filter(pk__gt=int(after)).select_related("author")
    chat.mark_as_read(request.user)
    return render(request, "chats/messages.html", {"chat": chat, "chat_messages": messages})


@login_required
@require_POST
def chat_direct(request, username):
    friendship = Friendship.objects.between(
        request.user, get_object_or_404(get_user_model(), username=username)
    )
    if not friendship or not friendship.accepted:
        raise PermissionDenied
    chat = Chat.objects.direct(friendship.from_user, friendship.to_user)
    return redirect("chat_detail", pk=chat.pk)


@login_required
def group_list(request):
    own = groups_of(request.user)
    groups = Group.objects.select_related("sport").annotate(member_count=Count("chat__members"))
    context = {
        "own_groups": groups.filter(pk__in=own.values("pk")),
        "other_groups": groups.filter(is_public=True).exclude(pk__in=own.values("pk")),
    }
    return render(request, "chats/group_list.html", context)


def get_visible_group(request, pk):
    """Private groups can only be found by their members."""
    visible = Q(is_public=True) | Q(pk__in=groups_of(request.user).values("pk"))
    return get_object_or_404(Group.objects.filter(visible), pk=pk)


def get_own_group(request, pk):
    return get_object_or_404(Group, pk=pk, owner=request.user)


@login_required
def group_detail(request, pk):
    group = get_visible_group(request, pk)
    members = group.chat.members.order_by("username")
    is_owner = group.owner == request.user
    context = {
        "group": group,
        "members": members,
        "is_member": request.user in members,
        "is_owner": is_owner,
        "addable": friends_of(request.user).exclude(pk__in=members) if is_owner else [],
        "activities": group.activities.visible_to(request.user).upcoming().for_list(),
    }
    return render(request, "chats/group_detail.html", context)


@login_required
def group_create(request):
    form = GroupForm(request.POST or None)
    if form.is_valid():
        with transaction.atomic():
            form.instance.owner = request.user
            form.instance.chat = Chat.objects.create()
            form.instance.chat.add_member(request.user)
            group = form.save()
        return redirect("group_detail", pk=group.pk)
    return render(request, "chats/group_form.html", {"form": form, "title": "Neue Gruppe"})


@login_required
def group_edit(request, pk):
    group = get_own_group(request, pk)
    form = GroupForm(request.POST or None, instance=group)
    if form.is_valid():
        form.save()
        return redirect("group_detail", pk=pk)
    return render(request, "chats/group_form.html", {"form": form, "title": "Gruppe bearbeiten"})


@login_required
def group_delete(request, pk):
    group = get_own_group(request, pk)
    if request.method == "POST":
        # Also deletes the group itself, its messages and its activities
        group.chat.delete()
        return redirect("groups")
    return render(request, "chats/group_delete.html", {"group": group})


@login_required
@require_POST
def group_join(request, pk):
    group = get_visible_group(request, pk)
    group.chat.add_member(request.user)
    return redirect("group_detail", pk=pk)


@login_required
@require_POST
def group_leave(request, pk):
    group = get_visible_group(request, pk)
    if group.owner != request.user:
        group.chat.members.remove(request.user)
    return redirect("groups")


@login_required
@require_POST
def group_add(request, pk):
    group = get_own_group(request, pk)
    friend = get_object_or_404(friends_of(request.user), username=request.POST.get("username"))
    if friend not in group.chat.members.all():
        group.chat.add_member(friend)
        Notification.objects.send(
            [friend],
            f"{request.user} hat dich in die Gruppe „{group}“ aufgenommen.",
            reverse("group_detail", args=[pk]),
        )
    return redirect("group_detail", pk=pk)


@login_required
@require_POST
def group_remove(request, pk):
    group = get_own_group(request, pk)
    member = get_object_or_404(group.chat.members, username=request.POST.get("username"))
    if member != group.owner:
        group.chat.members.remove(member)
    return redirect("group_detail", pk=pk)
