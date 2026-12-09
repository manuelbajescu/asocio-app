from django import forms
from django.utils import timezone

from asociatie.forms import DATE
from sedinte.forms import EXTENSII_IMAGINI, verifica_fisier
from sedinte.models import PunctOrdineZi, Sedinta

from .models import Document

EXTENSII_DOCUMENT = {"pdf", "jpg", "jpeg", "png"}


class DocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ["titlu", "categorie", "emitent", "destinatari", "descriere", "cere_confirmare",
                  "termen_confirmare", "sedinta", "punct"]
        widgets = {"descriere": forms.Textarea(attrs={"rows": 2}), "termen_confirmare": DATE}
        help_texts = {"destinatari": "Documentele pentru conducere nu se arată proprietarilor.",
                      "sedinta": "Opțional: documentul se discută sau se votează la această ședință."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sedinta"].queryset = Sedinta.objects.exclude(stare=Sedinta.Stare.ANULATA).order_by("-data_ora")
        self.fields["sedinta"].empty_label = "– nicio ședință –"
        self.fields["punct"].queryset = PunctOrdineZi.objects.filter(
            stare=PunctOrdineZi.Stare.ACCEPTAT).select_related("sedinta").order_by("-sedinta__data_ora", "ordine")
        self.fields["punct"].empty_label = "– niciun punct –"
        self.fields["punct"].label_from_instance = lambda p: f"{p.sedinta.tip_scurt} {timezone.localtime(p.sedinta.data_ora):%d.%m.%Y} · punctul {p.ordine}. {p.titlu}"

    def clean(self):
        d = super().clean()
        if d.get("punct") and d.get("sedinta") and d["punct"].sedinta_id != d["sedinta"].pk:
            self.add_error("punct", "Punctul ales nu e din ședința aleasă.")
        if d.get("punct") and not d.get("sedinta"):
            d["sedinta"] = d["punct"].sedinta
        return d


class ContinutForm(forms.Form):
    text = forms.CharField(label="textul documentului", required=False, widget=forms.Textarea(attrs={"rows": 10}),
                           help_text="Se afișează direct în pagină, ușor de citit pe telefon. Poți pune textul, "
                                     "fișierul sau amândouă.")
    fisier = forms.FileField(label="fișierul (PDF sau imagine, max. 10 MB)", required=False)
    nota = forms.CharField(label="ce s-a schimbat față de versiunea anterioară", max_length=300, required=False)

    def __init__(self, *args, are_fisier=False, cu_nota=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.are_fisier = are_fisier
        if not cu_nota:
            del self.fields["nota"]
        if are_fisier:
            self.fields["sterge_fisier"] = forms.BooleanField(label="șterge fișierul existent", required=False)

    def clean_fisier(self):
        return verifica_fisier(self.cleaned_data.get("fisier"), EXTENSII_DOCUMENT)

    def clean(self):
        d = super().clean()
        pastreaza = self.are_fisier and not d.get("sterge_fisier")
        if not (d.get("text") or "").strip() and not d.get("fisier") and not pastreaza:
            raise forms.ValidationError("Pune textul documentului sau încarcă fișierul.")
        return d


class HartieForm(forms.Form):
    data = forms.DateField(label="data semnării", widget=DATE, initial=timezone.localdate)


class BorderouForm(forms.Form):
    scan = forms.FileField(label="borderoul semnat (PDF sau poze)")

    def clean_scan(self):
        return verifica_fisier(self.cleaned_data.get("scan"), EXTENSII_IMAGINI)


class RetrageForm(forms.Form):
    motiv = forms.CharField(label="motivul retragerii", max_length=300,
                            widget=forms.TextInput(attrs={"placeholder": "Ex.: înlocuit de hotărârea AG din 18.12.2026"}))
