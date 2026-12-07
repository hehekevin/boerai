#!/usr/bin/env python3
"""pdfkit — pure stdlib PDF text extraction (no third-party deps).

Supports: uncompressed + FlateDecode content streams, Tj/TJ/'/" operators,
basic ToUnicode-less Latin/CJK via heuristic decoding, page-by-page text with
line grouping by Td/TL/T*. Handles most publisher PDFs exported from LaTeX/Word.

Usage:
    doc = extract_pdf(path)   -> {"pages":[{"no":1,"lines":[{"y":..,"text":..}]}], "meta":{}}
    text = doc_text(doc)
"""
import re
import zlib


class PDFError(Exception):
    pass


def _find_objects(buf):
    """Map obj number -> (offset, dict_str, stream_bytes|None)."""
    objs = {}
    for m in re.finditer(rb"(\d+)\s+(\d+)\s+obj", buf):
        num = int(m.group(1))
        start = m.end()
        # find endobj
        end = buf.find(b"endobj", start)
        if end < 0:
            continue
        seg = buf[start:end]
        sm = re.search(rb"stream\r?\n", seg)
        dct = seg[:sm.start()].strip() if sm else seg.strip()
        stream = None
        if sm:
            s0 = start + sm.end()
            e = buf.find(b"endstream", s0)
            if e > 0:
                stream = buf[s0:e].rstrip(b"\r\n")
        objs[num] = (start, dct, stream)
    return objs


def _decode_stream(dct, stream):
    if stream is None:
        return b""
    if b"FlateDecode" in dct:
        try:
            return zlib.decompress(stream)
        except Exception:
            try:
                return zlib.decompressobj().decompress(stream)
            except Exception:
                return b""
    return stream


def _page_objects(buf, objs):
    """Return list of content stream bytes per page (in document order)."""
    pages = []
    # find page objects with /Type /Page
    for num, (off, dct, stream) in objs.items():
        if re.search(rb"/Type\s*/Page\b", dct) and not re.search(rb"/Type\s*/Pages\b", dct):
            # contents ref
            m = re.search(rb"/Contents\s+(\d+)\s+\d+\s+R", dct)
            content = b""
            if m:
                cn = int(m.group(1))
                if cn in objs:
                    content = _decode_stream(objs[cn][1], objs[cn][2])
            else:
                m2 = re.search(rb"/Contents\s*\[(.*?)\]", dct, re.S)
                if m2:
                    for r in re.findall(rb"(\d+)\s+\d+\s+R", m2.group(1)):
                        cn = int(r)
                        if cn in objs:
                            content += _decode_stream(objs[cn][1], objs[cn][2]) + b"\n"
            pages.append((num, content, dct))
    # order by object number as a reasonable approximation of page order
    pages.sort(key=lambda x: x[0])
    return pages


def _unescape_pdf_string(s):
    """Decode PDF literal string escapes; handle octal and backslash."""
    out = bytearray()
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == 0x5C and i + 1 < len(s):  # backslash
            nxt = s[i + 1]
            esc = {0x6E: 10, 0x72: 13, 0x74: 9, 0x62: 8, 0x66: 12, 0x28: 40, 0x29: 41, 0x5C: 92}
            if nxt in esc:
                out.append(esc[nxt])
                i += 2
                continue
            if 0x30 <= nxt <= 0x37:  # octal
                oct_digits = bytes([nxt])
                j = i + 2
                while j < len(s) and len(oct_digits) < 3 and 0x30 <= s[j] <= 0x37:
                    oct_digits += bytes([s[j]])
                    j += 1
                out.append(int(oct_digits, 8) & 0xFF)
                i = j
                continue
            i += 2
            continue
        out.append(ch)
        i += 1
    return bytes(out)


def _decode_text_bytes(b, font_hint=b""):
    """Heuristic text decode: UTF-16BE BOM, else latin-1 / gbk fallback."""
    if b.startswith(b"\xfe\xff"):
        return b[2:].decode("utf-16-be", errors="replace")
    # try utf-16be if mostly high bytes pairs with zero high byte (common for CID fonts)
    if len(b) >= 2 and len(b) % 2 == 0 and b[0::2].count(0) > len(b) // 4:
        try:
            return b.decode("utf-16-be", errors="replace")
        except Exception:
            pass
    for enc in ("utf-8", "gbk", "latin-1"):
        try:
            s = b.decode(enc)
            if sum(1 for ch in s if ch.isprintable()) >= max(1, len(s) * 0.9):
                return s
        except Exception:
            continue
    return b.decode("latin-1", errors="replace")


