"""print_pdf.py - prints build/report.html to PDF with headless Chrome.

The page is served over HTTP (fonts do not load reliably from file:// in headless Chrome):
    python -m http.server 8766          (run in the folder that contains tdoa-uav-localization/)
    python print_pdf.py [--url http://localhost:8766/tdoa-uav-localization/report/build/report.html]
"""
import argparse
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:8766/tdoa-uav-localization/report/build/report.html")
ap.add_argument("--out", default=str(HERE / "UAV_TDOA_Localization_Report.pdf"))
ap.add_argument("--pages", default="", help="folder to write PNG previews of each page")
a = ap.parse_args()
subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--run-all-compositor-stages-before-draw",
                "--virtual-time-budget=20000", f"--print-to-pdf={a.out}", a.url], check=True, capture_output=True)
import fitz  # PyMuPDF
doc = fitz.open(a.out)
fonts = sorted({f[3] for p in doc for f in p.get_fonts()})
print(f"{a.out}: {doc.page_count} pages")
print("fonts:", ", ".join(fonts))
if a.pages:
    Path(a.pages).mkdir(parents=True, exist_ok=True)
    for i, p in enumerate(doc):
        p.get_pixmap(dpi=80).save(str(Path(a.pages) / f"p{i + 1:02d}.png"))
