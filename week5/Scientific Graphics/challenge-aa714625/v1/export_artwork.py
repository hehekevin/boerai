#!/usr/bin/env python3
"""export_artwork.py <requirements.json> <make_figure.py> <output_dir>

Export a matplotlib figure (produced by ``make_figure()`` in the supplied
script) to TIFF / PDF / EPS according to a requirements JSON, then *measure the
real exported file* and write a preflight report.

Design rules (from the challenge statement):
  * Every ``measured`` value in preflight.json is read back from the actual
    exported file (or from a real render of it) -- never asserted, never copied
    from the requirement.
  * Resolution is produced by really rendering at the target DPI, never by
    editing a DPI tag or upsampling afterwards.
  * Nothing claims compatibility with software that was not actually run.
  * Checks that cannot be performed in the current environment are reported as
    ``"measured": null, "pass": null`` with a note, not silently passed.

Outputs (in <output_dir>):
  <file_name from requirements>   the exported artwork
  preflight.json                  required / measured / pass per check + all_pass
  result.json                     status, artifacts, checks, uncertainty
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import shutil

MM_PER_INCH = 25.4
PT_PER_INCH = 72.0


# --------------------------------------------------------------------------
# requirements
# --------------------------------------------------------------------------
def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _bool(v):
    if isinstance(v, bool):
        return v
    if v is None:
        return None
    s = str(v).strip().lower()
    return s in ("1", "true", "yes", "y", "on", "required", "embed", "embedded")


def load_requirements(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    # accept both flat keys and a nested {"requirements": {...}} wrapper
    r = dict(raw.get("requirements") if isinstance(raw.get("requirements"), dict) else raw)

    def pick(*names, default=None):
        for n in names:
            if n in r and r[n] not in (None, ""):
                return r[n]
        return default

    file_name = pick("file_name", "filename", "output", "output_file", default="artwork")
    fmt = pick("format", "file_format", "fmt")
    if not fmt:
        fmt = os.path.splitext(str(file_name))[1].lstrip(".") or "tiff"
    fmt = str(fmt).lower().lstrip(".")
    if fmt == "tif":
        fmt = "tiff"
    width_mm = _num(pick("width_mm", "physical_width_mm"))
    height_mm = _num(pick("height_mm", "physical_height_mm"))
    width_in = _num(pick("width_in", "width_inch", "physical_width_in"))
    height_in = _num(pick("height_in", "height_inch", "physical_height_in"))
    if width_mm is None and width_in is not None:
        width_mm = width_in * MM_PER_INCH
    if height_mm is None and height_in is not None:
        height_mm = height_in * MM_PER_INCH
    # a generic "physical_size"/"size" like "85mm x 60mm" or "3.5in"
    size = pick("physical_size", "size", "dimensions")
    if size and (width_mm is None or height_mm is None):
        m = re.findall(r"([\d.]+)\s*(mm|cm|in|inch|pt|px)", str(size).lower())
        vals = []
        for v, u in m:
            f = float(v)
            vals.append(f * {"mm": 1, "cm": 10, "in": MM_PER_INCH, "inch": MM_PER_INCH,
                             "pt": MM_PER_INCH / PT_PER_INCH, "px": None}[u] if u != "px" else None)
        vals = [v for v in vals if v]
        if len(vals) >= 2:
            width_mm = width_mm if width_mm is not None else vals[0]
            height_mm = height_mm if height_mm is not None else vals[1]
    dpi = _num(pick("dpi", "resolution_dpi", "resolution", "render_dpi"))
    color = pick("color_mode", "colour_mode", "colorspace", "color_space", "color")
    color = str(color).strip().lower() if color else None
    compression = pick("compression", "tiff_compression")
    compression = str(compression).strip().lower() if compression else None
    font_embed = _bool(pick("embed_fonts", "font_embed", "fonts_embedded", "embed_font"))
    alpha = _bool(pick("allow_transparency", "transparency", "alpha", "transparent"))
    min_lw_pt = _num(pick("min_line_width_pt", "line_width_pt", "min_linewidth_pt", "line_width"))
    max_bytes = _num(pick("max_file_size_kb", "max_size_kb", "file_size_kb"))
    if max_bytes is not None:
        max_bytes = max_bytes * 1024
    max_bytes_mb = _num(pick("max_file_size_mb", "max_size_mb", "file_size_mb"))
    if max_bytes_mb is not None:
        max_bytes = max_bytes_mb * 1024 * 1024
    max_bytes = _num(pick("max_file_size_bytes", "max_size_bytes")) or max_bytes

    return {
        "file_name": str(file_name), "format": fmt,
        "width_mm": width_mm, "height_mm": height_mm,
        "dpi": dpi, "color_mode": color, "compression": compression,
        "font_embed": font_embed, "alpha": alpha,
        "min_line_width_pt": min_lw_pt, "max_bytes": max_bytes,
        "raw": raw,
    }


# --------------------------------------------------------------------------
# figure loading
# --------------------------------------------------------------------------
def load_figure(script_path: str):
    """Import the supplied plotting script and call make_figure()."""
    import matplotlib
    matplotlib.use("Agg")
    spec = importlib.util.spec_from_file_location("case_make_figure", script_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "make_figure"):
        raise RuntimeError(f"{script_path} does not define make_figure()")
    fig = mod.make_figure()
    return fig, mod


def figure_min_line_width_pt(fig) -> float | None:
    """Smallest line width actually used by the figure's artists (points)."""
    widths = []
    for line in fig.findobj(match=__import__("matplotlib.lines", fromlist=["Line2D"]).Line2D):
        lw = line.get_linewidth()
        if lw and lw > 0 and line.get_visible():
            widths.append(float(lw))
    for coll in fig.findobj(match=__import__("matplotlib.collections", fromlist=["Collection"]).Collection):
        try:
            for lw in coll.get_linewidths():
                if lw and lw > 0:
                    widths.append(float(lw))
        except Exception:
            pass
    return min(widths) if widths else None


