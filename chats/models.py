from django.conf import settings
from django.db import models, transaction
from django.db.models import Count, F, Max, OuterRef, Q, Subquery

from accounts.models import Friendship


class ChatQuerySet(models.QuerySet):
    def direct(self, user, other):
        """Return the chat between two users, it is created the first time."""
        with transaction.atomic():
            chat = self.filter(group=None, members=user).filter(members=other).first()
            if not chat:
                chat = self.create()
                chat.members.add(user, other)
        return chat

    def for_list(self, user):
        """The chats of a user, latest first, with last message and number of unread ones."""
        last = Message.objects.filter(chat=OuterRef("pk")).order_by("-pk")
        return (
            self.filter(memberships__user=user)
            .annotate(
                last_text=Subquery(last.values("text")[:1]),
                last_author=Subquery(last.values("author__username")[:1]),
                last_created=Subquery(last.values("created")[:1]),
                unread=Count(
                    "messages",
                    filter=Q(messages__pk__gt=F("memberships__last_read"))
                    & ~Q(messages__author=user),
                ),
            )
            .select_related("group__sport")
            .prefetch_related("members")
            .order_by(F("last_created").desc(nulls_last=True), "-created")
        )


class Chat(models.Model):
    """A chat between two friends or, if it has a group, the chat of this group."""

    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL, through="Membership", related_name="chats"
    )
    created = models.DateTimeField(auto_now_add=True)

    objects = ChatQuerySet.as_manager()

    def __str__(self):
        return f"Chat {self.pk}"

    def partner_of(self, user):
        return next((member for member in self.members.all() if member != user), None)

    def can_write(self, user):
        """Members of a group can always write, others only as long as they are friends."""
        if hasattr(self, "group"):
            return True
        partner = self.partner_of(user)
        friendship = partner and Friendship.objects.between(user, partner)
        return bool(friendship and friendship.accepted)

    def add_member(self, user):
        # Older messages do not count as unread for new members
        newest = self.messages.aggregate(newest=Max("pk"))["newest"] or 0
        Membership.objects.get_or_create(chat=self, user=user, defaults={"last_read": newest})

    def mark_as_read(self, user):
        newest = self.messages.aggregate(newest=Max("pk"))["newest"] or 0
        self.memberships.filter(user=user, last_read__lt=newest).update(last_read=newest)


class Membership(models.Model):
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    # Number of the newest message this user has seen
    last_read = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["chat", "user"], name="unique_member")]


class Message(models.Model):
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="messages"
    )
    text = models.TextField("Nachricht", max_length=1000)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return f"{self.author}: {self.text[:50]}"


class Group(models.Model):
    chat = models.OneToOneField(Chat, on_delete=models.CASCADE, related_name="group")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_groups",
        verbose_name="Gegründet von",
    )
    name = models.CharField("Name", max_length=60)
    description = models.CharField("Beschreibung", max_length=300, blank=True)
    sport = models.ForeignKey(
        "activities.Sport",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Sportart",
    )
    is_public = models.BooleanField("Öffentlich", default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Gruppe"
        verbose_name_plural = "Gruppen"

    def __str__(self):
        return self.name

    @property
    def icon(self):
        return self.sport.icon if self.sport else "👥"


def groups_of(user):
    return Group.objects.filter(chat__members=user).select_related("sport")


def unread_chats(user):
    unread = Message.objects.filter(
        chat__memberships__user=user, pk__gt=F("chat__memberships__last_read")
    )
    return unread.exclude(author=user).values("chat").distinct().count()
