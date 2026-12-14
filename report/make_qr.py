"""make_qr.py - verify the live demonstration URL, then generate the QR code for the report.

Usage:  python make_qr.py https://<your-deployment>.vercel.app

Nothing is written unless the URL answers HTTP 200 and serves this project's page.
The generated PNG is decoded again (OpenCV) to prove the code points to exactly that URL.
"""
import sys
import urllib.request
from pathlib import Path

import segno

HERE = Path(__file__).resolve().parent
url = sys.argv[1].rstrip("/") + "/"
with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "report-build"}), timeout=30) as r:
    body = r.read().decode("utf-8", "replace")
    if r.status != 200 or "UAV Localization Using TDOA from Satellite Signals" not in body:
        sys.exit(f"{url} did not serve the demonstration (status {r.status}); QR code not generated")
print(f"verified {url} (HTTP 200, page title found)")

assets = HERE / "assets"
assets.mkdir(exist_ok=True)
qr = segno.make(url, error="m")
qr.save(assets / "qr_live_demo.svg", scale=4, border=2, dark="#16202c")
qr.save(assets / "qr_live_demo.png", scale=12, border=3, dark="#16202c")

try:
    import cv2
    data, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.imread(str(assets / "qr_live_demo.png")))
    if data != url:
        sys.exit(f"decoded QR '{data}' does not match {url}")
    print("decoded QR matches the URL")
except ImportError:
    print("OpenCV not installed: decode check skipped")

(HERE / "deploy_url.txt").write_text(url)
print("wrote deploy_url.txt; rebuild the report with build_report.py and print_pdf.py")
