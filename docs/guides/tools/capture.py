"""Take the screenshots used by the user guides.

Run against a local instance freshly populated with the fictional demo data:

    cd app && DEBUG=1 ASOCIO_DEMO=1 python manage.py reset_demo
    DEBUG=1 ASOCIO_DEMO=1 ALLOWED_HOSTS=localhost python manage.py runserver 8000
    python docs/guides/tools/capture.py [--base http://localhost:8000]

Images are written to docs/guides/img/. Some steps change the demo data
(a vote is started to show the code screen), so reset the demo before
running the script again.
"""
import argparse
import io
import os
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "img"
PAROLA = "demo-asocio-2026"
DESKTOP = {"width": 1280, "height": 820}
MOBIL = {"width": 390, "height": 760}

# Demo-only hints that a real association never sees
ASCUNDE = ".demo-banner{display:none!important}"

# (file, role, path, viewport, options)
# options: scroll = text to scroll to the top of the view; full = whole page; action = callable(page)


def _cod_completat(p):
    """Type the demo code into the field and hide the demo hint, as a real user would see it."""
    cod = p.locator(".info-box b").first.inner_text()
    p.fill("#id_cod_verificare", cod)
    p.evaluate("document.querySelectorAll('.info-box').forEach(e => e.remove())")


def _vot_cod(p):
    p.get_by_text("Pentru", exact=True).first.click()
    p.click('button:has-text("Trimite votul")')
    p.wait_for_load_state()
    _cod_completat(p)


def _document_cod(p):
    p.check('input[type=checkbox]')
    p.click('main button:has-text("Am luat la cunoștință")')
    p.wait_for_load_state()
    _cod_completat(p)


CADRE = [
    # Shared screens
    ("comun-autentificare", None, "/autentificare/", MOBIL, {}),
    ("comun-profil", "proprietar", "/profil/", MOBIL, {}),
    ("comun-acord", "proprietar", "/profil/acord/sms/", MOBIL, {}),
    ("comun-limba", "proprietar", "/profil/", MOBIL, {"scroll": "Limba · Language"}),
    # Owner (mobile)
    ("proprietar-acasa", "proprietar", "/", MOBIL, {}),
    ("proprietar-sedinta", "proprietar", "/sedinte/4/", MOBIL, {}),
    ("proprietar-participare", "proprietar", "/sedinte/4/", MOBIL, {"scroll": "Cum participi?"}),
    ("proprietar-ordine", "proprietar", "/sedinte/4/", MOBIL, {"scroll": "Ordinea de zi"}),
    ("proprietar-convocare", "proprietar", "/sedinte/4/convocare/", MOBIL, {}),
    ("proprietar-documente", "proprietar", "/documente/", MOBIL, {}),
    ("proprietar-document", "proprietar", "/documente/1/", MOBIL, {}),
    ("proprietar-document-confirma", "proprietar", "/documente/1/", MOBIL, {"scroll": "Dovada informării"}),
    ("proprietar-document-cod", "proprietar", "/documente/1/", MOBIL, {"action": _document_cod, "scroll": "Dovada informării"}),
    ("proprietar-sedinta-vot", "proprietar", "/sedinte/6/", MOBIL, {}),
    ("proprietar-vot", "proprietar", "/sedinte/6/vot/16/buletin/", MOBIL, {}),
    ("proprietar-vot-cod", "proprietar", "/sedinte/6/vot/16/buletin/", MOBIL, {"action": _vot_cod, "scroll": "Votul ales"}),
    ("proprietar-vot-rezultat", "proprietar", "/sedinte/6/vot/15/buletin/", MOBIL, {"scroll": "Rezultat final"}),
    ("proprietar-registre", "proprietar", "/registre/", MOBIL, {}),
    # President (desktop)
    ("presedinte-tablou", "presedinte", "/", DESKTOP, {}),
    ("presedinte-asociatie", "presedinte", "/asociatie/", DESKTOP, {}),
    ("presedinte-apartamente", "presedinte", "/apartamente/", DESKTOP, {}),
    ("presedinte-import", "presedinte", "/apartamente/import/", DESKTOP, {}),
    ("presedinte-persoana", "presedinte", "/persoane/30/", DESKTOP, {}),
    ("presedinte-roluri", "presedinte", "/roluri/", DESKTOP, {}),
    ("presedinte-acorduri", "presedinte", "/acorduri/", DESKTOP, {}),
    ("presedinte-sedinta-noua", "presedinte", "/sedinte/noua/", DESKTOP, {}),
    ("presedinte-ordine", "presedinte", "/sedinte/4/", DESKTOP, {}),
    ("presedinte-convoaca", "presedinte", "/sedinte/5/convoaca/", DESKTOP, {}),
    ("presedinte-convocare", "presedinte", "/sedinte/4/?tab=convocare", DESKTOP, {}),
    ("presedinte-checkin", "presedinte", "/sedinte/6/?tab=prezenta", DESKTOP, {}),
    ("presedinte-vot-tab", "presedinte", "/sedinte/6/?tab=vot", DESKTOP, {}),
    ("presedinte-vot-punct", "presedinte", "/sedinte/6/vot/16/", DESKTOP, {}),
    ("presedinte-pv", "presedinte", "/sedinte/3/?tab=pv", DESKTOP, {}),
    ("presedinte-documente", "presedinte", "/documente/", DESKTOP, {}),
    ("presedinte-document-nou", "presedinte", "/documente/nou/", DESKTOP, {}),
    ("presedinte-publica", "presedinte", "/documente/5/publica/", DESKTOP, {}),
    ("presedinte-dovada", "presedinte", "/documente/1/", DESKTOP, {}),
    ("presedinte-registre", "presedinte", "/registre/", DESKTOP, {}),
    ("presedinte-carte-imobil", "presedinte", "/registre/cartea-de-imobil/", DESKTOP, {}),
    ("presedinte-mesaje", "presedinte", "/mesaje/", DESKTOP, {}),
    ("presedinte-jurnal", "presedinte", "/jurnal/", DESKTOP, {}),
    # Executive committee member (desktop)
    ("comitet-tablou", "comitet", "/", DESKTOP, {}),
    ("comitet-sedinta", "comitet", "/sedinte/5/", DESKTOP, {}),
    ("comitet-participanti", "comitet", "/sedinte/4/?tab=participanti", DESKTOP, {}),
    # Auditor (desktop)
    ("cenzor-tablou", "cenzor", "/", DESKTOP, {}),
    ("cenzor-pv", "cenzor", "/sedinte/3/?tab=pv", DESKTOP, {}),
    ("cenzor-vot", "cenzor", "/sedinte/6/vot/15/", DESKTOP, {}),
    ("cenzor-registre", "cenzor", "/registre/", DESKTOP, {}),
    ("cenzor-jurnal", "cenzor", "/jurnal/", DESKTOP, {}),
]


