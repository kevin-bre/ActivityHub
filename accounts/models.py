from django.conf import settings
from django.db import models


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
    following = models.ManyToManyField(
        settings.AUTH_USER_MODEL, related_name="followers", verbose_name="Folgt", blank=True
    )

    def __str__(self):
        return str(self.user)
