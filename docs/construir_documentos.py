"""Genera los entregables PDF a partir de las fuentes Markdown de docs/fuentes.

Markdown -> HTML (python-markdown + CSS de impresión) -> PDF (Chrome sin interfaz).

Uso (desde la raíz del repositorio):
    .venv/bin/python docs/construir_documentos.py
"""

import shutil
import subprocess
import sys
from pathlib import Path

import markdown

DOCS = Path(__file__).resolve().parent
FUENTES = DOCS / "fuentes"
SALIDA = DOCS / "entregables"
CHROME = shutil.which("google-chrome") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

CSS = """
@page { size: Letter; margin: 18mm 16mm 18mm 16mm; }
* { box-sizing: border-box; }
body { font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; font-size: 10.4pt; line-height: 1.48;
       color: #1f2937; margin: 0; }
h1 { font-size: 20pt; color: #0f172a; border-bottom: 3px solid #1e3a8a; padding-bottom: 6px; margin: 0 0 12px;
     page-break-before: always; }
h1:first-of-type { page-break-before: avoid; }
h2 { font-size: 14pt; color: #1e3a8a; margin: 20px 0 8px; page-break-after: avoid; }
h3 { font-size: 11.5pt; color: #0f172a; margin: 14px 0 6px; page-break-after: avoid; }
p, li { orphans: 3; widows: 3; }
ul, ol { padding-left: 20px; margin: 6px 0 10px; }
li { margin: 2px 0; }
a { color: #1d4ed8; text-decoration: none; }
code { font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 8.8pt; background: #f1f5f9;
       padding: 1px 4px; border-radius: 3px; }
pre { background: #0f172a; color: #e2e8f0; padding: 10px 12px; border-radius: 6px; font-size: 8.4pt;
      line-height: 1.4; overflow: hidden; white-space: pre-wrap; page-break-inside: avoid; }
pre code { background: none; color: inherit; padding: 0; font-size: inherit; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 14px; font-size: 9.2pt; page-break-inside: avoid; }
th { background: #1e3a8a; color: #fff; text-align: left; padding: 5px 7px; font-weight: 600; }
td { border-bottom: 1px solid #e2e8f0; padding: 4px 7px; vertical-align: top; }
tr:nth-child(even) td { background: #f8fafc; }
img { max-width: 100%; display: block; margin: 8px auto; page-break-inside: avoid; }
figure { margin: 10px 0 14px; page-break-inside: avoid; }
figcaption { font-size: 8.8pt; color: #64748b; text-align: center; margin-top: 2px; }
blockquote { border-left: 4px solid #1e3a8a; background: #eff6ff; margin: 10px 0; padding: 8px 12px; }
blockquote p { margin: 2px 0; }
.portada { height: 240mm; display: flex; flex-direction: column; justify-content: center; page-break-after: always; }
.portada .curso { color: #1e3a8a; font-weight: 700; letter-spacing: .06em; text-transform: uppercase;
                  font-size: 10pt; }
.portada h1 { border: none; font-size: 30pt; line-height: 1.15; margin: 10px 0 8px; page-break-before: avoid; }
.portada .sub { font-size: 14pt; color: #475569; margin-bottom: 40px; }
.portada table { width: 70%; font-size: 10.5pt; }
.portada td { border: none; background: none !important; padding: 3px 0; }
.portada td:first-child { color: #64748b; width: 32%; }
.kpis { display: flex; gap: 10px; margin: 10px 0 16px; page-break-inside: avoid; }
.kpi { flex: 1; border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px; }
.kpi b { display: block; font-size: 17pt; color: #1e3a8a; }
.kpi span { font-size: 8.8pt; color: #475569; }
.nota { font-size: 9pt; color: #475569; }
.dos { display: flex; gap: 12px; }
.dos > * { flex: 1; }
.toc ul { list-style: none; padding-left: 0; }
.toc ul ul { padding-left: 16px; }
.toc a { color: #1f2937; }
"""


def construir(fuente: Path):
    texto = fuente.read_text(encoding="utf-8")
    if "{{GIT_LOG}}" in texto:
        historial = subprocess.run(
            ["git", "log", "--format=%h %ad %s", "--date=short", "-25"],
            cwd=DOCS.parent,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        texto = texto.replace("{{GIT_LOG}}", historial)
    cuerpo = markdown.markdown(
        texto,
        extensions=["tables", "fenced_code", "toc", "attr_list", "md_in_html", "sane_lists"],
        extension_configs={"toc": {"toc_depth": "1-2", "title": ""}},
    )
    titulo = fuente.stem.replace("_", " ")
    html = (
        f"<!doctype html><html lang='es'><head><meta charset='utf-8'><title>{titulo}</title>"
        f"<style>{CSS}</style></head><body>{cuerpo}</body></html>"
    )
    ruta_html = FUENTES / f".{fuente.stem}.html"
    ruta_html.write_text(html, encoding="utf-8")
    SALIDA.mkdir(exist_ok=True)
    pdf = SALIDA / f"{fuente.stem}.pdf"
    subprocess.run(
        [
            CHROME,
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            "--allow-file-access-from-files",
            f"--print-to-pdf={pdf}",
            ruta_html.as_uri(),
        ],
        check=True,
        capture_output=True,
    )
    ruta_html.unlink()
    print(f"{pdf.relative_to(DOCS.parent)}  ({pdf.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    objetivos = [FUENTES / f"{nombre}.md" for nombre in sys.argv[1:]] or sorted(FUENTES.glob("[0-9]*.md"))
    for archivo in objetivos:
        construir(archivo)
