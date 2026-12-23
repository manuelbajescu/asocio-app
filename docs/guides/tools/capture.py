"""Take the screenshots used by the user guides.

Run against a local instance freshly populated with the fictional demo data:

    cd app && DEBUG=1 ASOCIO_DEMO=1 python manage.py reset_demo
    DEBUG=1 ASOCIO_DEMO=1 ALLOWED_HOSTS=localhost python manage.py runserver 8000
    python docs/guides/tools/capture.py [--base http://localhost:8000]

Images are written to docs/guides/img/. Some steps change the demo data
(a vote is started to show the code screen), so reset the demo before
running the script again.

The assistant's entry form and settings look different on the demo (nothing can be typed there), so those pictures
need an instance without ASOCIO_DEMO, holding a copy of the demo data and a made-up key (see docs/guides/README.md):

    python docs/guides/tools/capture.py --fara-demo --base http://localhost:8001

Not covered: comun-parola-noua (the new password page) needs a reset link
from a real request, so it was taken by hand.
"""
import argparse
import io
import os
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "img"
PAROLA = "demo-asocio-2026"  # NOSONAR - public password of the fictional demo accounts
DESKTOP = {"width": 1280, "height": 820}
MOBIL = {"width": 390, "height": 760}

PROP, PRES, COM, CENZ = "proprietar", "presedinte", "comitet", "cenzor"
AG_CONVOCATA = "/sedinte/4/"    # ordinary general meeting, convened
AG_IN_CURS = "/sedinte/6/"      # extraordinary general meeting, in progress, point 2 open for voting
CE_INCHEIATA = "/sedinte/3/"
AG_INCHEIATA = "/sedinte/1/"    # ordinary general meeting, closed, minutes published    # committee meeting, closed, minutes in draft
REGULAMENT = "/documente/1/"    # document that asks for acknowledgement
ACORD = "/documente/6/"         # document that asks for a handwritten signature
PROFIL = "/profil/"
REGISTRE = "/registre/"
JURNAL = "/jurnal/"

# Demo-only hints that a real association never sees
ASCUNDE = ".demo-banner{display:none!important}"

# (file, role, path, viewport, options)
# options: scroll = text to scroll to the top of the view; full = whole page; action = callable(page)


def _cod_completat(p):
    """Type the demo code into the field and hide the demo hint, as a real user would see it."""
    cod = p.locator(".verificare-pas .info-box b").first.inner_text()
    p.fill("#id_cod_verificare", cod)
    p.evaluate("document.querySelectorAll('.verificare-pas .info-box').forEach(e => e.remove())")


def _vot_cod(p):
    p.get_by_text("Pentru", exact=True).first.click()
    p.click('button:has-text("Trimite votul")')
    p.wait_for_load_state()
    _cod_completat(p)


def _deschide_resetarea(p):
    p.locator("summary", has_text="A uitat parola?").click()


def _document_cod(p):
    p.check('input[type=checkbox]')
    p.click('main button:has-text("Am luat la cunoștință")')
    p.wait_for_load_state()
    _cod_completat(p)


def _semneaza(p):
    """Draw a made-up signature in the signature box with the mouse (as a finger would)."""
    import math
    p.locator("#dovada input[type=checkbox]").check()
    c = p.locator(".semnatura-pad canvas")
    c.scroll_into_view_if_needed()
    b = c.bounding_box()
    x0, y0, w, h = b["x"], b["y"], b["width"], b["height"]
    p.mouse.move(x0 + 30, y0 + h * 0.6)
    p.mouse.down()
    for i in range(160):
        t = i / 160
        unda = math.sin(t * 6 * 2 * math.pi)
        p.mouse.move(x0 + 30 + t * (w - 80) + 14 * unda, y0 + h * 0.55 - 28 * unda * (1 - t * 0.5) - 25 * t)
    p.mouse.up()
    p.mouse.move(x0 + w * 0.25, y0 + h * 0.72)
    p.mouse.down()
    p.mouse.move(x0 + w * 0.8, y0 + h * 0.66, steps=15)
    p.mouse.up()


