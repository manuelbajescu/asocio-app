from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.telefon import formateaza, normalizeaza, valid

from .models import Apartament, Asociatie, Canal, Mandat, Persoana, Proprietate, Scara
from django.utils.translation import gettext as _, gettext_lazy

DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class AsociatieForm(forms.ModelForm):
    class Meta:
        model = Asociatie
        fields = ["denumire", "cif", "nr_inregistrare", "data_infiintare", "adresa", "localitate", "judet",
                  "email", "telefon", "limba_implicita"]
        widgets = {"data_infiintare": DATE}


class ApartamentForm(forms.ModelForm):
    scara_noua = forms.CharField(label=gettext_lazy("sau o scară nouă"), max_length=20, required=False)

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
            data["scara"], _creata = Scara.objects.get_or_create(denumire=noua,
                                                           defaults={"ordine": Scara.objects.count() + 1})
            self.instance.scara = data["scara"]
        qs = Apartament.objects.filter(scara=data.get("scara"), numar=data.get("numar"))
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if data.get("numar") and qs.exists():
            self.add_error("numar", _("Există deja un apartament cu acest număr pe scara aleasă."))
        return data


class TelefonInput(forms.TextInput):
    """Shows the number grouped for reading; `clean_telefon` brings it back to the stored form."""

    def __init__(self, attrs=None):
        super().__init__({"inputmode": "tel", "placeholder": gettext_lazy("07xx xxx xxx"), **(attrs or {})})

    def format_value(self, value):
        return formateaza(super().format_value(value), " ")


class PersoanaForm(forms.ModelForm):
    """The person's details and the contacts defined by the president."""

    class Meta:
        model = Persoana
        fields = ["prenume", "nume", "email", "telefon", "observatii"]
        widgets = {"observatii": forms.Textarea(attrs={"rows": 2}),
                   "telefon": TelefonInput()}

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if email:
            if Persoana.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
                raise forms.ValidationError(_("Adresa e deja folosită de altă persoană din asociație."))
            u = get_user_model().objects.filter(email__iexact=email)
            if self.instance.utilizator_id:
                u = u.exclude(pk=self.instance.utilizator_id)
            if u.exists():
                raise forms.ValidationError(_("Adresa e deja folosită pentru autentificare de alt cont."))
        return email

    def clean_telefon(self):
        tel = normalizeaza(self.cleaned_data["telefon"])
        if tel:
            if not valid(tel):
                raise forms.ValidationError(_("Numărul nu pare valid (ex.: 0722 123 456 sau +40 722 123 456)."))
            if Persoana.objects.filter(telefon=tel).exclude(pk=self.instance.pk).exists():
                raise forms.ValidationError(_("Numărul e deja folosit de altă persoană din asociație."))
            u = get_user_model().objects.filter(telefon=tel)
            if self.instance.utilizator_id:
                u = u.exclude(pk=self.instance.utilizator_id)
            if u.exists():
                raise forms.ValidationError(_("Numărul e deja folosit pentru autentificare de alt cont."))
        return tel


class DateleMeleForm(PersoanaForm):
    """The president's own details, edited from the profile."""

    class Meta(PersoanaForm.Meta):
        fields = ["prenume", "nume", "email", "telefon"]

    def clean(self):
        data = super().clean()
        # The contact is also the login: without any, the president would be locked out.
        if not self.errors and not data.get("email") and not data.get("telefon"):
            raise forms.ValidationError(_("Păstrează cel puțin un e-mail sau un telefon: cu ele intri în cont."))
        return data


class ProprietateForm(forms.ModelForm):
    class Meta:
        model = Proprietate
        fields = ["tip", "cota_detinere", "contact_principal", "act_proprietate", "data_inceput"]
        widgets = {"data_inceput": DATE}


