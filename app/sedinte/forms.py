from datetime import datetime, time

from django import forms
from django.utils import timezone

from asociatie.forms import DATE

from .models import DocumentSedinta, Hotarare, Participant, ProcesVerbal, PunctOrdineZi, Sedinta

EXTENSII_DOCUMENTE = {"pdf", "jpg", "jpeg", "png", "doc", "docx", "xls", "xlsx", "odt", "ods"}
EXTENSII_IMAGINI = {"pdf", "jpg", "jpeg", "png", "heic", "webp"}
MAX_MB = 10


def verifica_fisier(f, extensii):
    if not f:
        return f
    ext = f.name.rsplit(".", 1)[-1].lower() if "." in f.name else ""
    if ext not in extensii:
        raise forms.ValidationError(f"Tip de fișier neacceptat. Se acceptă: {', '.join(sorted(extensii))}.")
    if f.size > MAX_MB * 1024 * 1024:
        raise forms.ValidationError(f"Fișierul are peste {MAX_MB} MB.")
    return f


class SedintaForm(forms.ModelForm):
    data = forms.DateField(label="data", widget=DATE)
    ora = forms.TimeField(label="ora", widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"))

    class Meta:
        model = Sedinta
        fields = ["tip", "data", "ora", "locatie", "fizic", "online", "link_online", "descriere", "regula_cvorum"]
        widgets = {"descriere": forms.Textarea(attrs={"rows": 3})}
        help_texts = {"regula_cvorum": "Regula se verifică cu juristul asociației. La ședința comitetului se "
                                       "numără membrii cu drept de vot."}

    def __init__(self, *args, tipuri=None, **kwargs):
        super().__init__(*args, **kwargs)
        if tipuri is not None:
            self.fields["tip"].choices = [c for c in Sedinta.Tip.choices if c[0] in tipuri]
        if self.instance.pk:
            dt = timezone.localtime(self.instance.data_ora)
            self.initial.update({"data": dt.date(), "ora": dt.time()})
            if self.instance.stare != Sedinta.Stare.CIORNA:
                self.fields["tip"].disabled = True
        else:
            self.initial.setdefault("ora", time(19, 0))

    def clean(self):
        d = super().clean()
        if not d.get("fizic") and not d.get("online"):
            raise forms.ValidationError("Alege cel puțin o formă de participare: fizic sau online.")
        if d.get("data") and d.get("ora"):
            d["data_ora"] = timezone.make_aware(datetime.combine(d["data"], d["ora"]))
        return d

    def save(self, commit=True):
        self.instance.data_ora = self.cleaned_data["data_ora"]
        return super().save(commit)


class PunctForm(forms.ModelForm):
    class Meta:
        model = PunctOrdineZi
        fields = ["titlu", "descriere", "tip", "majoritate"]
        widgets = {"descriere": forms.Textarea(attrs={"rows": 3})}

    def clean(self):
        d = super().clean()
        if d.get("tip") == PunctOrdineZi.Tip.INFORMARE:
            d["majoritate"] = ""
        return d


class PropunereForm(forms.Form):
    titlu = forms.CharField(label="ce propui", max_length=200)
    descriere = forms.CharField(label="de ce, pe scurt", widget=forms.Textarea(attrs={"rows": 3}), required=False)


class NoteForm(forms.Form):
    note = forms.CharField(label="notițele secretarului", widget=forms.Textarea(attrs={"rows": 4}), required=False)


class DocumentForm(forms.ModelForm):
    class Meta:
        model = DocumentSedinta
        fields = ["titlu", "punct", "fisier"]

    def __init__(self, *args, sedinta=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["punct"].queryset = sedinta.puncte_acceptate() if sedinta else PunctOrdineZi.objects.none()
        self.fields["punct"].empty_label = "Pentru toată ședința"
        self.fields["fisier"].help_text = f"PDF, imagine, Word sau Excel, cel mult {MAX_MB} MB."

    def clean_fisier(self):
        return verifica_fisier(self.cleaned_data.get("fisier"), EXTENSII_DOCUMENTE)


class AfisForm(forms.Form):
    afisat_la = forms.DateField(label="data afișării la avizier", widget=DATE)
    foto = forms.FileField(label="fotografia afișului", required=False,
                           help_text="O poză cu afișul pus la avizier (JPG, PNG sau PDF).")

    def clean_foto(self):
        return verifica_fisier(self.cleaned_data.get("foto"), EXTENSII_IMAGINI)


class TabelScanForm(forms.Form):
    scan = forms.FileField(label="tabelul semnat, scanat sau fotografiat",
                           help_text="PDF sau imagini, cel mult 10 MB.")

    def clean_scan(self):
        return verifica_fisier(self.cleaned_data.get("scan"), EXTENSII_IMAGINI)


class RsvpForm(forms.Form):
    rsvp = forms.ChoiceField(label="cum participi", choices=Participant.Rsvp.choices, widget=forms.RadioSelect)
    reprezentant = forms.CharField(label="numele reprezentantului", max_length=150, required=False)
    imputernicire = forms.FileField(label="împuternicirea semnată (PDF sau poză)", required=False)

    def __init__(self, *args, sedinta=None, participant=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.participant = participant
        if sedinta is not None:
            optiuni = [c for c in Participant.Rsvp.choices
                       if not (c[0] == "online" and not sedinta.online) and not (c[0] == "fizic" and not sedinta.fizic)]
            if not sedinta.este_ag:
                optiuni = [c for c in optiuni if c[0] != "reprezentant"]
            self.fields["rsvp"].choices = optiuni

    def clean_imputernicire(self):
        return verifica_fisier(self.cleaned_data.get("imputernicire"), EXTENSII_IMAGINI)

    def clean(self):
        d = super().clean()
        if d.get("rsvp") == Participant.Rsvp.REPREZENTANT:
            if not d.get("reprezentant", "").strip():
                self.add_error("reprezentant", "Scrie numele persoanei care te reprezintă.")
            are = d.get("imputernicire") or (self.participant and self.participant.imputernicire)
            if not are:
                self.add_error("imputernicire", "Încarcă împuternicirea semnată (o poză clară e suficientă).")
        return d


class AnulareForm(forms.Form):
    motiv = forms.CharField(label="motivul anulării", max_length=300)


class PVForm(forms.ModelForm):
    class Meta:
        model = ProcesVerbal
        fields = ["continut"]
        widgets = {"continut": forms.Textarea(attrs={"rows": 24, "class": "mono"})}


class ObservatiiCenzorForm(forms.ModelForm):
    class Meta:
        model = ProcesVerbal
        fields = ["observatii_cenzor"]
        widgets = {"observatii_cenzor": forms.Textarea(attrs={"rows": 4})}


class HotarareForm(forms.ModelForm):
    class Meta:
        model = Hotarare
        fields = ["punct", "text", "rezultat_vot"]
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, sedinta=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["punct"].queryset = sedinta.puncte_acceptate() if sedinta else PunctOrdineZi.objects.none()
        self.fields["punct"].empty_label = "Fără punct asociat"


class PVSemnatForm(forms.Form):
    fisier = forms.FileField(label="procesul-verbal semnat, scanat", help_text="PDF sau imagini, cel mult 10 MB.")

    def clean_fisier(self):
        return verifica_fisier(self.cleaned_data.get("fisier"), EXTENSII_IMAGINI)
