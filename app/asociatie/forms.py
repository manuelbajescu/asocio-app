from django import forms
from django.contrib.auth import get_user_model

from accounts.telefon import normalizeaza, valid

from .models import Apartament, Asociatie, Canal, Mandat, Persoana, Proprietate, Scara

DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class AsociatieForm(forms.ModelForm):
    class Meta:
        model = Asociatie
        fields = ["denumire", "cif", "nr_inregistrare", "data_infiintare", "adresa", "localitate", "judet",
                  "email", "telefon"]
        widgets = {"data_infiintare": DATE}


class ApartamentForm(forms.ModelForm):
    scara_noua = forms.CharField(label="sau o scară nouă", max_length=20, required=False)

    class Meta:
        model = Apartament
        fields = ["scara", "numar", "etaj", "nr_camere", "suprafata_utila", "cota_parte", "observatii"]
        widgets = {"observatii": forms.Textarea(attrs={"rows": 3})}
        localized_fields = ["suprafata_utila", "cota_parte"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in ("suprafata_utila", "cota_parte"):
            self.fields[f].widget.attrs["inputmode"] = "decimal"

    def clean(self):
        data = super().clean()
        noua = (data.get("scara_noua") or "").strip()
        if noua:
            data["scara"], _ = Scara.objects.get_or_create(denumire=noua,
                                                           defaults={"ordine": Scara.objects.count() + 1})
            self.instance.scara = data["scara"]
        qs = Apartament.objects.filter(scara=data.get("scara"), numar=data.get("numar"))
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if data.get("numar") and qs.exists():
            self.add_error("numar", "Există deja un apartament cu acest număr pe scara aleasă.")
        return data


class PersoanaForm(forms.ModelForm):
    """The person's details and the contacts defined by the president."""

    class Meta:
        model = Persoana
        fields = ["prenume", "nume", "email", "telefon", "observatii"]
        widgets = {"observatii": forms.Textarea(attrs={"rows": 2}),
                   "telefon": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "07xx xxx xxx"})}

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if email:
            if Persoana.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
                raise forms.ValidationError("Adresa e deja folosită de altă persoană din asociație.")
            u = get_user_model().objects.filter(email__iexact=email)
            if self.instance.utilizator_id:
                u = u.exclude(pk=self.instance.utilizator_id)
            if u.exists():
                raise forms.ValidationError("Adresa e deja folosită pentru autentificare de alt cont.")
        return email

    def clean_telefon(self):
        tel = normalizeaza(self.cleaned_data["telefon"])
        if tel:
            if not valid(tel):
                raise forms.ValidationError("Numărul nu pare valid (ex.: 0722 123 456 sau +40 722 123 456).")
            if Persoana.objects.filter(telefon=tel).exclude(pk=self.instance.pk).exists():
                raise forms.ValidationError("Numărul e deja folosit de altă persoană din asociație.")
            u = get_user_model().objects.filter(telefon=tel)
            if self.instance.utilizator_id:
                u = u.exclude(pk=self.instance.utilizator_id)
            if u.exists():
                raise forms.ValidationError("Numărul e deja folosit pentru autentificare de alt cont.")
        return tel


class ProprietateForm(forms.ModelForm):
    class Meta:
        model = Proprietate
        fields = ["tip", "cota_detinere", "contact_principal", "act_proprietate", "data_inceput"]
        widgets = {"data_inceput": DATE}


