from datetime import datetime, time

from django import forms
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy

from asociatie.forms import DATE

from .models import Consultare, Intrebare

MAX_VARIANTE = 12


class ConsultareForm(forms.ModelForm):
    termen_zi = forms.DateField(
        label=gettext_lazy("se închide automat la sfârșitul zilei de"), required=False, widget=DATE,
        help_text=gettext_lazy("Fără termen, o închizi tu, când vrei."))

    class Meta:
        model = Consultare
        fields = ["titlu", "descriere", "destinatari", "anonima", "rezultate"]
        widgets = {"descriere": forms.Textarea(attrs={"rows": 3})}
        help_texts = {"titlu": gettext_lazy("De exemplu: „Schimbăm firma de curățenie?”"),
                      "descriere": gettext_lazy("De ce întrebați și ce urmează după consultare.")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.termen:
            self.initial["termen_zi"] = timezone.localtime(self.instance.termen).date()
        self.order_fields(["titlu", "descriere", "destinatari", "anonima", "rezultate", "termen_zi"])

    def clean_termen_zi(self):
        zi = self.cleaned_data.get("termen_zi")
        if zi and zi < timezone.localdate():
            raise forms.ValidationError(_("Alege o zi de azi încolo."))
        return zi

    def clean(self):
        d = super().clean()
        if d.get("anonima") and d.get("rezultate") == Consultare.Rezultate.DUPA_RASPUNS:
            self.add_error("rezultate", _("La o consultare anonimă, rezultatele se văd doar după închidere: "
                                          "altfel, urmărind totalurile, s-ar putea afla cine ce a răspuns."))
        return d

    def save(self, commit=True):
        zi = self.cleaned_data.get("termen_zi")
        self.instance.termen = (timezone.make_aware(datetime.combine(zi, time(23, 59)))
                                if zi else None)
        return super().save(commit)


class IntrebareForm(forms.ModelForm):
    variante = forms.CharField(
        label=gettext_lazy("variantele de răspuns, câte una pe rând"), required=False,
        widget=forms.Textarea(attrs={"rows": 5}),
        help_text=gettext_lazy("Pentru întrebările cu variante: între 2 și 12. De exemplu: Da / Nu / Nu mă interesează."))

    class Meta:
        model = Intrebare
        fields = ["text", "tip", "obligatorie"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and not self.is_bound:
            self.initial["variante"] = "\n".join(o.text for o in self.instance.optiuni.all())

    def clean(self):
        d = super().clean()
        linii = [x.strip()[:200] for x in (d.get("variante") or "").splitlines() if x.strip()]
        unice = list(dict.fromkeys(linii))
        if d.get("tip") and d["tip"] != Intrebare.Tip.TEXT:
            if len(unice) < 2:
                self.add_error("variante", _("Scrie cel puțin două variante, câte una pe rând."))
            elif len(unice) > MAX_VARIANTE:
                self.add_error("variante", _("Cel mult {n} variante.").format(n=MAX_VARIANTE))
        d["lista_variante"] = unice if d.get("tip") != Intrebare.Tip.TEXT else []
        return d


class RaspunsForm(forms.Form):
    """One field per question. Field names: q<question id>."""

    def __init__(self, *args, consultare=None, initiale=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.intrebari = list(consultare.intrebari.prefetch_related("optiuni"))
        initiale = initiale or {}
        for i in self.intrebari:
            nume = f"q{i.pk}"
            if i.tip == Intrebare.Tip.TEXT:
                f = forms.CharField(label=i.text, required=i.obligatorie, max_length=2000,
                                    widget=forms.Textarea(attrs={"rows": 3}))
            else:
                alegeri = [(str(o.pk), o.text) for o in i.optiuni.all()]
                if i.tip == Intrebare.Tip.UNIC:
                    f = forms.ChoiceField(label=i.text, required=i.obligatorie, choices=alegeri,
                                          widget=forms.RadioSelect)
                else:
                    f = forms.MultipleChoiceField(label=i.text, required=i.obligatorie, choices=alegeri,
                                                  widget=forms.CheckboxSelectMultiple)
            f.intrebare = i
            self.fields[nume] = f
            if i.pk in initiale:
                v = initiale[i.pk]
                if i.tip == Intrebare.Tip.UNIC:
                    v = str(v[0]) if v else None
                elif i.tip == Intrebare.Tip.MULTIPLU:
                    v = [str(x) for x in v]
                self.initial[nume] = v

    def campuri(self):
        """(question, bound field, list of selected values as strings) for the template."""
        rez = []
        for i in self.intrebari:
            bf = self[f"q{i.pk}"]
            v = bf.value()
            alese = [str(x) for x in v] if isinstance(v, (list, tuple)) else ([str(v)] if v else [])
            rez.append({"i": i, "f": bf, "alese": alese})
        return rez

    def valori(self) -> dict:
        rez = {}
        for i in self.intrebari:
            v = self.cleaned_data.get(f"q{i.pk}")
            if i.tip == Intrebare.Tip.TEXT:
                rez[i.pk] = (v or "").strip()
            elif i.tip == Intrebare.Tip.UNIC:
                rez[i.pk] = [int(v)] if v else []
            else:
                rez[i.pk] = [int(x) for x in v or []]
        return rez

    def clean(self):
        d = super().clean()
        if not self.errors and not any(v for v in self.valori().values()):
            raise forms.ValidationError(_("Răspunde la cel puțin o întrebare."))
        return d
