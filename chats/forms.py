from django import forms

from activities.models import Sport

from .models import Group, Message


class GroupForm(forms.ModelForm):
    sport = forms.ModelChoiceField(
        Sport.objects.all(),
        required=False,
        blank=True,
        label="Sportart",
        empty_label="Gemischt",
        widget=forms.RadioSelect,
    )
    is_public = forms.TypedChoiceField(
        choices=[(True, "Öffentlich"), (False, "Privat")],
        coerce=lambda value: value == "True",
        initial=True,
        label="Wer darf beitreten?",
        widget=forms.RadioSelect,
    )

    class Meta:
        model = Group
        fields = ["name", "description", "sport", "is_public"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ["text"]
        widgets = {
            "text": forms.Textarea(
                attrs={"rows": 1, "placeholder": "Nachricht", "aria-label": "Nachricht"}
            )
        }