class MandatForm(forms.ModelForm):
    """The president and committee members are chosen from owners; the auditor can also be external."""

    persoana = forms.ModelChoiceField(
        queryset=Persoana.objects.all(), label=gettext_lazy("persoana"), required=False,
        help_text=gettext_lazy("Președintele și comitetul: doar proprietari. Cenzorul: orice persoană din listă sau una nouă, mai jos."))
    ext_prenume = forms.CharField(label=gettext_lazy("prenume"), max_length=100, required=False)
    ext_nume = forms.CharField(label=gettext_lazy("nume"), max_length=100, required=False)
    ext_email = forms.EmailField(label=gettext_lazy("e-mail"), required=False)
    ext_telefon = forms.CharField(label=gettext_lazy("telefon"), max_length=20, required=False,
                                  widget=TelefonInput())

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
            raise forms.ValidationError(_("Alege o persoană din listă sau completează una nouă, nu amândouă."))
        if not p and not extern:
            raise forms.ValidationError(_("Alege persoana."))
        if extern:
            if rol != Mandat.Rol.CENZOR:
                raise forms.ValidationError(_("Doar cenzorul poate fi din afara asociației. Președintele și "
                                            "membrii comitetului se aleg dintre proprietari."))
            if not (data.get("ext_prenume") and data.get("ext_nume")):
                raise forms.ValidationError(_("Completează prenumele și numele cenzorului."))
            self._valideaza_contact_extern(data)
        elif rol != Mandat.Rol.CENZOR and not p.proprietati_active().exists():
            self.add_error("persoana", _("{p} nu e proprietar în asociație. Președintele și membrii comitetului se aleg dintre proprietari.").format(p=p))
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


class MandatEditareForm(forms.ModelForm):
    """Correct an active mandate: only its start date and the election decision, not the person or the role."""

    class Meta:
        model = Mandat
        fields = ["data_inceput", "hotarare"]
        labels = {"data_inceput": gettext_lazy("data de început")}
        widgets = {"data_inceput": DATE}

    def clean_data_inceput(self):
        data = self.cleaned_data["data_inceput"]
        if "data_inceput" not in self.changed_data:
            return data
        if data > timezone.localdate():
            raise forms.ValidationError(_("Mandatul e în vigoare, așa că nu poate începe în viitor."))
        ulterior = self.instance.presedinti_anteriori().filter(data_inceput__gt=data).first()
        if ulterior:
            raise forms.ValidationError(_("{persoana} a fost președinte de la {data}. Mandatul nu poate începe mai devreme.").format(
                persoana=ulterior.persoana, data=f"{ulterior.data_inceput:%d.%m.%Y}"))
        return data


class AcordHartieForm(forms.Form):
    canal = forms.ChoiceField(choices=Canal.choices, label=gettext_lazy("canalul"))
    data_semnarii = forms.DateField(label=gettext_lazy("data semnării"), widget=DATE)
    document = forms.FileField(label=gettext_lazy("formularul semnat, scanat (PDF, JPG sau PNG, max. 5 MB)"))

    def __init__(self, *args, persoana=None, **kwargs):
        self.persoana = persoana
        super().__init__(*args, **kwargs)

    def clean_document(self):
        f = self.cleaned_data["document"]
        if f.size > 5 * 1024 * 1024:
            raise forms.ValidationError(_("Fișierul depășește 5 MB."))
        nume = f.name.lower()
        if not nume.endswith((".pdf", ".jpg", ".jpeg", ".png")):
            raise forms.ValidationError(_("Sunt acceptate doar fișiere PDF, JPG sau PNG."))
        cap = f.read(8)
        f.seek(0)
        if not cap.startswith((b"%PDF", b"\xff\xd8", b"\x89PNG")):
            raise forms.ValidationError(_("Fișierul nu pare a fi un PDF sau o imagine."))
        return f

    def clean(self):
        data = super().clean()
        canal = data.get("canal")
        if canal and self.persoana:
            contact = self.persoana.email if canal == "email" else self.persoana.telefon
            if not contact:
                raise forms.ValidationError(_("Persoana nu are contact definit pe acest canal. Adaugă-l întâi."))
        return data


class CodForm(forms.Form):
    cod = forms.CharField(label=gettext_lazy("Codul primit"), max_length=6, min_length=6,
                          widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code",
                                                        "pattern": "[0-9]{6}"}))


class AcordAplicatieForm(forms.Form):
    accept = forms.BooleanField(label=gettext_lazy("Am citit textul și îmi dau acordul scris pentru acest canal."))


class ImportForm(forms.Form):
    fisier = forms.FileField(label=gettext_lazy("Fișier CSV"))

