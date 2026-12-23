from datetime import timedelta

from django import forms
from django.utils import timezone

from chats.models import Group, groups_of

from .models import Activity, Comment, Location, Sport


class ActivityFilterForm(forms.Form):
    q = forms.CharField(
        required=False,
        label="Suche",
        widget=forms.TextInput(
            attrs={
                "type": "search",
                "list": "suggestions",
                "aria-label": "Suche",
                "placeholder": "Sportart, Ort oder Stichwort",
            }
        ),
    )
    sport = forms.ModelChoiceField(
        Sport.objects.all(),
        required=False,
        blank=True,
        label="Sportart",
        empty_label="Alle",
        widget=forms.RadioSelect,
    )
    when = forms.ChoiceField(
        choices=[("", "Egal"), ("today", "Heute"), ("week", "Nächste 7 Tage")],
        required=False,
        label="Wann",
        widget=forms.RadioSelect,
    )
    level = forms.ChoiceField(
        choices=[
            ("", "Egal"),
            *(choice for choice in Activity.Level.choices if choice[0] != Activity.Level.ALL),
        ],
        required=False,
        label="Niveau",
        widget=forms.RadioSelect,
    )
    friends = forms.BooleanField(required=False, label="Nur von Freunden")


class SportLocationForm(forms.ModelForm):
    """Checks that the chosen sport is available at the chosen location."""

    sport = forms.ModelChoiceField(
        Sport.objects.all(), label="Sportart", widget=forms.RadioSelect
    )
    location = forms.ModelChoiceField(
        Location.objects.prefetch_related("sports"), label="Ort", widget=forms.RadioSelect
    )

    group = forms.ModelChoiceField(
        Group.objects.none(),
        required=False,
        blank=True,
        label="Für wen?",
        empty_label="Alle",
        widget=forms.RadioSelect,
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["max_participants"].initial = 6
        self.fields["max_participants"].widget.attrs["min"] = 2
        groups = groups_of(user)
        if self.instance.pk or not groups:
            # The group stays fixed, otherwise participants could lose access
            del self.fields["group"]
        else:
            self.fields["group"].queryset = groups

    def clean(self):
        cleaned_data = super().clean()
        sport = cleaned_data.get("sport")
        location = cleaned_data.get("location")
        if sport and location and sport not in location.sports.all():
            available = ", ".join(str(sport) for sport in location.sports.all())
            self.add_error("location", f"An diesem Ort gibt es nur: {available}.")
        return cleaned_data


class ActivityForm(SportLocationForm):
    class Meta:
        model = Activity
        fields = ["sport", "location", "start", "max_participants", "level", "group", "description"]
        widgets = {
            # Browsers only accept this exact format for datetime-local fields
            "start": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
            "level": forms.RadioSelect,
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def clean_start(self):
        start = self.cleaned_data["start"]
        if start <= timezone.now():
            raise forms.ValidationError("Der Beginn muss in der Zukunft liegen.")
        return start

    def clean_max_participants(self):
        max_participants = self.cleaned_data["max_participants"]
        if self.instance.pk and max_participants < self.instance.participant_count:
            raise forms.ValidationError(
                f"Es sind schon {self.instance.participant_count} Personen dabei."
            )
        return max_participants


class SpontaneousActivityForm(SportLocationForm):
    hours = forms.TypedChoiceField(
        label="Wie lange bist du noch da?",
        choices=[(1, "1 Stunde"), (2, "2 Stunden"), (3, "3 Stunden")],
        coerce=int,
        initial=1,
        widget=forms.RadioSelect,
    )

    class Meta:
        model = Activity
        fields = ["sport", "location", "max_participants", "level", "group"]
        widgets = {"level": forms.RadioSelect}

    def save(self, commit=True):
        self.instance.start = timezone.now()
        self.instance.end = self.instance.start + timedelta(hours=self.cleaned_data["hours"])
        return super().save(commit)


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["text"]
        widgets = {"text": forms.Textarea(
                attrs={"rows": 1, "placeholder": "Frag etwas oder sag Hallo", "aria-label": "Kommentar"}
            )}