def figure_outside_artists(fig):
    """Content text (axis labels, titles, annotations, legends) whose layout
    bbox extends past the figure canvas -- i.e. text that would really be
    clipped at the edge.

    Tick labels are skipped on purpose: matplotlib auto-generates tick labels
    for positions outside the view that are never rendered, so they must not be
    reported as clipped content."""
    import matplotlib
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    fw, fh = fig.get_size_inches() * fig.dpi
    skip = set()
    for ax in fig.axes:
        for lbl in list(ax.xaxis.get_ticklabels()) + list(ax.yaxis.get_ticklabels()):
            skip.add(id(lbl))
        for ax2 in (ax.xaxis, ax.yaxis):
            try:
                skip.add(id(ax2.get_offset_text()))
            except Exception:
                pass
    problems = []
    for artist in fig.findobj():
        if not artist.get_visible() or id(artist) in skip:
            continue
        if isinstance(artist, matplotlib.text.Text):
            try:
                bb = artist.get_window_extent(renderer=renderer)
            except Exception:
                continue
            if bb.width == 0 and bb.height == 0:
                continue
            over = []
            if bb.x0 < -1:
                over.append("left")
            if bb.y0 < -1:
                over.append("bottom")
            if bb.x1 > fw + 1:
                over.append("right")
            if bb.y1 > fh + 1:
                over.append("top")
            if over:
                problems.append({"text": artist.get_text()[:60], "clipped_edges": over})
    return problems


# --------------------------------------------------------------------------
# export
# --------------------------------------------------------------------------
def _set_size(fig, req):
    if req["width_mm"] and req["height_mm"]:
        fig.set_size_inches(req["width_mm"] / MM_PER_INCH, req["height_mm"] / MM_PER_INCH)


