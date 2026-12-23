from django import forms

from .models import Profile


class SettingsForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["bio", "favorite_sports", "theme"]
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 2, "placeholder": "Zum Beispiel: Laufe gern früh am Morgen."}),
            "favorite_sports": forms.CheckboxSelectMultiple,
            "theme": forms.RadioSelect,
        }