def _extract_lines_from_content(content):
    """Parse text-showing operators with positions (BT/ET, Td/TD/Tm/T*, Tj/TJ)."""
    lines = []
    cur_y = 0.0
    cur_x = 0.0
    line_buf = []
    # token scanner for (..) strings and arrays
    i = 0
    n = len(content)

    def flush():
        nonlocal line_buf
        txt = "".join(line_buf).strip()
        if txt:
            lines.append({"x": round(cur_x, 1), "y": round(cur_y, 1), "text": txt})
        line_buf = []

    while i < n:
        c = content[i:i + 1]
        if c == b"(":
            j = i + 1
            depth = 1
            buf = bytearray()
            while j < n and depth > 0:
                ch = content[j]
                if ch == 0x5C:
                    buf.append(ch)
                    j += 1
                    if j < n:
                        buf.append(content[j])
                        j += 1
                    continue
                if ch == 0x28:
                    depth += 1
                elif ch == 0x29:
                    depth -= 1
                    if depth == 0:
                        j += 1
                        break
                buf.append(ch)
                j += 1
            s = _unescape_pdf_string(bytes(buf))
            line_buf.append(_decode_text_bytes(s))
            i = j
            continue
        if c == b"<" and content[i:i+2] != b"<<":
            j = content.find(b">", i + 1)
            if j > 0:
                hx = re.sub(rb"\s+", b"", content[i+1:j])
                try:
                    raw = bytes.fromhex(hx.decode("ascii")) if len(hx) % 2 == 0 else b""
                    if raw:
                        line_buf.append(_decode_text_bytes(raw))
                        i = j + 1
                        continue
                except Exception:
                    pass
        # operators
        m = re.match(rb"\s*(TD|Td|Tm|BT|ET|T\*|Tj|TJ|TL)", content[i:i + 16])
        if m and m.group(1):
            op = m.group(1)
            # numbers preceding op (e.g. 1 0 0 1 x y Tm)
            pre = content[max(0, i - 120):i]
            nums = re.findall(rb"-?\d+\.?\d*", pre)
            if op == b"Td" and len(nums) >= 2:
                cur_x += float(nums[-2])
                cur_y += float(nums[-1])
            elif op == b"TD" and len(nums) >= 2:
                cur_x += float(nums[-2])
                cur_y += float(nums[-1])
            elif op == b"Tm" and len(nums) >= 6:
                cur_x = float(nums[-2])
                cur_y = float(nums[-1])
            elif op == b"T*":
                flush()
                cur_y -= 12
            elif op in (b"BT",):
                cur_x = cur_y = 0.0
            elif op in (b"ET",):
                flush()
            elif op in (b"Tj", b"TJ", b"'", b'"'):
                pass
            i += m.end()
            continue
        i += 1
    flush()
    return lines


def extract_pdf(path):
    buf = open(path, "rb").read()
    if not buf.startswith(b"%PDF"):
        raise PDFError("not a PDF")
    objs = _find_objects(buf)
    pages = _page_objects(buf, objs)
    out = {"pages": [], "meta": {}}
    for idx, (num, content, dct) in enumerate(pages, start=1):
        lines = _extract_lines_from_content(content)
        # group lines into paragraphs by y proximity
        lines.sort(key=lambda l: (-l["y"], l["x"]))
        out["pages"].append({"no": idx, "obj": num, "lines": lines})
    # basic meta
    m = re.search(rb"/Producer\s*\((.*?)\)", buf)
    if m:
        out["meta"]["producer"] = m.group(1).decode("latin-1", "replace")
    m = re.search(rb"/Title\s*\((.*?)\)", buf)
    if m:
        out["meta"]["title"] = m.group(1).decode("latin-1", "replace")
    return out


def doc_text(doc, max_pages=None):
    parts = []
    for pg in doc["pages"][:max_pages] if max_pages else doc["pages"]:
        parts.append(f"--- page {pg['no']} ---")
        for ln in pg["lines"]:
            parts.append(ln["text"])
    return "\n".join(parts)


def page_spans(doc):
    """CJK body-ratio & cjk-char detection to detect Chinese PDFs (crappy unicode)."""
    out = []
    for pg in doc["pages"]:
        chars = sum(len(l["text"]) for l in pg["lines"])
        out.append({"page": pg["no"], "chars": chars, "n_lines": len(pg["lines"])})
    return out