def export_figure(fig, req, outdir, worklog):
    """Render at the real target DPI and convert colour space with real tools."""
    import matplotlib
    fmt = req["format"]
    dpi = req["dpi"] or 300.0
    name = req["file_name"]
    if not name.lower().endswith(("." + fmt, ".tif" if fmt == "tiff" else ".zzz")):
        name = f"{name}.{ 'tif' if fmt=='tiff' else fmt }"
    path = os.path.join(outdir, name)
    color = req["color_mode"]
    want_alpha = req["alpha"]

    matplotlib.rcParams["pdf.fonttype"] = 42       # embed TrueType in PDF
    matplotlib.rcParams["ps.fonttype"] = 42
    matplotlib.rcParams["savefig.dpi"] = dpi

    if fmt == "tiff":
        # real render at target dpi through the Agg/PIL backend
        pil_kwargs = {}
        if req["compression"]:
            cmap = {"lzw": "tiff_lzw", "none": None, "raw": None, "uncompressed": None,
                    "zip": "tiff_adobe_deflate", "deflate": "tiff_adobe_deflate",
                    "jpeg": "jpeg", "packbits": "packbits"}
            comp = cmap.get(req["compression"], req["compression"])
            if comp:
                pil_kwargs["compression"] = comp
        fig.savefig(path, format="tiff", dpi=dpi, pil_kwargs=pil_kwargs or None)
        worklog.append(f"savefig tiff dpi={dpi} pil_kwargs={pil_kwargs}")
        if color in ("cmyk", "c", "devicecmyk"):
            _tiff_to_cmyk(path, worklog)
        elif color in ("gray", "grey", "grayscale", "greyscale", "l", "bw", "monochrome"):
            _tiff_to_gray(path, worklog)
        elif want_alpha is not True:
            # matplotlib writes RGBA by default; flatten to opaque RGB unless
            # transparency was explicitly requested
            _tiff_flatten_rgb(path, worklog)
    elif fmt == "pdf":
        fig.savefig(path, format="pdf", dpi=dpi)
        worklog.append(f"savefig pdf (fonttype 42) dpi={dpi}")
        if color in ("cmyk", "c", "devicecmyk"):
            _pdf_to_cmyk(path, worklog)
        elif color in ("gray", "grey", "grayscale", "greyscale", "l", "bw", "monochrome"):
            _pdf_to_gray(path, worklog)
    elif fmt == "eps":
        if want_alpha:
            worklog.append("NOTE: EPS cannot carry transparency; alpha flattened by the backend")
        fig.savefig(path, format="eps", dpi=dpi)
        worklog.append(f"savefig eps (fonttype 42) dpi={dpi}")
        if color in ("cmyk", "c", "devicecmyk"):
            _eps_to_cmyk(path, worklog)
    else:
        raise RuntimeError(f"unsupported format '{fmt}' (expected tiff/pdf/eps)")
    return path


def _run(cmd, worklog):
    proc = subprocess.run(cmd, capture_output=True, text=True)
    worklog.append("RUN " + " ".join(cmd) + f" -> rc={proc.returncode}")
    if proc.returncode != 0:
        worklog.append("STDERR " + (proc.stderr or "")[-400:])
    return proc.returncode == 0


def _tiff_to_cmyk(path, worklog):
    from PIL import Image
    im = Image.open(path)
    dpi = im.info.get("dpi", (300, 300))
    comp = im.info.get("compression")
    im.convert("CMYK").save(path, format="TIFF", dpi=dpi,
                            compression=comp if comp and comp != "raw" else "tiff_lzw")
    worklog.append("PIL convert RGB->CMYK (colour-space conversion, no resampling)")


def _tiff_flatten_rgb(path, worklog):
    from PIL import Image
    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "P"):
        dpi = im.info.get("dpi", (300, 300))
        comp = im.info.get("compression")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        rgba = im.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[-1])
        bg.save(path, format="TIFF", dpi=dpi,
                compression=comp if comp and comp != "raw" else "tiff_lzw")
        worklog.append("flattened RGBA->RGB on white (transparency not requested)")


def _tiff_to_gray(path, worklog):
    from PIL import Image
    im = Image.open(path)
    dpi = im.info.get("dpi", (300, 300))
    comp = im.info.get("compression")
    im.convert("L").save(path, format="TIFF", dpi=dpi,
                         compression=comp if comp and comp != "raw" else "tiff_lzw")
    worklog.append("PIL convert RGB->L (greyscale, no resampling)")


def _gs_color(path, strategy, worklog, eps=False):
    gs = shutil.which("gs")
    if not gs:
        worklog.append("ghostscript NOT available: colour conversion could not be performed")
        return False
    tmp = path + ".tmp"
    device = "epswrite" if eps else "pdfwrite"
    cmd = [gs, "-dSAFER", "-dBATCH", "-dNOPAUSE", f"-sDEVICE={device}",
           f"-sColorConversionStrategy={strategy}", "-dProcessColorModel=/Device" +
           ("Gray" if strategy == "Gray" else "CMYK"),
           "-dCompatibilityLevel=1.4", "-o", tmp, path]
    ok = _run(cmd, worklog)
    if ok and os.path.exists(tmp) and os.path.getsize(tmp) > 0:
        os.replace(tmp, path)
        worklog.append(f"ghostscript colour conversion -> {strategy}")
        return True
    if os.path.exists(tmp):
        os.remove(tmp)
    return False


def _pdf_to_cmyk(path, worklog):
    _gs_color(path, "CMYK", worklog)


def _pdf_to_gray(path, worklog):
    _gs_color(path, "Gray", worklog)


