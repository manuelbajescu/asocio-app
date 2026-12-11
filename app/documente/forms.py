from django import forms
from django.utils import timezone

from asociatie.forms import DATE
from sedinte.forms import EXTENSII_IMAGINI, verifica_fisier
from sedinte.models import PunctOrdineZi, Sedinta

from .models import Document
from django.utils.translation import gettext as _, gettext_lazy

EXTENSII_DOCUMENT = {"pdf", "jpg", "jpeg", "png"}


class DocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ["titlu", "categorie", "emitent", "destinatari", "descriere", "cere_confirmare", "cere_semnatura",
                  "termen_confirmare", "sedinta", "punct"]
        widgets = {"descriere": forms.Textarea(attrs={"rows": 2}), "termen_confirmare": DATE}
        help_texts = {"destinatari": gettext_lazy("Documentele pentru conducere nu se arată proprietarilor."),
                      "sedinta": gettext_lazy("Opțional: documentul se discută sau se votează la această ședință.")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sedinta"].queryset = Sedinta.objects.exclude(stare=Sedinta.Stare.ANULATA).order_by("-data_ora")
        self.fields["sedinta"].empty_label = _("– nicio ședință –")
        self.fields["punct"].queryset = PunctOrdineZi.objects.filter(
            stare=PunctOrdineZi.Stare.ACCEPTAT).select_related("sedinta").order_by("-sedinta__data_ora", "ordine")
        self.fields["punct"].empty_label = _("– niciun punct –")
        self.fields["punct"].label_from_instance = lambda p: _("{tip} {data} · punctul {nr}. {titlu}").format(tip=p.sedinta.tip_scurt, data=f"{timezone.localtime(p.sedinta.data_ora):%d.%m.%Y}", nr=p.ordine, titlu=p.titlu)

    def clean(self):
        d = super().clean()
        if d.get("punct") and d.get("sedinta") and d["punct"].sedinta_id != d["sedinta"].pk:
            self.add_error("punct", _("Punctul ales nu e din ședința aleasă."))
        if d.get("cere_semnatura") and not d.get("cere_confirmare"):
            self.add_error("cere_semnatura", _("Semnătura se dă odată cu „Am luat la cunoștință”: bifează și confirmarea."))
        if d.get("punct") and not d.get("sedinta"):
            d["sedinta"] = d["punct"].sedinta
        return d


class ContinutForm(forms.Form):
    text = forms.CharField(label=gettext_lazy("textul documentului"), required=False, widget=forms.Textarea(attrs={"rows": 10}),
                           help_text=gettext_lazy("Se afișează direct în pagină, ușor de citit pe telefon. Poți pune textul, "
                                     "fișierul sau amândouă."))
    fisier = forms.FileField(label=gettext_lazy("fișierul (PDF sau imagine, max. 10 MB)"), required=False)
    nota = forms.CharField(label=gettext_lazy("ce s-a schimbat față de versiunea anterioară"), max_length=300, required=False)

    def __init__(self, *args, are_fisier=False, cu_nota=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.are_fisier = are_fisier
        if not cu_nota:
            del self.fields["nota"]
        if are_fisier:
            self.fields["sterge_fisier"] = forms.BooleanField(label=_("șterge fișierul existent"), required=False)

    def clean_fisier(self):
        return verifica_fisier(self.cleaned_data.get("fisier"), EXTENSII_DOCUMENT)

    def clean(self):
        d = super().clean()
        pastreaza = self.are_fisier and not d.get("sterge_fisier")
        if not (d.get("text") or "").strip() and not d.get("fisier") and not pastreaza:
            raise forms.ValidationError(_("Pune textul documentului sau încarcă fișierul."))
        return d


class HartieForm(forms.Form):
    data = forms.DateField(label=gettext_lazy("data semnării"), widget=DATE, initial=timezone.localdate)


class BorderouForm(forms.Form):
    scan = forms.FileField(label=gettext_lazy("borderoul semnat (PDF sau poze)"))

    def clean_scan(self):
        return verifica_fisier(self.cleaned_data.get("scan"), EXTENSII_IMAGINI)


class RetrageForm(forms.Form):
    motiv = forms.CharField(label=gettext_lazy("motivul retragerii"), max_length=300,
                            widget=forms.TextInput(attrs={"placeholder": gettext_lazy("Ex.: înlocuit de hotărârea AG din 18.12.2026")}))
