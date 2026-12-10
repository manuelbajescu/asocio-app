"""Build the user guides (PDF) from the Markdown sources in docs/guides/ro/.

    pip install -r docs/guides/tools/requirements.txt
    python docs/guides/tools/build.py            # all guides
    python docs/guides/tools/build.py proprietar # one guide

The PDFs are written to app/core/static/core/ghiduri/, so every instance
serves the guides that match its version (see the "Ghid de utilizare" page
in the app). Set CHROMIUM_PATH if Playwright should use a specific
Chromium binary.

Source syntax, on top of Markdown:
- a first block of "key: value" lines (titlu, rol, descriere) ends at the first blank line;
- `{{> comun/fisier.md}}` includes a shared section;
- `![Caption](img/x.jpg){.mobil}` shows a phone screenshot, narrower;
- `<div class="pereche" markdown>...</div>` puts two phone screenshots side by side;
- `!!! sfat "Title"`, `!!! atentie "Title"` and `!!! nota "Title"` make callout boxes.
"""
import base64
import io
import os
import re
import sys
from datetime import date
from pathlib import Path

import markdown
from PIL import Image
from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter

AICI = Path(__file__).resolve().parent
GHIDURI = AICI.parent
SURSE = GHIDURI / "ro"
REPO = GHIDURI.parent.parent
STATIC = REPO / "app" / "core" / "static" / "core"
IESIRE = STATIC / "ghiduri"
ORDINE = ["presedinte", "comitet", "cenzor", "proprietar"]
LUNI = ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august", "septembrie",
        "octombrie", "noiembrie", "decembrie"]