def _semnat(p):
    _semneaza(p)
    p.click('#dovada button:has-text("Semnez")')
    p.wait_for_load_state()
    _cod_completat(p)
    p.click('#dovada button:has-text("Semnez")')
    p.wait_for_load_state()


def _prezenta_semneaza(p):
    """Open the signature page for the first present participant and draw a signature."""
    p.locator("main a:has-text('Semnează')").first.click()
    p.wait_for_load_state()
    p.add_style_tag(content=ASCUNDE)
    _semneaza(p)


def _pv_semneaza(p):
    p.click("a:has-text('Semnează procesul-verbal')")
    p.wait_for_load_state()
    _semneaza(p)
    p.click('#dovada button:has-text("Semnez")')
    p.wait_for_load_state()
    _cod_completat(p)
    p.click('#dovada button:has-text("Semnez")')
    p.wait_for_load_state()
    p.add_style_tag(content=ASCUNDE)


def _dovada_semnatura(p):
    p.locator("a[href*='/dovada/']").first.click()
    p.wait_for_load_state()
    p.add_style_tag(content=ASCUNDE)


def _asistent_exemplu(p):
    """Ask the assistant for the demo's ready-made example and wait for the draft."""
    p.click("main form button.btn-primary")
    p.wait_for_load_state()
    p.add_style_tag(content=ASCUNDE)


def _asistent_discutie(p):
    """Demo: the prepared conversation, up to the first draft. It stays in the database for the copy without ASOCIO_DEMO."""
    p.click("[data-ch-deschide]")
    p.click(".ch-replici button >> nth=0")
    p.wait_for_selector("[data-ch-ciorna]")


def _asistent_fereastra(p):
    p.click("[data-ch-deschide]")
    p.wait_for_selector("[data-ch-ciorna]")
    p.wait_for_timeout(600)


