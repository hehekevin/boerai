#!/usr/bin/env python3
"""Self-test for the export-and-preflight Skill.

Runs export_artwork.py over several requirement variants (TIFF/PDF/EPS,
RGB/CMYK/gray, different DPI/size limits), then asserts that:
  * the exported file really exists and is readable,
  * the measured values in preflight.json match an independent re-read,
  * colour-space conversion really happened (CMYK / gray),
  * fonts are really embedded in PDF,
  * a deliberately non-compliant case is reported as FAIL (not passed off).

Everything is computed on synthetic demo data, not on the formal test cases.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EXPORT = os.path.join(HERE, "export_artwork.py")
FIG = os.path.join(HERE, "examples", "make_figure_demo.py")

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append((name, detail))
    print(f"  [{'ok' if cond else 'FAIL'}] {name}" + (f" -- {detail}" if detail and not cond else ""))


def run_case(req, workdir):
    outdir = os.path.join(workdir, req["file_name"])
    os.makedirs(outdir, exist_ok=True)
    req_path = os.path.join(workdir, "req.json")
    json.dump(req, open(req_path, "w"))
    proc = subprocess.run([sys.executable, EXPORT, req_path, FIG, outdir],
                          capture_output=True, text=True)
    pf = os.path.join(outdir, "preflight.json")
    if not os.path.exists(pf):
        return outdir, None, proc
    return outdir, json.load(open(pf)), proc


def main():
    tmp = tempfile.mkdtemp(prefix="export-selftest-")
    fig_src = FIG

    # 1. TIFF RGB 600 dpi LZW -------------------------------------------------
    req = {"file_name": "t_rgb", "format": "tiff", "width_mm": 85, "height_mm": 66,
           "dpi": 600, "color_mode": "RGB", "compression": "lzw"}
    outdir, pf, _ = run_case(req, tmp)
    art = os.path.join(outdir, "t_rgb.tif")
    check("tiff rgb exported", os.path.exists(art))
    check("tiff rgb all_pass", pf and pf["all_pass"], json.dumps(pf and pf["uncertain_checks"]))
    if os.path.exists(art):
        from PIL import Image
        im = Image.open(art)
        check("tiff really RGB", im.mode == "RGB", im.mode)
        check("tiff dpi really 600", abs(float(im.info["dpi"][0]) - 600) < 1, str(im.info.get("dpi")))
        check("tiff compression lzw", im.info.get("compression") == "tiff_lzw")
        wmm = im.size[0] / float(im.info["dpi"][0]) * 25.4
        check("tiff width ~85mm", abs(wmm - 85) < 0.6, f"{wmm:.2f}")
        # independent re-read matches preflight measured dpi
        meas = {c["name"]: c["measured"] for c in pf["checks"]}
        check("preflight dpi matches file", abs(float(meas.get("dpi", 0)) - float(im.info["dpi"][0])) < 1)

    # 2. TIFF CMYK ------------------------------------------------------------
    req = {"file_name": "t_cmyk", "format": "tiff", "width_mm": 85, "height_mm": 66,
           "dpi": 300, "color_mode": "CMYK", "compression": "lzw"}
    outdir, pf, _ = run_case(req, tmp)
    art = os.path.join(outdir, "t_cmyk.tif")
    check("tiff cmyk all_pass", pf and pf["all_pass"])
    if os.path.exists(art):
        from PIL import Image
        check("tiff really CMYK", Image.open(art).mode == "CMYK", Image.open(art).mode)

    # 3. TIFF gray ------------------------------------------------------------
    req = {"file_name": "t_gray", "format": "tiff", "width_mm": 85, "height_mm": 66,
           "dpi": 300, "color_mode": "grayscale", "compression": "lzw"}
    outdir, pf, _ = run_case(req, tmp)
    art = os.path.join(outdir, "t_gray.tif")
    if os.path.exists(art):
        from PIL import Image
        check("tiff really gray", Image.open(art).mode == "L", Image.open(art).mode)

    # 4. PDF with embedded fonts ---------------------------------------------
    req = {"file_name": "p_rgb", "format": "pdf", "width_mm": 85, "height_mm": 66,
           "embed_fonts": True, "color_mode": "RGB"}
    outdir, pf, _ = run_case(req, tmp)
    art = os.path.join(outdir, "p_rgb.pdf")
    check("pdf exported", os.path.exists(art))
    check("pdf all_pass", pf and pf["all_pass"], json.dumps(pf and [c for c in pf["checks"] if c["pass"] is not True]))
    if os.path.exists(art) and shutil_which("pdffonts"):
        out = subprocess.run(["pdffonts", art], capture_output=True, text=True).stdout
        check("pdf fonts embedded", "yes" in out.lower(), out.splitlines()[-1] if out else "")

    # 5. PDF CMYK via ghostscript --------------------------------------------
    req = {"file_name": "p_cmyk", "format": "pdf", "width_mm": 85, "height_mm": 66,
           "embed_fonts": True, "color_mode": "CMYK"}
    outdir, pf, _ = run_case(req, tmp)
    art = os.path.join(outdir, "p_cmyk.pdf")
    if os.path.exists(art):
        from pypdf import PdfReader
        import re
        data = PdfReader(art).pages[0].get_contents().get_data()
        check("pdf really CMYK", bool(re.search(rb"(?<![A-Za-z])[kK](?![A-Za-z])", data)))

    # 6. EPS ------------------------------------------------------------------
    req = {"file_name": "e_rgb", "format": "eps", "width_mm": 85, "height_mm": 66}
    outdir, pf, _ = run_case(req, tmp)
    art = os.path.join(outdir, "e_rgb.eps")
    check("eps exported", os.path.exists(art))
    check("eps all_pass", pf and pf["all_pass"], json.dumps(pf and [c for c in pf["checks"] if c["pass"] is not True]))
    if os.path.exists(art):
        head = open(art, encoding="latin-1").read(2000)
        check("eps has boundingbox", "%%BoundingBox" in head)

    # 7. deliberately non-compliant: file-size cap too small ------------------
    req = {"file_name": "t_big", "format": "tiff", "width_mm": 85, "height_mm": 66,
           "dpi": 600, "color_mode": "RGB", "compression": "lzw", "max_file_size_kb": 30}
    outdir, pf, _ = run_case(req, tmp)
    size_fail = pf and any(c["name"] == "max_file_size_bytes" and c["pass"] is False for c in pf["checks"])
    check("oversize file is flagged FAIL", size_fail)
    check("oversize all_pass is False", pf and pf["all_pass"] is False)

    # 8. deliberately clipped figure -----------------------------------------
    clip_script = os.path.join(tmp, "make_clipped.py")
    with open(clip_script, "w") as fh:
        fh.write("import matplotlib; matplotlib.use('Agg')\n"
                 "import matplotlib.pyplot as plt\n"
                 "def make_figure():\n"
                 "    fig, ax = plt.subplots(figsize=(3.35,2.6))\n"
                 "    ax.bar([0,1],[1.0,0.5])\n"
                 "    ax.text(1.25,1.05,'long annotation text placed clearly off the canvas',"
                 "transform=ax.transAxes,clip_on=False,fontsize=10)\n"
                 "    return fig\n")
    req = {"file_name": "p_clip", "format": "pdf", "width_mm": 85, "height_mm": 66}
    outdir = os.path.join(tmp, "clip")
    os.makedirs(outdir, exist_ok=True)
    req_path = os.path.join(tmp, "req_clip.json")
    json.dump(req, open(req_path, "w"))
    subprocess.run([sys.executable, EXPORT, req_path, clip_script, outdir], capture_output=True, text=True)
    pf = json.load(open(os.path.join(outdir, "preflight.json")))
    clip_fail = any(c["name"] == "no_clipped_text" and c["pass"] is False for c in pf["checks"])
    check("clipped text is flagged FAIL", clip_fail)

    print()
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        for name, detail in FAIL:
            print("  FAILED:", name, detail)
    return 1 if FAIL else 0


def shutil_which(cmd):
    import shutil
    return shutil.which(cmd)


if __name__ == "__main__":
    sys.exit(main())
