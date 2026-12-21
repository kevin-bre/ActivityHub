from django import forms

from .models import Sport


class SportFilterForm(forms.Form):
    sport = forms.ModelChoiceField(
        Sport.objects.all(), required=False, label="Sportart", empty_label="Alle Sportarten"
    )