CADRE = [
    # Shared screens
    ("comun-autentificare", None, "/autentificare/", MOBIL, {}),
    ("comun-parola-uitata", None, "/parola-uitata/", MOBIL, {}),
    ("comun-profil", PROP, PROFIL, MOBIL, {}),
    ("comun-acord", PROP, "/profil/acord/sms/", MOBIL, {}),
    ("comun-limba", PROP, PROFIL, MOBIL, {"scroll": "Limba · Language"}),
    # Owner (mobile)
    ("proprietar-acasa", PROP, "/", MOBIL, {}),
    ("proprietar-sedinta", PROP, AG_CONVOCATA, MOBIL, {}),
    ("proprietar-participare", PROP, AG_CONVOCATA, MOBIL, {"scroll": "Cum participi?"}),
    ("proprietar-ordine", PROP, AG_CONVOCATA, MOBIL, {"scroll": "Ordinea de zi"}),
    ("proprietar-convocare", PROP, AG_CONVOCATA + "convocare/", MOBIL, {}),
    ("proprietar-documente", PROP, "/documente/", MOBIL, {}),
    ("proprietar-document", PROP, REGULAMENT, MOBIL, {}),
    ("proprietar-document-confirma", PROP, REGULAMENT, MOBIL, {"scroll": "Dovada informării"}),
    ("proprietar-document-cod", PROP, REGULAMENT, MOBIL, {"action": _document_cod, "scroll": "Dovada informării"}),
    ("proprietar-document-semnatura", PROP, ACORD, MOBIL, {"action": _semneaza, "scroll": "Semnătura ta"}),
    ("proprietar-document-semnat", PROP, ACORD, MOBIL, {"action": _semnat, "scroll": "Dovada informării"}),
    ("proprietar-sedinta-vot", PROP, AG_IN_CURS, MOBIL, {}),
    ("proprietar-vot", PROP, AG_IN_CURS + "vot/16/buletin/", MOBIL, {}),
    ("proprietar-vot-cod", PROP, AG_IN_CURS + "vot/16/buletin/", MOBIL, {"action": _vot_cod, "scroll": "Votul ales"}),
    ("proprietar-vot-rezultat", PROP, AG_IN_CURS + "vot/15/buletin/", MOBIL, {"scroll": "Rezultat final"}),
    ("proprietar-registre", PROP, REGISTRE, MOBIL, {}),
    # President (desktop)
    ("presedinte-tablou", PRES, "/", DESKTOP, {}),
    ("presedinte-asociatie", PRES, "/asociatie/", DESKTOP, {}),
    ("presedinte-apartamente", PRES, "/apartamente/", DESKTOP, {}),
    ("presedinte-import", PRES, "/apartamente/import/", DESKTOP, {}),
    ("presedinte-persoana", PRES, "/persoane/30/", DESKTOP, {}),
    ("presedinte-resetare-parola", PRES, "/persoane/24/", DESKTOP, {"action": _deschide_resetarea}),
    ("presedinte-roluri", PRES, "/roluri/", DESKTOP, {}),
    ("presedinte-acorduri", PRES, "/acorduri/", DESKTOP, {}),
    ("presedinte-sedinta-noua", PRES, "/sedinte/noua/", DESKTOP, {}),
    ("presedinte-ordine", PRES, AG_CONVOCATA, DESKTOP, {}),
    ("presedinte-convoaca", PRES, "/sedinte/5/convoaca/", DESKTOP, {}),
    ("presedinte-convocare", PRES, AG_CONVOCATA + "?tab=convocare", DESKTOP, {}),
    ("presedinte-checkin", PRES, AG_IN_CURS + "?tab=prezenta", DESKTOP, {}),
    ("presedinte-vot-tab", PRES, AG_IN_CURS + "?tab=vot", DESKTOP, {}),
    ("presedinte-vot-punct", PRES, AG_IN_CURS + "vot/16/", DESKTOP, {}),
    ("presedinte-pv", PRES, CE_INCHEIATA + "?tab=pv", DESKTOP, {}),
    ("presedinte-documente", PRES, "/documente/", DESKTOP, {}),
    ("presedinte-document-nou", PRES, "/documente/nou/", DESKTOP, {}),
    ("presedinte-publica", PRES, "/documente/5/publica/", DESKTOP, {}),
    ("presedinte-dovada", PRES, REGULAMENT, DESKTOP, {}),
    ("presedinte-prezenta-semnatura", PRES, AG_IN_CURS + "?tab=prezenta", DESKTOP, {"action": _prezenta_semneaza}),
    ("presedinte-pv-semnaturi", PRES, AG_INCHEIATA + "?tab=pv", DESKTOP,
     {"action": _pv_semneaza, "scroll": "Semnăturile procesului-verbal"}),
    ("presedinte-dovada-semnatura", PRES, ACORD + "?f=confirmat", DESKTOP, {"action": _dovada_semnatura}),
    ("presedinte-registre", PRES, REGISTRE, DESKTOP, {}),
    ("presedinte-carte-imobil", PRES, "/registre/cartea-de-imobil/", DESKTOP, {}),
    ("presedinte-mesaje", PRES, "/mesaje/", DESKTOP, {}),
    ("presedinte-jurnal", PRES, JURNAL, DESKTOP, {}),
    ("presedinte-asistent-setari", PRES, "/asistent/setari/", DESKTOP, {"fara_demo": True}),
    ("presedinte-asistent-sedinta", PRES, "/asistent/nou/sedinta/", DESKTOP, {"action": _asistent_exemplu}),
    ("presedinte-asistent-pv", PRES, "/asistent/nou/pv/", DESKTOP, {"action": _asistent_exemplu}),
    ("presedinte-asistent-date", PRES, "/asistent/nou/date/", DESKTOP, {"action": _asistent_exemplu}),
    ("presedinte-asistent-lista", PRES, "/asistent/import/", DESKTOP, {"action": _asistent_exemplu}),
    # Last, because the window then stays open on the next pages
    ("presedinte-asistent", PRES, "/", DESKTOP, {"action": _asistent_discutie}),   # replaced by the next step's picture
    ("presedinte-asistent", PRES, "/", DESKTOP, {"fara_demo": True, "action": _asistent_fereastra}),
    # Executive committee member (desktop)
    ("comitet-tablou", COM, "/", DESKTOP, {}),
    ("comitet-sedinta", COM, "/sedinte/5/", DESKTOP, {}),
    ("comitet-participanti", COM, AG_CONVOCATA + "?tab=participanti", DESKTOP, {}),
    # Auditor (desktop)
    ("cenzor-tablou", CENZ, "/", DESKTOP, {}),
    ("cenzor-pv", CENZ, CE_INCHEIATA + "?tab=pv", DESKTOP, {}),
    ("cenzor-vot", CENZ, AG_IN_CURS + "vot/15/", DESKTOP, {}),
    ("cenzor-registre", CENZ, REGISTRE, DESKTOP, {}),
    ("cenzor-jurnal", CENZ, JURNAL, DESKTOP, {}),
]