def _salveaza(png: bytes, tinta: Path, latime: int):
    """Store the screenshot at about 200 dpi of its printed size, to keep the repository small."""
    im = Image.open(io.BytesIO(png)).convert("RGB")
    im = im.resize((latime, round(im.height * latime / im.width)), Image.LANCZOS)
    im.save(tinta, "JPEG", quality=85, optimize=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--only", default="", help="comma-separated file names")
    a = ap.parse_args()
    only = {x for x in a.only.split(",") if x}
    OUT.mkdir(exist_ok=True)
    exe = os.environ.get("CHROMIUM_PATH") or None
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=exe)
        sesiuni = {}
        for nume, rol, cale, vp, opt in CADRE:
            if only and nume not in only:
                continue
            cheie = (rol, vp["width"])
            if cheie not in sesiuni:
                scale = 2 if vp is MOBIL else 1.5
                ctx = browser.new_context(viewport=vp, device_scale_factor=scale, locale="ro-RO")
                p = ctx.new_page()
                if rol:
                    p.goto(a.base + "/autentificare/")
                    p.fill("#id_username", f"{rol}@demo.asocio.ro")
                    p.fill("#id_password", PAROLA)
                    p.click("form button.btn-primary")
                    p.wait_for_load_state()
                sesiuni[cheie] = p
            p = sesiuni[cheie]
            p.goto(a.base + cale)
            p.wait_for_load_state("networkidle")
            p.add_style_tag(content=ASCUNDE)
            if opt.get("action"):
                opt["action"](p)
            if opt.get("scroll"):
                el = p.locator("main").get_by_text(opt["scroll"], exact=False).first
                y = el.evaluate("e => e.getBoundingClientRect().top + window.scrollY")
                antet = 90 if vp is MOBIL else 24  # the sticky mobile header covers the top
                p.evaluate("(y) => window.scrollTo(0, y)", max(0, y - antet))
            p.wait_for_timeout(150)
            _salveaza(p.screenshot(type="png"), OUT / f"{nume}.jpg", 520 if vp is MOBIL else 1400)
            print(nume)
        browser.close()


if __name__ == "__main__":
    main()
