from django import forms

from asociatie.forms import DATE
from asociatie.models import Apartament
from sedinte.forms import EXTENSII_DOCUMENTE, EXTENSII_IMAGINI, verifica_fisier
from sedinte.models import Hotarare

from .models import Corespondenta, DateCladire, DocumentTehnic, EvenimentTehnic, InscriereImobil
from django.utils.translation import gettext as _, gettext_lazy

MOTIV = forms.CharField(
    label=gettext_lazy("motivul corecturii"), max_length=400,
    help_text=gettext_lazy("Apare în istoricul înscrierii, lângă valoarea veche. Ex.: nume scris greșit la înscriere."))


def _widgets_data(form):
    for f in form.fields.values():
        if isinstance(f, forms.DateField):
            f.widget = DATE


class CuMotiv(forms.ModelForm):
    """Correction form: the same fields, plus a mandatory reason."""

    def __init__(self, *args, corectura=False, **kwargs):
        super().__init__(*args, **kwargs)
        _widgets_data(self)
        self.corectura = corectura
        if corectura:
            self.fields["motiv"] = MOTIV
            for camp in getattr(self.Meta, "fara_la_corectura", []):
                self.fields.pop(camp, None)


class DateCladireForm(forms.ModelForm):
    class Meta:
        model = DateCladire
        fields = DateCladire.CAMPURI
        widgets = {"observatii": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _widgets_data(self)


class DocumentTehnicForm(CuMotiv):
    class Meta:
        model = DocumentTehnic
        fields = ["capitol", "titlu", "data", "unde", "fisier"]
        fara_la_corectura = ["fisier"]

    def clean_fisier(self):
        return verifica_fisier(self.cleaned_data.get("fisier"), EXTENSII_DOCUMENTE)


class EvenimentForm(CuMotiv):
    class Meta:
        model = EvenimentTehnic
        fields = ["data", "categorie", "titlu", "descriere", "apartament", "executant", "autorizatie", "hotarare",
                  "stare", "data_rezolvare", "rezolvare", "fisier"]
        fara_la_corectura = ["fisier"]
        widgets = {"descriere": forms.Textarea(attrs={"rows": 4}), "rezolvare": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["apartament"].queryset = Apartament.objects.select_related("scara")
        self.fields["hotarare"].queryset = Hotarare.objects.filter(numar__isnull=False).select_related(
            "proces_verbal__sedinta").order_by("-proces_verbal__sedinta__data_ora")
        self.fields["hotarare"].label_from_instance = lambda h: h.denumire

    def clean_fisier(self):
        return verifica_fisier(self.cleaned_data.get("fisier"), EXTENSII_IMAGINI | EXTENSII_DOCUMENTE)

    def clean(self):
        d = super().clean()
        if d.get("stare") == EvenimentTehnic.Stare.REZOLVAT and not d.get("data_rezolvare"):
            self.add_error("data_rezolvare", _("Completează data rezolvării."))
        return d


class InscriereForm(CuMotiv):
    class Meta:
        model = InscriereImobil
        fields = ["nume", "prenume", "act_tip", "act_serie", "act_numar", "data_mutare", "fel_adresa",
                  "domiciliu_act"]

    def clean_nume(self):
        return self.cleaned_data["nume"].strip()

    def clean_act_serie(self):
        return self.cleaned_data["act_serie"].strip().upper()

    def clean_act_numar(self):
        return self.cleaned_data["act_numar"].strip()


class PlecareForm(forms.Form):
    data_plecare = forms.DateField(label=gettext_lazy("data mutării (plecării)"), widget=DATE)

    def __init__(self, *args, inscriere=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.inscriere = inscriere

    def clean_data_plecare(self):
        d = self.cleaned_data["data_plecare"]
        if self.inscriere and d < self.inscriere.data_mutare:
            raise forms.ValidationError(_("Data plecării e înaintea datei mutării."))
        return d


class CorespondentaForm(CuMotiv):
    class Meta:
        model = Corespondenta
        fields = ["directie", "data", "corespondent", "obiect", "raspuns_la", "fisier"]
        fara_la_corectura = ["fisier"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Corespondenta.objects.order_by("-an", "-numar")
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        self.fields["raspuns_la"].queryset = qs
        self.fields["raspuns_la"].label_from_instance = lambda c: f"Nr. {c.nr_complet} · {c.obiect[:60]}"

    def clean_fisier(self):
        return verifica_fisier(self.cleaned_data.get("fisier"), EXTENSII_IMAGINI | EXTENSII_DOCUMENTE)

    def clean_data(self):
        d = self.cleaned_data["data"]
        if self.instance.pk and d.year != self.instance.an:
            raise forms.ValidationError(_("Numărul {nr_complet} e din {an}; data trebuie să rămână în același an.").format(nr_complet=self.instance.nr_complet, an=self.instance.an))
        return d


class MentiuneForm(forms.Form):
    text = forms.CharField(label=gettext_lazy("mențiunea de corectură"), widget=forms.Textarea(attrs={"rows": 4}), max_length=400,
                           help_text=gettext_lazy("Procesul-verbal publicat nu se modifică. Mențiunea apare în registru și pe "
                                     "procesul-verbal tipărit. Ex.: la pagina 2, numele corect este …"))


class StareHotarareForm(forms.Form):
    stare = forms.ChoiceField(label=gettext_lazy("starea nouă"), choices=Hotarare.Stare.choices)
    prin = forms.CharField(label=gettext_lazy("prin ce act"), max_length=200, required=False,
                           help_text=gettext_lazy("Ex.: Hotărârea AG nr. 11/2026; acțiune în instanță, dosar nr. … (art. 52)"))
    motiv = forms.CharField(label=gettext_lazy("mențiune"), max_length=400, required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, hotarare=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.hotarare = hotarare

    def clean(self):
        d = super().clean()
        if self.hotarare and d.get("stare") == self.hotarare.stare:
            raise forms.ValidationError(_("Hotărârea are deja această stare."))
        if d.get("stare") in ("modificata", "abrogata", "contestata") and not d.get("prin"):
            self.add_error("prin", _("Scrie prin ce act s-a schimbat starea."))
        return d