class MandatForm(forms.ModelForm):
    """The president and committee members are chosen from owners; the auditor can also be external."""

    persoana = forms.ModelChoiceField(
        queryset=Persoana.objects.all(), label="persoana", required=False,
        help_text="Președintele și comitetul: doar proprietari. Cenzorul: orice persoană din listă sau una nouă, mai jos.")
    ext_prenume = forms.CharField(label="prenume", max_length=100, required=False)
    ext_nume = forms.CharField(label="nume", max_length=100, required=False)
    ext_email = forms.EmailField(label="e-mail", required=False)
    ext_telefon = forms.CharField(label="telefon", max_length=20, required=False,
                                  widget=forms.TextInput(attrs={"inputmode": "tel", "placeholder": "07xx xxx xxx"}))

    class Meta:
        model = Mandat
        fields = ["rol", "persoana", "data_inceput", "hotarare"]
        widgets = {"data_inceput": DATE}

    CAMPURI_EXTERN = ("ext_prenume", "ext_nume", "ext_email", "ext_telefon")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        proprietari = Persoana.proprietari_actuali()
        cenzori = Persoana.objects.filter(mandate__rol=Mandat.Rol.CENZOR)
        self.fields["persoana"].queryset = (proprietari | cenzori).distinct().order_by("nume", "prenume")

    def campuri_extern(self):
        return [self[n] for n in self.CAMPURI_EXTERN]

    def clean(self):
        data = super().clean()
        rol, p = data.get("rol"), data.get("persoana")
        extern = data.get("ext_prenume") or data.get("ext_nume")
        if p and extern:
            raise forms.ValidationError("Alege o persoană din listă sau completează una nouă, nu amândouă.")
        if not p and not extern:
            raise forms.ValidationError("Alege persoana.")
        if extern:
            if rol != Mandat.Rol.CENZOR:
                raise forms.ValidationError("Doar cenzorul poate fi din afara asociației. Președintele și "
                                            "membrii comitetului se aleg dintre proprietari.")
            if not (data.get("ext_prenume") and data.get("ext_nume")):
                raise forms.ValidationError("Completează prenumele și numele cenzorului.")
            self._valideaza_contact_extern(data)
        elif rol != Mandat.Rol.CENZOR and not p.proprietati_active().exists():
            self.add_error("persoana", f"{p} nu e proprietar în asociație. Președintele și membrii comitetului "
                                       "se aleg dintre proprietari.")
        return data

    def _valideaza_contact_extern(self, data):
        verificare = PersoanaForm(data={"prenume": data["ext_prenume"], "nume": data["ext_nume"],
                                        "email": data.get("ext_email") or "",
                                        "telefon": data.get("ext_telefon") or ""})
        if not verificare.is_valid():
            for camp in ("email", "telefon"):
                for e in verificare.errors.get(camp, []):
                    self.add_error(f"ext_{camp}", e)
        else:
            data["ext_email"] = verificare.cleaned_data["email"]
            data["ext_telefon"] = verificare.cleaned_data["telefon"]

    def persoana_aleasa(self):
        """The existing person or the external one, created now."""
        d = self.cleaned_data
        if d.get("persoana"):
            return d["persoana"]
        return Persoana.objects.create(prenume=d["ext_prenume"], nume=d["ext_nume"], email=d.get("ext_email") or "",
                                       telefon=d.get("ext_telefon") or "",
                                       observatii="Cenzor din afara asociației")


class AcordHartieForm(forms.Form):
    canal = forms.ChoiceField(choices=Canal.choices, label="canalul")
    data_semnarii = forms.DateField(label="data semnării", widget=DATE)
    document = forms.FileField(label="formularul semnat, scanat (PDF, JPG sau PNG, max. 5 MB)")

    def __init__(self, *args, persoana=None, **kwargs):
        self.persoana = persoana
        super().__init__(*args, **kwargs)

    def clean_document(self):
        f = self.cleaned_data["document"]
        if f.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Fișierul depășește 5 MB.")
        nume = f.name.lower()
        if not nume.endswith((".pdf", ".jpg", ".jpeg", ".png")):
            raise forms.ValidationError("Sunt acceptate doar fișiere PDF, JPG sau PNG.")
        cap = f.read(8)
        f.seek(0)
        if not cap.startswith((b"%PDF", b"\xff\xd8", b"\x89PNG")):
            raise forms.ValidationError("Fișierul nu pare a fi un PDF sau o imagine.")
        return f

    def clean(self):
        data = super().clean()
        canal = data.get("canal")
        if canal and self.persoana:
            contact = self.persoana.email if canal == "email" else self.persoana.telefon
            if not contact:
                raise forms.ValidationError("Persoana nu are contact definit pe acest canal. Adaugă-l întâi.")
        return data


class CodForm(forms.Form):
    cod = forms.CharField(label="Codul primit", max_length=6, min_length=6,
                          widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code",
                                                        "pattern": "[0-9]{6}"}))


class AcordAplicatieForm(forms.Form):
    accept = forms.BooleanField(label="Am citit textul și îmi dau acordul scris pentru acest canal.")


class ImportForm(forms.Form):
    fisier = forms.FileField(label="Fișier CSV")

