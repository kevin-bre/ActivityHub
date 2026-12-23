from datetime import timedelta

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.formats import date_format


class Sport(models.Model):
    name = models.CharField("Name", max_length=50, unique=True)
    icon = models.CharField("Symbol", max_length=10, default="🏅", help_text="Ein Emoji")

    class Meta:
        ordering = ["name"]
        verbose_name = "Sportart"
        verbose_name_plural = "Sportarten"

    def __str__(self):
        return self.name


class Location(models.Model):
    name = models.CharField("Name", max_length=100)
    address = models.CharField("Adresse", max_length=200)
    latitude = models.FloatField("Breitengrad")
    longitude = models.FloatField("Längengrad")
    sports = models.ManyToManyField(Sport, related_name="locations", verbose_name="Sportarten")

    class Meta:
        ordering = ["name"]
        verbose_name = "Ort"
        verbose_name_plural = "Orte"

    def __str__(self):
        return self.name


class ActivityQuerySet(models.QuerySet):
    def not_over(self):
        now = timezone.now()
        return self.filter(models.Q(start__gte=now) | models.Q(end__gt=now))

    def over(self):
        now = timezone.now()
        return self.filter(models.Q(start__lt=now, end=None) | models.Q(end__lte=now))

    def visible_to(self, user):
        """Public activities and, for members, those of their groups."""
        visible = models.Q(group=None)
        if user.is_authenticated:
            visible |= models.Q(group__chat__in=user.chats.all())
            # Participants keep access after leaving the group
            visible |= models.Q(pk__in=user.joined_activities.values("pk"))
        return self.filter(visible)

    def upcoming(self):
        """Planned and currently running activities that were not cancelled."""
        return self.not_over().filter(cancelled=False)

    def for_list(self):
        """Load everything a list shows, so that it does not need a query per activity."""
        return self.select_related("sport", "location", "organizer", "group").prefetch_related("participants")


class Activity(models.Model):
    class Level(models.TextChoices):
        ALL = "all", "Alle Niveaus"
        BEGINNER = "beginner", "Anfänger"
        ADVANCED = "advanced", "Fortgeschrittene"
        EXPERT = "expert", "Profis"

    sport = models.ForeignKey(
        Sport, on_delete=models.PROTECT, related_name="activities", verbose_name="Sportart"
    )
    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="activities", verbose_name="Ort"
    )
    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="organized_activities",
        verbose_name="Veranstalter",
    )
    start = models.DateTimeField("Beginn")
    # Only spontaneous activities have an end, they stay open until then
    end = models.DateTimeField("Ende", null=True, blank=True)
    level = models.CharField(
        "Niveau", max_length=10, choices=Level.choices, default=Level.ALL
    )
    description = models.TextField("Beschreibung", blank=True)
    # The organizer counts as a participant, so at least two are needed
    max_participants = models.PositiveSmallIntegerField(
        "Maximale Teilnehmerzahl", validators=[MinValueValidator(2)]
    )
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="joined_activities",
        verbose_name="Teilnehmer",
        blank=True,
    )
    cancelled = models.BooleanField("Abgesagt", default=False)
    # Without a group everybody can see the activity
    group = models.ForeignKey(
        "chats.Group",
        on_delete=models.CASCADE,
        related_name="activities",
        null=True,
        blank=True,
        verbose_name="Gruppe",
    )

    objects = ActivityQuerySet.as_manager()

    class Meta:
        ordering = ["start"]
        verbose_name = "Aktivität"
        verbose_name_plural = "Aktivitäten"

    def __str__(self):
        start = timezone.localtime(self.start)
        return f"{self.sport} – {self.location}, {start:%d.%m.%Y %H:%M}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self.participants.add(self.organizer)

    @property
    def is_open(self):
        return not self.cancelled and (self.end or self.start) > timezone.now()

    @property
    def is_running(self):
        return self.is_open and self.start <= timezone.now()

    @property
    def day_label(self):
        """Heading under which lists show this activity."""
        if self.is_running:
            return "Läuft gerade"
        day = timezone.localdate(self.start)
        today = timezone.localdate()
        if day == today:
            return "Heute"
        if day == today + timedelta(days=1):
            return "Morgen"
        return date_format(day, "l, j. F" if day.year == today.year else "l, j. F Y")

    # Both use all() so that lists can load the participants with prefetch_related
    @property
    def participant_count(self):
        return len(self.participants.all())

    @property
    def free_places(self):
        return max(self.max_participants - self.participant_count, 0)


class Comment(models.Model):
    activity = models.ForeignKey(
        Activity, on_delete=models.CASCADE, related_name="comments", verbose_name="Aktivität"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="comments",
        verbose_name="Verfasser",
    )
    text = models.TextField("Kommentar", max_length=500)
    created = models.DateTimeField("Erstellt", auto_now_add=True)

    class Meta:
        ordering = ["created", "pk"]
        verbose_name = "Kommentar"
        verbose_name_plural = "Kommentare"

    def __str__(self):
        return f"{self.author}: {self.text[:50]}"
