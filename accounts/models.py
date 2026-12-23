from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import models
from django.db.models import Q
from django.db.models.functions import Greatest, Least


class Profile(models.Model):
    """Extra data for a user, created when it is needed for the first time."""

    class Theme(models.TextChoices):
        AUTO = "auto", "Wie Gerät"
        LIGHT = "light", "Hell"
        DARK = "dark", "Dunkel"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    theme = models.CharField(
        "Darstellung", max_length=10, choices=Theme.choices, default=Theme.AUTO
    )
    bio = models.CharField("Über mich", max_length=200, blank=True)
    favorite_sports = models.ManyToManyField(
        "activities.Sport", verbose_name="Lieblingssportarten", blank=True
    )

    def __str__(self):
        return str(self.user)


class FriendshipQuerySet(models.QuerySet):
    def between(self, user, other):
        """The friendship or open request between two users, no matter who asked."""
        return self.filter(
            Q(from_user=user, to_user=other) | Q(from_user=other, to_user=user)
        ).first()


class Friendship(models.Model):
    """Starts as a request and becomes a friendship when the other user accepts it."""

    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_friendships"
    )
    to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="received_friendships"
    )
    accepted = models.BooleanField("Angenommen", default=False)
    created = models.DateTimeField("Erstellt", auto_now_add=True)

    objects = FriendshipQuerySet.as_manager()

    class Meta:
        verbose_name = "Freundschaft"
        verbose_name_plural = "Freundschaften"
        constraints = [
            # One entry per pair, also when both ask each other
            models.UniqueConstraint(
                Least("from_user", "to_user"), Greatest("from_user", "to_user"), name="unique_pair"
            ),
            models.CheckConstraint(condition=~Q(from_user=models.F("to_user")), name="not_with_self"),
        ]

    def __str__(self):
        return f"{self.from_user} – {self.to_user}"


def friends_of(user):
    sent = Friendship.objects.filter(from_user=user, accepted=True).values("to_user")
    received = Friendship.objects.filter(to_user=user, accepted=True).values("from_user")
    friends = get_user_model().objects.filter(Q(pk__in=sent) | Q(pk__in=received))
    return friends.select_related("profile").order_by("username")


class NotificationQuerySet(models.QuerySet):
    def send(self, users, text, url):
        self.bulk_create(Notification(user=user, text=text, url=url) for user in users)


class Notification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    text = models.CharField(max_length=300)
    url = models.CharField(max_length=200)
    created = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)

    objects = NotificationQuerySet.as_manager()

    class Meta:
        ordering = ["-created", "-pk"]

    def __str__(self):
        return self.text