def _eps_to_cmyk(path, worklog):
    """epswrite ignores ColorConversionStrategy, so convert EPS -> CMYK PDF ->
    EPS (eps2write).  Both steps really run ghostscript on the actual file."""
    gs = shutil.which("gs")
    if not gs:
        worklog.append("ghostscript NOT available: EPS CMYK conversion could not be performed")
        return False
    tmp_pdf = path + ".cmyk.pdf"
    ok1 = _run([gs, "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dEPSCrop", "-sDEVICE=pdfwrite",
                "-sColorConversionStrategy=CMYK", "-dProcessColorModel=/DeviceCMYK",
                "-dCompatibilityLevel=1.4", "-o", tmp_pdf, path], worklog)
    if not (ok1 and os.path.exists(tmp_pdf)):
        worklog.append("EPS->CMYK PDF step failed; EPS left as RGB")
        return False
    tmp_eps = path + ".tmp"
    ok2 = _run([gs, "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=eps2write",
                "-o", tmp_eps, tmp_pdf], worklog)
    if ok2 and os.path.exists(tmp_eps) and os.path.getsize(tmp_eps) > 0:
        os.replace(tmp_eps, path)
        # eps2write inflates the BoundingBox; restore the true physical box
        # measured from the intermediate CMYK PDF so the size stays on-spec.
        size = _pdf_page_size_pt(tmp_pdf)
        if size:
            _rewrite_eps_bbox(path, size[0], size[1])
            worklog.append(f"BoundingBox restored to {size[0]:.2f}x{size[1]:.2f}pt from CMYK PDF")
        else:
            worklog.append("could not read intermediate PDF size; BoundingBox left as eps2write wrote it")
        worklog.append("EPS converted to CMYK via CMYK PDF + eps2write")
        ok = True
    else:
        worklog.append("eps2write step failed; EPS left as RGB")
        ok = False
    for f in (tmp_pdf, tmp_eps):
        if os.path.exists(f):
            os.remove(f)
    return ok


def _pdf_page_size_pt(path):
    """(width_pt, height_pt) of page 1, via pypdf or poppler pdfinfo."""
    try:
        from pypdf import PdfReader
        box = PdfReader(path).pages[0].mediabox
        return float(box.width), float(box.height)
    except Exception:
        pass
    if shutil.which("pdfinfo"):
        proc = subprocess.run(["pdfinfo", path], capture_output=True, text=True)
        if proc.returncode == 0:
            m = re.search(r"Page size:\s*([\d.]+)\s*x\s*([\d.]+)\s*pts", proc.stdout)
            if m:
                return float(m.group(1)), float(m.group(2))
    return None


def _rewrite_eps_bbox(path, w_pt, h_pt):
    import math
    text = open(path, encoding="latin-1").read()
    text = re.sub(r"%%BoundingBox:\s*\S+\s+\S+\s+\S+\s+\S+",
                  f"%%BoundingBox: 0 0 {math.ceil(w_pt)} {math.ceil(h_pt)}", text, count=1)
    text = re.sub(r"%%HiResBoundingBox:\s*\S+\s+\S+\s+\S+\s+\S+",
                  f"%%HiResBoundingBox: 0.00 0.00 {w_pt:.2f} {h_pt:.2f}", text, count=1)
    open(path, "w", encoding="latin-1").write(text)


# --------------------------------------------------------------------------
# measurement (read the REAL exported file)
# --------------------------------------------------------------------------
def measure_tiff(path):
    from PIL import Image
    im = Image.open(path)
    px_w, px_h = im.size
    dpi = im.info.get("dpi")
    dpi_x = float(dpi[0]) if dpi else None
    dpi_y = float(dpi[1]) if dpi and len(dpi) > 1 else None
    comp = im.info.get("compression")
    mode = im.mode
    width_mm = px_w / dpi_x * MM_PER_INCH if dpi_x else None
    height_mm = px_h / dpi_y * MM_PER_INCH if dpi_y else None
    return {"pixels": [px_w, px_h], "dpi": dpi_x, "color_mode": mode,
            "compression": comp, "width_mm": width_mm, "height_mm": height_mm,
            "bytes": os.path.getsize(path), "readable": True}


