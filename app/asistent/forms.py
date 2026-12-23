from django import forms
from django.utils.translation import gettext as _, gettext_lazy

from . import imagini
from .models import SetariAsistent
from .servicii import MAX_POZE


class PozeInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class PozeField(forms.FileField):
    """One or more photos; returns [(file, extension)] with the type taken from the content."""

    widget = PozeInput(attrs={"accept": "image/jpeg,image/png,image/webp,image/heic,image/heif", "multiple": True})

    def clean(self, data, initial=None):
        fisiere = data if isinstance(data, (list, tuple)) else [data]
        fisiere = [super(PozeField, self).clean(f, initial) for f in fisiere or [None]]
        if len(fisiere) > MAX_POZE:
            raise forms.ValidationError(_("Alege cel mult {n} poze odată.").format(n=MAX_POZE))
        rez = []
        for f in fisiere:
            if f.size > imagini.MAX_MB * 1024 * 1024:
                raise forms.ValidationError(_("Poza „{nume}” are peste {n} MB.").format(nume=f.name, n=imagini.MAX_MB))
            try:
                rez.append((f, imagini.extensie(f)))
            except imagini.PozaInvalida:
                raise forms.ValidationError(_("„{nume}” nu e o poză pe care o pot deschide. Alege JPG, PNG, WebP sau HEIC.").format(nume=f.name)) from None
        return rez


class ListaForm(forms.Form):
    poze = PozeField(label=gettext_lazy("Poze cu lista"))
    scara = forms.CharField(
        label=gettext_lazy("Scara, dacă nu e scrisă pe hârtie"), max_length=20, required=False)


class CheieForm(forms.Form):
    cheie = forms.CharField(
        label=gettext_lazy("Cheia API"), max_length=300,
        widget=forms.PasswordInput(attrs={"autocomplete": "off", "spellcheck": "false", "placeholder": "sk-ant-…"}))
    parola = forms.CharField(label=gettext_lazy("Parola ta din Asocio"),
                             widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    acord = forms.BooleanField(label=gettext_lazy(
        "Am înțeles: pozele, cu numele și contactele din ele, ajung la furnizor când cer o ciornă, iar asociația "
        "trebuie să îi informeze pe proprietari."))

    def clean_cheie(self):
        cheie = self.cleaned_data["cheie"].strip()
        if not (cheie.startswith("sk-ant-") and cheie.isascii() and cheie.isprintable() and " " not in cheie):
            raise forms.ValidationError(_("Asta nu pare o cheie Anthropic. Cheile încep cu sk-ant-."))
        return cheie


class PreferinteForm(forms.ModelForm):
    class Meta:
        model = SetariAsistent
        fields = ["model", "limita_usd"]