def _salveaza(png: bytes, tinta: Path, latime: int):
    """Store the screenshot at about 200 dpi of its printed size, to keep the repository small."""
    im = Image.open(io.BytesIO(png)).convert("RGB")
    im = im.resize((latime, round(im.height * latime / im.width)), Image.LANCZOS)
    im.save(tinta, "JPEG", quality=85, optimize=True)


def _autentifica(p, base: str, rol: str):
    p.goto(base + "/autentificare/")
    p.fill("#id_username", f"{rol}@demo.asocio.ro")
    p.fill("#id_password", PAROLA)
    p.click("form button.btn-primary")
    p.wait_for_load_state()


def _deruleaza(p, text: str, mobil: bool):
    """Scroll so that `text` sits at the top of the view, below the sticky mobile header."""
    el = p.locator("main").get_by_text(text, exact=False).first
    y = el.evaluate("e => e.getBoundingClientRect().top + window.scrollY")
    p.evaluate("(y) => window.scrollTo(0, y)", max(0, y - (90 if mobil else 24)))


def _cadru(p, base: str, nume: str, cale: str, vp: dict, opt: dict):
    p.goto(base + cale)
    p.wait_for_load_state("networkidle")
    p.add_style_tag(content=ASCUNDE)
    if opt.get("action"):
        opt["action"](p)
    if opt.get("scroll"):
        _deruleaza(p, opt["scroll"], vp is MOBIL)
    p.wait_for_timeout(150)
    _salveaza(p.screenshot(type="png"), OUT / f"{nume}.jpg", 520 if vp is MOBIL else 1400)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")  # NOSONAR - local dev server
    ap.add_argument("--only", default="", help="comma-separated file names")
    ap.add_argument("--fara-demo", action="store_true", help="only the pictures that need an instance without ASOCIO_DEMO")
    a = ap.parse_args()
    only = {x for x in a.only.split(",") if x}
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None,
                                     env={**os.environ, "LANGUAGE": "ro"})  # Romanian date and time fields
        sesiuni = {}
        for nume, rol, cale, vp, opt in CADRE:
            if (only and nume not in only) or bool(opt.get("fara_demo")) != a.fara_demo:
                continue
            cheie = (rol, vp["width"])
            if cheie not in sesiuni:
                ctx = browser.new_context(viewport=vp, device_scale_factor=2 if vp is MOBIL else 1.5, locale="ro-RO")
                sesiuni[cheie] = ctx.new_page()
                if rol:
                    _autentifica(sesiuni[cheie], a.base, rol)
            _cadru(sesiuni[cheie], a.base, nume, cale, vp, opt)
            print(nume)
        browser.close()

if __name__ == "__main__":
    main()