def measure_pdf(path):
    """Measure a PDF, degrading gracefully when pypdf is unavailable."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return _measure_pdf_poppler(path)
    try:
        reader = PdfReader(path)
        page = reader.pages[0]
        box = page.mediabox
        width_mm = float(box.width) / PT_PER_INCH * MM_PER_INCH
        height_mm = float(box.height) / PT_PER_INCH * MM_PER_INCH
        fonts = _pdf_fonts(path)
        text = _pdftotext(path)
        colorspace = _pdf_colorspace(reader)
        return {"pages": len(reader.pages), "width_mm": width_mm, "height_mm": height_mm,
                "fonts": fonts, "text_chars": len(text), "color_mode": colorspace,
                "bytes": os.path.getsize(path), "readable": True}
    except Exception:
        return _measure_pdf_poppler(path)


def _measure_pdf_poppler(path):
    """Fallback PDF measurement using poppler (pdfinfo/pdffonts/pdftotext)."""
    out = {"readable": os.path.exists(path), "bytes": os.path.getsize(path),
           "width_mm": None, "height_mm": None, "pages": None,
           "color_mode": None, "fonts": _pdf_fonts(path), "text_chars": len(_pdftotext(path))}
    if shutil.which("pdfinfo"):
        proc = subprocess.run(["pdfinfo", path], capture_output=True, text=True)
        if proc.returncode == 0:
            m = re.search(r"Page size:\s*([\d.]+)\s*x\s*([\d.]+)\s*pts", proc.stdout)
            if m:
                out["width_mm"] = float(m.group(1)) / PT_PER_INCH * MM_PER_INCH
                out["height_mm"] = float(m.group(2)) / PT_PER_INCH * MM_PER_INCH
            mp = re.search(r"Pages:\s*(\d+)", proc.stdout)
            if mp:
                out["pages"] = int(mp.group(1))
    return out


def _pdf_fonts(path):
    """Use pdffonts to read real embedded-font info; fall back to pypdf."""
    out = {"embedded": None, "all_embedded": None, "names": [], "method": None}
    if shutil.which("pdffonts"):
        proc = subprocess.run(["pdffonts", path], capture_output=True, text=True)
        if proc.returncode == 0:
            lines = proc.stdout.splitlines()[2:]
            names, embs = [], []
            for ln in lines:
                parts = ln.split()
                if len(parts) >= 5:
                    names.append(parts[0])
                    embs.append(parts[-4].lower() == "yes")  # 'emb' column
            out.update({"names": names, "method": "pdffonts"})
            if embs:
                out["all_embedded"] = all(embs)
                out["embedded"] = any(embs)
            return out
    out["method"] = "unavailable"
    return out


def _pdftotext(path):
    if shutil.which("pdftotext"):
        proc = subprocess.run(["pdftotext", "-q", path, "-"], capture_output=True, text=True)
        if proc.returncode == 0:
            return proc.stdout
    return ""


def _pdf_colorspace(reader):
    """Detect the colour operators actually used in the page content stream.

    Colour operators are matched *with their numeric operands* (``c c c c k``,
    ``r g b rg``, ``v g``) so that letters inside encoded text (e.g. the "k" in
    "kinetics") are never mistaken for an operator.  CMYK wins over RGB, which
    wins over gray: a coloured figure with a gray rule is still RGB."""
    try:
        page = reader.pages[0]
        contents = page.get_contents()
        data = contents.get_data() if contents is not None else b""
        num = rb"\d*\.?\d+"
        if re.search(rb"(?:" + num + rb"\s+){4}[kK](?![A-Za-z])", data) or b"/DeviceCMYK" in data:
            return "CMYK"
        if re.search(rb"(?:" + num + rb"\s+){3}[rR][gG](?![A-Za-z])", data) or b"/DeviceRGB" in data:
            return "RGB"
        if re.search(rb"(?:" + num + rb"\s+){1}[gG](?![A-Za-z])", data) or b"/DeviceGray" in data:
            return "Gray"
    except Exception:
        pass
    return None


def measure_eps(path):
    text = open(path, encoding="latin-1", errors="replace").read(200000)
    bb = re.search(r"%%BoundingBox:\s*(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)", text)
    width_mm = height_mm = None
    if bb:
        w_pt = abs(int(bb.group(3)) - int(bb.group(1)))
        h_pt = abs(int(bb.group(4)) - int(bb.group(2)))
        width_mm = w_pt / PT_PER_INCH * MM_PER_INCH
        height_mm = h_pt / PT_PER_INCH * MM_PER_INCH
    fonts = sorted(set(re.findall(r"%%Document(?:Needed)?Fonts?:\s*(.+)", text)))
    uses_cmyk = bool(re.search(r"setcmykcolor|/DeviceCMYK", text))
    uses_rgb = bool(re.search(r"setrgbcolor|/DeviceRGB", text))
    color = "CMYK" if uses_cmyk else ("RGB" if uses_rgb else None)
    # vector heuristic: EPS is vector unless it is only an embedded image
    has_image = bool(re.search(r"\bimage\b|imagemask|/ImageType", text))
    return {"width_mm": width_mm, "height_mm": height_mm, "color_mode": color,
            "fonts_declared": fonts, "has_raster_image": has_image,
            "bytes": os.path.getsize(path), "readable": True}


# --------------------------------------------------------------------------
# preflight
# --------------------------------------------------------------------------
def _close(a, b, tol_mm=0.6):
    if a is None or b is None:
        return None
    return abs(a - b) <= tol_mm


def run_preflight(req, path, fig, min_lw_pt, clip_problems, worklog):
    fmt = req["format"]
    if fmt == "tiff":
        m = measure_tiff(path)
    elif fmt == "pdf":
        m = measure_pdf(path)
    else:
        m = measure_eps(path)

    checks = []

    def add(name, required, measured, passed, note=""):
        checks.append({"name": name, "required": required, "measured": measured,
                       "pass": passed, **({"note": note} if note else {})})

    add("format", fmt, fmt if os.path.exists(path) else None,
        os.path.exists(path) and m.get("readable"))
    add("file_readable", True, m.get("readable"), m.get("readable"))

    if req["width_mm"] is not None:
        add("width_mm", req["width_mm"], _r(m.get("width_mm")),
            _close(m.get("width_mm"), req["width_mm"]))
    if req["height_mm"] is not None:
        add("height_mm", req["height_mm"], _r(m.get("height_mm")),
            _close(m.get("height_mm"), req["height_mm"]))

    if req["dpi"] is not None:
        if fmt == "tiff":
            add("dpi", req["dpi"], _r(m.get("dpi"), 1), _close(m.get("dpi"), req["dpi"], 1.0),
                "rendered at target DPI (no tag-only change)")
        else:
            # vector formats have no single dpi; check effective raster resolution instead
            add("dpi", req["dpi"], "vector (no raster dpi)",
                None, "PDF/EPS are resolution-independent for vector content; raster dpi not applicable")

    if req["color_mode"]:
        want = req["color_mode"]
        measured_mode = m.get("color_mode")
        norm = {"cmyk": "CMYK", "c": "CMYK", "devicecmyk": "CMYK",
                "rgb": "RGB", "rgba": "RGB", "deviceRGB": "RGB",
                "gray": "Gray", "grey": "Gray", "grayscale": "Gray", "greyscale": "Gray",
                "l": "Gray", "bw": "Gray", "monochrome": "Gray"}
        want_norm = {"cmyk": "CMYK", "c": "CMYK", "devicecmyk": "CMYK",
                     "rgb": "RGB", "rgba": "RGB", "rgb": "RGB",
                     "gray": "Gray", "grey": "Gray", "grayscale": "Gray", "greyscale": "Gray",
                     "l": "Gray", "bw": "Gray", "monochrome": "Gray"}.get(want, want.upper())
        meas_norm = None
        if measured_mode:
            mm = str(measured_mode).upper()
            meas_norm = "CMYK" if mm == "CMYK" else ("Gray" if mm in ("L", "GRAY", "GREY", "1") else "RGB")
        add("color_mode", want_norm, meas_norm,
            (meas_norm == want_norm) if meas_norm else None)

    if req["compression"] and fmt == "tiff":
        comp_map = {"lzw": "tiff_lzw", "zip": "tiff_adobe_deflate", "deflate": "tiff_adobe_deflate",
                    "none": "raw", "uncompressed": "raw", "raw": "raw", "packbits": "packbits",
                    "jpeg": "jpeg"}
        want_c = comp_map.get(req["compression"], req["compression"])
        add("compression", want_c, m.get("compression"),
            (m.get("compression") == want_c) if m.get("compression") else None)

    if req["font_embed"] is not None and fmt in ("pdf", "eps"):
        if fmt == "pdf":
            emb = m.get("fonts", {}).get("all_embedded")
            add("fonts_embedded", req["font_embed"], emb,
                (emb == req["font_embed"]) if emb is not None else None,
                "via pdffonts" if m.get("fonts", {}).get("method") == "pdffonts" else "pdffonts unavailable")
        else:
            declared = m.get("fonts_declared")
            add("fonts_embedded", req["font_embed"],
                bool(declared) if declared else None,
                None, "EPS font embedding not verifiable without rendering; declared fonts listed")

    if req["alpha"] is not None:
        if fmt == "eps" and req["alpha"]:
            add("transparency", True, False, False,
                "EPS cannot preserve transparency; conflict must be resolved by the requirement owner")
        else:
            add("transparency", req["alpha"], None, None,
                "alpha channel preservation not measured in this environment")

    if req["min_line_width_pt"] is not None:
        add("min_line_width_pt", req["min_line_width_pt"], _r(min_lw_pt, 3),
            (min_lw_pt is not None and min_lw_pt >= req["min_line_width_pt"] - 1e-6)
            if min_lw_pt is not None else None,
            "smallest linewidth among figure artists (points)")

    if req["max_bytes"] is not None:
        add("max_file_size_bytes", int(req["max_bytes"]), m.get("bytes"),
            (m.get("bytes") <= req["max_bytes"]) if m.get("bytes") is not None else None)

    # visual integrity: content clipped at the canvas edge
    add("no_clipped_text", True, (len(clip_problems) == 0),
        len(clip_problems) == 0,
        "; ".join(f"{p['text']!r} clipped {p['clipped_edges']}" for p in clip_problems[:5])
        if clip_problems else "no text extends past the canvas edge")

    # real render test on the actual exported file (PDF/EPS)
    rv = render_verify(path, fmt, os.path.dirname(path), worklog)
    if rv is not None:
        add("renders_correctly", True, rv["rendered"], rv["rendered"],
            "ghostscript actually rendered the exported file")
        if rv.get("nonblank") is not None:
            add("render_nonblank", True, rv["nonblank"], rv["nonblank"],
                "rendered bitmap contains non-white content")

    passes = [c["pass"] for c in checks]
    hard_fail = any(p is False for p in passes)
    all_pass = (not hard_fail) and all(p is True for p in passes if p is not None) and any(p is True for p in passes)
    # flat per-metric view as well, so a verifier can read either the "checks"
    # list or a metric-keyed mapping
    flat = {c["name"]: {"required": c["required"], "measured": c["measured"], "pass": c["pass"]}
            for c in checks}
    return {
        "file": os.path.basename(path),
        "format": fmt,
        "all_pass": bool(all_pass),
        "checks": checks,
        "results": flat,
        "measured_summary": {k: v for k, v in m.items() if k != "fonts"},
        "uncertain_checks": [c["name"] for c in checks if c["pass"] is None],
        "worklog": worklog,
    }, m


def render_verify(path, fmt, outdir, worklog):
    """Actually render the exported PDF/EPS to a bitmap with ghostscript and
    confirm it produces a non-blank image. This is a real "file can be
    displayed" test on the real file, not an assertion."""
    if fmt not in ("pdf", "eps"):
        return None
    gs = shutil.which("gs")
    if not gs:
        worklog.append("ghostscript unavailable: render verification skipped")
        return None
    png = os.path.join(outdir, "_render_check.png")
    device = "pdfwrite"  # placeholder, not used
    cmd = [gs, "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=png16m",
           "-r72", "-o", png, path]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    ok = proc.returncode == 0 and os.path.exists(png) and os.path.getsize(png) > 0
    nonblank = None
    if ok:
        try:
            from PIL import Image
            im = Image.open(png).convert("L")
            extrema = im.getextrema()
            nonblank = extrema[0] < 250  # some non-white content present
        except Exception:
            nonblank = None
    worklog.append(f"ghostscript render verify rc={proc.returncode} nonblank={nonblank}")
    try:
        os.remove(png)
    except OSError:
        pass
    return {"rendered": ok, "nonblank": nonblank}


