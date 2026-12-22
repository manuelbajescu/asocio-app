from django import forms
from django.core.files.base import ContentFile
from django.utils.translation import gettext as _, gettext_lazy

from .models import Problema

MAX_MB = 5
# The type comes from the content, not from the name: the file is emailed and shown in the hosting console.
SEMNATURI = {"png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"), "jpg": lambda b: b.startswith(b"\xff\xd8\xff"),
             "webp": lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP"}


def tip_imagine(continut: bytes) -> str | None:
    return next((ext for ext, ok in SEMNATURI.items() if ok(continut)), None)


class ProblemaForm(forms.Form):
    destinatie = forms.ChoiceField(label=gettext_lazy("Despre ce este vorba?"), choices=Problema.Destinatie.choices,
                                   widget=forms.RadioSelect)
    text = forms.CharField(
        label=gettext_lazy("Ce s-a întâmplat?"), max_length=4000,
        widget=forms.Textarea(attrs={"rows": 6}))
    captura = forms.FileField(
        label=gettext_lazy("Captură de ecran sau poză"), required=False,
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}))
    de = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, destinatii, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["destinatie"].choices = [c for c in Problema.Destinatie.choices if c[0] in destinatii]
        self.unica = destinatii[0] if len(destinatii) == 1 else None
        if self.unica:  # nothing to choose
            del self.fields["destinatie"]

    def clean(self):
        d = super().clean()
        if self.unica:
            d["destinatie"] = self.unica
        return d

    def clean_captura(self):
        f = self.cleaned_data.get("captura")
        if not f:
            return None
        if f.size > MAX_MB * 1024 * 1024:
            raise forms.ValidationError(_("Imaginea are peste {n} MB.").format(n=MAX_MB))
        continut = f.read()
        ext = tip_imagine(continut)
        if ext is None:
            raise forms.ValidationError(_("Alege o imagine PNG, JPG sau WebP."))
        return ContentFile(continut, name=f"captura.{ext}")