def _data_uri(cale: Path, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(cale.read_bytes()).decode()


def _font_face() -> str:
    fonturi = STATIC / "fonts"
    css = []
    for familie, fisier in (("Inter", "inter"), ("Manrope", "manrope")):
        for subset in ("latin", "latin-ext"):
            f = fonturi / f"{fisier}-{subset}-wght-normal.woff2"
            css.append(f"@font-face{{font-family:'{familie}';font-weight:100 900;font-style:normal;"
                       f"src:url('{_data_uri(f, 'font/woff2')}') format('woff2');}}")
    return "\n".join(css)


def citeste(nume: str) -> tuple[dict, str]:
    text = (SURSE / f"{nume}.md").read_text(encoding="utf-8")
    meta_bloc, _, corp = text.partition("\n\n")
    meta = {}
    for linie in meta_bloc.splitlines():
        cheie, _, valoare = linie.partition(":")
        meta[cheie.strip()] = valoare.strip()

    def include(m):
        return (SURSE / m.group(1)).read_text(encoding="utf-8")

    for _ in range(3):  # shared sections may include others
        corp = re.sub(r"\{\{>\s*([\w/.-]+)\s*\}\}", include, corp)
    return meta, corp


def html_ghid(nume: str) -> tuple[dict, str, str]:
    meta, corp = citeste(nume)
    md = markdown.Markdown(
        extensions=["attr_list", "md_in_html", "admonition", "tables", "toc", "sane_lists"],
        extension_configs={"toc": {"toc_depth": "2", "slugify": _slug}},
    )
    continut = md.convert(corp)
    # Inline the screenshots, so the HTML is self-contained.
    continut = re.sub(r'src="(img/[^"]+)"', lambda m: f'src="{_imagine(GHIDURI / m.group(1))}"', continut)
    # A captioned figure for every screenshot.
    continut = re.sub(
        r'<p>\s*(<img [^>]*alt="([^"]*)"[^>]*>)\s*</p>',
        lambda m: f'<figure class="{_clasa(m.group(1))}">{m.group(1)}<figcaption>{m.group(2)}</figcaption></figure>',
        continut,
    )
    return meta, md.toc, continut


def _imagine(cale: Path) -> str:
    """The screenshot as a data URI, scaled down to about 200 dpi at its printed size."""
    im = Image.open(cale)
    latime = 520 if im.width < 1000 else 1400  # phone screenshots print narrower
    if im.width > latime:
        im = im.resize((latime, round(im.height * latime / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=85, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _clasa(img: str) -> str:
    m = re.search(r'class="([^"]*)"', img)
    return m.group(1) if m else "ecran"


def _slug(text, sep):
    text = text.lower()
    for a, b in (("ă", "a"), ("â", "a"), ("î", "i"), ("ș", "s"), ("ş", "s"), ("ț", "t"), ("ţ", "t")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]+", sep, text).strip(sep)


def _data_ro() -> str:
    azi = date.today()
    return f"{LUNI[azi.month - 1]} {azi.year}"


def pagina_coperta(meta: dict) -> str:
    logo = _data_uri(STATIC / "brand" / "asocio-logo-on-navy.svg", "image/svg+xml")
    return f"""<!doctype html><html lang="ro"><head><meta charset="utf-8"><style>{_font_face()}
    @page {{ size: A4; margin: 0; }}
    html, body {{ margin: 0; }}
    .coperta {{ width: 210mm; height: 297mm; box-sizing: border-box; background: #101E35; color: #fff;
      font-family: Inter, sans-serif; padding: 26mm 22mm; display: flex; flex-direction: column; position: relative; overflow: hidden; }}
    .coperta img {{ width: 62mm; }}
    .eticheta {{ margin-top: 70mm; text-transform: uppercase; letter-spacing: .14em; font-size: 10.5pt; color: #32C5D2; font-weight: 600; }}
    h1 {{ font-family: Manrope, sans-serif; font-weight: 800; font-size: 40pt; line-height: 1.08; margin: 6mm 0 0; }}
    .desc {{ font-size: 13pt; line-height: 1.55; color: #C9D3E3; margin-top: 9mm; max-width: 140mm; }}
    .jos {{ margin-top: auto; display: flex; justify-content: space-between; align-items: flex-end; font-size: 10pt; color: #9AA9C2; }}
    .jos b {{ color: #fff; font-weight: 600; }}
    .bara {{ position: absolute; right: -30mm; top: 118mm; width: 120mm; height: 120mm; border-radius: 50%;
      border: 14mm solid rgba(50,197,210,.12); }}
    </style></head><body><div class="coperta">
      <div class="bara"></div>
      <img src="{logo}" alt="Asocio">
      <div class="eticheta">Ghid de utilizare</div>
      <h1>{meta['titlu']}</h1>
      <div class="desc">{meta['descriere']}</div>
      <div class="jos"><div><b>Asociația ta. Vocea fiecăruia.</b><br>asocio.ro</div><div>Ediția {_data_ro()}</div></div>
    </div></body></html>"""


CSS_CORP = """
@page { size: A4; margin: 20mm 18mm 20mm 18mm; }
html { font-family: Inter, sans-serif; font-size: 10.5pt; color: #1B2840; line-height: 1.6; }
body { margin: 0; }
h1, h2, h3 { font-family: Manrope, sans-serif; color: #101E35; line-height: 1.25; }
h2 { font-size: 19pt; font-weight: 800; margin: 0 0 4mm; padding-top: 2mm; break-before: page; }
h2::before { content: ""; display: block; width: 14mm; height: 1.6mm; background: #32C5D2; border-radius: 1mm; margin-bottom: 5mm; }
h3 { font-size: 13pt; font-weight: 700; margin: 7mm 0 2mm; break-after: avoid; }
h4 { font-size: 10.5pt; margin: 5mm 0 1mm; break-after: avoid; }
p { margin: 0 0 3mm; }
a { color: #1F8E99; text-decoration: none; }
strong { color: #101E35; }
ul, ol { margin: 0 0 3mm; padding-left: 6mm; }
li { margin: 1mm 0; }
li::marker { color: #1F8E99; font-weight: 700; }
code { font-family: Inter, sans-serif; background: #EAF7F8; color: #0F5E66; border-radius: 1mm; padding: 0 1mm; }
table { width: 100%; border-collapse: collapse; margin: 2mm 0 5mm; font-size: 9.5pt; break-inside: avoid; }
th { text-align: left; background: #101E35; color: #fff; font-weight: 600; padding: 2mm 3mm; }
td { border-bottom: 0.3mm solid #E2E8F0; padding: 2mm 3mm; vertical-align: top; }
tr:nth-child(even) td { background: #F4F7FA; }
figure { margin: 3mm 0 6mm; break-inside: avoid; text-align: center; }
figure img { display: block; margin: 0 auto; border-radius: 2.5mm; border: 0.3mm solid #D5DDE8; box-shadow: 0 1mm 3mm rgba(16,30,53,.10); }
figure.ecran img { width: 100%; }
figure.mobil img { width: 62mm; }
figcaption { font-size: 8.5pt; color: #5B6B84; margin-top: 2mm; }
.pereche { display: flex; gap: 8mm; justify-content: center; break-inside: avoid; }
.pereche figure { margin-top: 0; }
.admonition { border-radius: 2.5mm; padding: 3.5mm 4.5mm; margin: 4mm 0 5mm; break-inside: avoid; background: #EAF7F8; border-left: 1.4mm solid #32C5D2; }
.admonition p { margin: 0 0 1.5mm; }
.admonition p:last-child { margin: 0; }
.admonition-title { font-family: Manrope, sans-serif; font-weight: 800; color: #101E35; }
.admonition.atentie { background: #FFF5E6; border-left-color: #E0912F; }
.admonition.nota { background: #F4F7FA; border-left-color: #101E35; }
.admonition.sfat { background: #E8F6F0; border-left-color: #20A779; }
.cuprins h2 { break-before: avoid; }
.cuprins ul { list-style: none; padding: 0; margin: 0; }
.cuprins li { margin: 0; border-bottom: 0.3mm solid #E2E8F0; }
.cuprins a { display: block; padding: 2.6mm 0; color: #101E35; font-weight: 600; font-size: 11pt; }
.cuprins > div > ul > li > ul { display: none; }
.intro { font-size: 11.5pt; color: #2D3B55; }
"""


def pagina_corp(meta: dict, toc: str, continut: str) -> str:
    return f"""<!doctype html><html lang="ro"><head><meta charset="utf-8"><title>{meta['titlu']}</title>
    <style>{_font_face()}{CSS_CORP}</style></head><body>
    <section class="cuprins"><h2>Cuprins</h2>{toc}</section>
    {continut}
    </body></html>"""


def subsol(meta: dict) -> str:
    return f"""<div style="font-family: Inter, sans-serif; font-size: 7.5pt; color: #7A889E; width: 100%;
      padding: 0 18mm; display: flex; justify-content: space-between;">
      <span><b style="color:#101E35">Asocio</b> · {meta['titlu']}</span>
      <span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>"""


def construieste(browser, nume: str) -> Path:
    meta, toc, continut = html_ghid(nume)
    page = browser.new_page()
    page.set_content(pagina_coperta(meta), wait_until="load")
    coperta = page.pdf(format="A4", print_background=True, prefer_css_page_size=True)
    page.set_content(pagina_corp(meta, toc, continut), wait_until="load")
    corp = page.pdf(
        format="A4", print_background=True, prefer_css_page_size=True, display_header_footer=True,
        header_template="<div></div>", footer_template=subsol(meta),
    )
    page.close()
    scriitor = PdfWriter()
    for bucata in (coperta, corp):
        scriitor.append(PdfReader(io.BytesIO(bucata)))
    scriitor.add_metadata({"/Title": f"Asocio · {meta['titlu']}", "/Author": "Asocio",
                           "/Subject": "Ghid de utilizare"})
    IESIRE.mkdir(parents=True, exist_ok=True)
    tinta = IESIRE / f"ghid-{nume}.pdf"
    with open(tinta, "wb") as f:
        scriitor.write(f)
    return tinta


def main():
    alese = sys.argv[1:] or ORDINE
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        for nume in alese:
            tinta = construieste(browser, nume)
            print(f"{tinta.relative_to(REPO)}  ({tinta.stat().st_size // 1024} KB)")
        browser.close()


if __name__ == "__main__":
    main()
