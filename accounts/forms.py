from django import forms

from .models import Profile


class SettingsForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["theme"]
        widgets = {"theme": forms.RadioSelect(attrs={"class": "choice"})}