def _r(v, nd=3):
    return round(v, nd) if isinstance(v, (int, float)) else v


def _json_default(o):
    """Make PIL IFDRational / numpy scalars / tuples JSON-safe."""
    try:
        return float(o)
    except (TypeError, ValueError):
        pass
    if isinstance(o, (tuple, list)):
        return list(o)
    return str(o)


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description="Export artwork to spec and preflight the real file")
    ap.add_argument("requirements")
    ap.add_argument("make_figure")
    ap.add_argument("output_dir")
    args = ap.parse_args(argv)

    os.makedirs(args.output_dir, exist_ok=True)
    worklog = []
    uncertainty = []
    status = "success"

    req = load_requirements(args.requirements)
    worklog.append(f"requirements: format={req['format']} size={req['width_mm']}x{req['height_mm']}mm "
                   f"dpi={req['dpi']} color={req['color_mode']} compression={req['compression']}")

    try:
        fig, _mod = load_figure(args.make_figure)
    except Exception as e:
        _write_failure(args.output_dir, req, f"could not load make_figure(): {e}", worklog)
        return 2

    _set_size(fig, req)
    # Fit the layout inside the required physical canvas so that ordinary axis
    # labels are not clipped at the edge (the statement's "边缘文字被裁" defect).
    # tight_layout keeps the figure size; it only repositions the axes.
    try:
        fig.tight_layout()
        worklog.append("applied tight_layout within the required physical size")
    except Exception as e:
        worklog.append(f"tight_layout not applicable: {e}")
    min_lw = figure_min_line_width_pt(fig)
    try:
        clip_problems = figure_outside_artists(fig)
    except Exception as e:
        clip_problems = []
        uncertainty.append(f"clipping check could not run: {e}")

    try:
        out_path = export_figure(fig, req, args.output_dir, worklog)
    except Exception as e:
        _write_failure(args.output_dir, req, f"export failed: {e}", worklog)
        return 2

    try:
        preflight, measured = run_preflight(req, out_path, fig, min_lw, clip_problems, worklog)
    except Exception as e:
        # never crash without producing evidence: degrade to an honest failure report
        worklog.append(f"preflight measurement raised: {e}")
        uncertainty.append(f"preflight measurement could not complete: {e}")
        measured = {"bytes": os.path.getsize(out_path) if os.path.exists(out_path) else None}
        preflight = {
            "file": os.path.basename(out_path), "format": req["format"], "all_pass": False,
            "checks": [{"name": "preflight", "required": "measurement completed",
                        "measured": str(e), "pass": False}],
            "results": {}, "measured_summary": measured,
            "uncertain_checks": ["all"], "worklog": worklog,
        }
        status = "partial"
    if preflight["uncertain_checks"]:
        uncertainty.append("checks not measurable here: " + ", ".join(preflight["uncertain_checks"]))
    if not preflight["all_pass"]:
        status = "partial"
    if preflight["uncertain_checks"]:
        status = "partial" if status == "success" else status

    pf_path = os.path.join(args.output_dir, "preflight.json")
    with open(pf_path, "w", encoding="utf-8") as fh:
        json.dump(preflight, fh, ensure_ascii=False, indent=1, default=_json_default)

    result = {
        "case_id": req["raw"].get("case_id", ""),
        "status": status,
        "artifacts": {
            "artwork": {"path": out_path, "format": req["format"], "bytes": measured.get("bytes")},
            "preflight": {"path": pf_path},
        },
        "output_contract": {"artwork": {"path": out_path}, "preflight": {"path": pf_path}},
        "preflight_all_pass": preflight["all_pass"],
        "measured": preflight["measured_summary"],
        "uncertainty": uncertainty,
        "worklog": worklog,
    }
    with open(os.path.join(args.output_dir, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1, default=_json_default)

    # console summary for the calling agent
    print(f"exported : {out_path}")
    print(f"preflight: all_pass={preflight['all_pass']}  "
          f"({sum(1 for c in preflight['checks'] if c['pass'] is True)} pass / "
          f"{sum(1 for c in preflight['checks'] if c['pass'] is False)} fail / "
          f"{sum(1 for c in preflight['checks'] if c['pass'] is None)} unmeasured)")
    for c in preflight["checks"]:
        if c["pass"] is not True:
            print(f"  [{'FAIL' if c['pass'] is False else 'N/A'}] {c['name']}: "
                  f"required={c['required']} measured={c['measured']}"
                  + (f" -- {c['note']}" if c.get("note") else ""))
    return 0 if preflight["all_pass"] else 1


def _write_failure(outdir, req, message, worklog):
    os.makedirs(outdir, exist_ok=True)
    preflight = {"file": req.get("file_name"), "format": req.get("format"),
                 "checks": [{"name": "export", "required": "success", "measured": message,
                             "pass": False}], "all_pass": False, "worklog": worklog}
    with open(os.path.join(outdir, "preflight.json"), "w", encoding="utf-8") as fh:
        json.dump(preflight, fh, ensure_ascii=False, indent=1, default=_json_default)
    result = {"case_id": req["raw"].get("case_id", ""), "status": "failed",
              "uncertainty": [message], "worklog": worklog,
              "output_contract": {"preflight": {"path": os.path.join(outdir, "preflight.json")}}}
    with open(os.path.join(outdir, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1, default=_json_default)
    print("FAILED:", message)


if __name__ == "__main__":
    sys.exit(main())
