from django import forms
from django.contrib.auth import password_validation
from django.utils.translation import gettext as _, gettext_lazy


class SetareParolaForm(forms.Form):
    parola1 = forms.CharField(label=gettext_lazy("Parola nouă"), widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    parola2 = forms.CharField(label=gettext_lazy("Confirmă parola"), widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("parola1"), data.get("parola2")
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError(_("Parolele nu coincid."))
        if p1:
            password_validation.validate_password(p1, self.user)
        return data


class InrolareForm(SetareParolaForm):
    """Account activation. Asks for the name only when the invitation came without one."""

    prenume = forms.CharField(label=gettext_lazy("Prenume"), max_length=100,
                              widget=forms.TextInput(attrs={"autocomplete": "given-name"}))
    nume = forms.CharField(label=gettext_lazy("Nume"), max_length=100,
                           widget=forms.TextInput(attrs={"autocomplete": "family-name"}))

    def __init__(self, *args, cere_nume=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not cere_nume:
            del self.fields["prenume"], self.fields["nume"]


class ParolaUitataForm(forms.Form):
    identificator = forms.CharField(label=gettext_lazy("E-mail sau telefon"), max_length=254,
                                    widget=forms.TextInput(attrs={"autocomplete": "username"}))
