from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Sport(models.Model):
    name = models.CharField("Name", max_length=50, unique=True)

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
    level = models.CharField(
        "Niveau", max_length=10, choices=Level.choices, default=Level.ALL
    )
    description = models.TextField("Beschreibung", blank=True)
    # The organizer counts as a participant, so at least two are needed
    max_participants = models.PositiveSmallIntegerField(
        "Maximale Teilnehmerzahl", validators=[MinValueValidator(2)]
    )
    cancelled = models.BooleanField("Abgesagt", default=False)

    class Meta:
        ordering = ["start"]
        verbose_name = "Aktivität"
        verbose_name_plural = "Aktivitäten"

    def __str__(self):
        start = timezone.localtime(self.start)
        return f"{self.sport} – {self.location}, {start:%d.%m.%Y %H:%M}"

    @property
    def is_editable(self):
        return not self.cancelled and self.start > timezone.now()
