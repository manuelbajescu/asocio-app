from django import forms
from django.utils.translation import gettext as _, gettext_lazy

from . import imagini
from .models import SetariAsistent
from .sarcini.pv import sedinte_posibile
from .servicii import MAX_POZE, MAX_TEXT


class PozeInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class PozeField(forms.FileField):
    """One or more photos; returns [(file, extension)] with the type taken from the content."""

    widget = PozeInput(attrs={"accept": "image/jpeg,image/png,image/webp,image/heic,image/heif", "multiple": True})

    def clean(self, data, initial=None):
        fisiere = data if isinstance(data, (list, tuple)) else [data]
        fisiere = [f for f in (super(PozeField, self).clean(f, initial) for f in fisiere or [None]) if f]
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


class CerereForm(forms.Form):
    """What the president needs, written, photographed or both."""

    text = forms.CharField(label=gettext_lazy("Ce vrei să pregătești?"), required=False, max_length=MAX_TEXT,
                           widget=forms.Textarea(attrs={"rows": 4}))
    poze = PozeField(label=gettext_lazy("Poze"), required=False)
    sedinta = forms.ModelChoiceField(queryset=None, label=gettext_lazy("Ședința"), empty_label=None)

    def __init__(self, *args, sarcina=None, **kwargs):
        super().__init__(*args, **kwargs)
        if sarcina and sarcina.cu_sedinta:
            self.fields["sedinta"].queryset = sedinte_posibile()
        else:
            del self.fields["sedinta"]

    def clean(self):
        d = super().clean()
        if not self.errors and not (d.get("text") or d.get("poze")):
            raise forms.ValidationError(_("Scrie ce ai nevoie sau adaugă o poză."))
        return d


class MesajForm(forms.Form):
    """What the president writes in the conversation, from any page."""

    text = forms.CharField(required=False, max_length=MAX_TEXT)
    poze = PozeField(required=False)
    cale = forms.CharField(required=False, max_length=300)

    def clean(self):
        d = super().clean()
        if not self.errors and not (d.get("text") or d.get("poze")):
            raise forms.ValidationError(_("Scrie un mesaj sau adaugă o poză."))
        return d


class ListaForm(forms.Form):
    poze = PozeField(label=gettext_lazy("Poze cu lista"))
    scara = forms.CharField(
        label=gettext_lazy("Scara, dacă nu e scrisă pe hârtie"), max_length=20, required=False)


class AcordForm(forms.Form):
    """Accepted when turning the assistant on. The cost is part of it where the server's service is used."""

    date = forms.BooleanField(label=gettext_lazy(
        "Am înțeles: la furnizorul asistentului (Anthropic) ajung mesajele și pozele mele și datele din aplicație de care "
        "are nevoie răspunsul, inclusiv nume, telefoane și e-mailuri. Asociația trebuie să îi informeze pe proprietari."))
    cost = forms.BooleanField(label=gettext_lazy(
        "Asociația plătește cât consumă asistentul, la costul furnizorului, pe lângă abonament."))

    def __init__(self, *args, serviciu=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not serviciu:
            del self.fields["cost"]


class CheieForm(forms.Form):
    cheie = forms.CharField(
        label=gettext_lazy("Cheia API"), max_length=300,
        widget=forms.PasswordInput(attrs={"autocomplete": "off", "spellcheck": "false", "placeholder": "sk-ant-…"}))
    parola = forms.CharField(label=gettext_lazy("Parola ta din Asocio"),
                             widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def clean_cheie(self):
        cheie = self.cleaned_data["cheie"].strip()
        if not (cheie.startswith("sk-ant-") and cheie.isascii() and cheie.isprintable() and " " not in cheie):
            raise forms.ValidationError(_("Asta nu pare o cheie Anthropic. Cheile încep cu sk-ant-."))
        return cheie


class PreferinteForm(forms.ModelForm):
    class Meta:
        model = SetariAsistent
        fields = ["model", "limita_usd"]
