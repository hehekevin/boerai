#!/usr/bin/env python3
"""tiffkit — pure stdlib TIFF reader for 16-bit grayscale / multi-page stacks.

Supports: uncompressed (1), LZW (5), PackBits (32773) — the common outputs of
scientific cameras and ImageJ/TIFF stacks. Returns page dicts with shape+data.
"""
import struct


class TIFF:
    def __init__(self, path):
        self.path = path
        self.buf = open(path, "rb").read()
        bo = self.buf[:2]
        if bo == b"II":
            self.le = True
        elif bo == b"MM":
            self.le = False
        else:
            raise ValueError("not a TIFF")
        self.u16 = self._u16
        self.u32 = self._u32
        magic = self.u16(2)
        if magic != 42:
            raise ValueError(f"unsupported TIFF magic {magic}")
        self.ifd_offset = self.u32(4)
        self.pages = []
        while self.ifd_offset:
            self.pages.append(self._read_ifd(self.ifd_offset))

    def _u16(self, off):
        return struct.unpack_from("<H" if self.le else ">H", self.buf, off)[0]

    def _u32(self, off):
        return struct.unpack_from("<I" if self.le else ">I", self.buf, off)[0]

    def _read_ifd(self, off):
        n = self.u16(off)
        tags = {}
        base = off + 2
        TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}
        for i in range(n):
            e = base + i * 12
            tag = self.u16(e)
            typ = self.u16(e + 2)
            cnt = self.u32(e + 4)
            sz = TYPE_SIZE.get(typ, 1) * cnt
            voff = e + 8 if sz <= 4 else self.u32(e + 8)
            vals = []
            for k in range(cnt if typ != 2 else min(cnt, 64)):
                if typ == 3:
                    vals.append(self.u16(voff + k * 2))
                elif typ == 4:
                    vals.append(self.u32(voff + k * 4))
                elif typ == 1 or typ == 7:
                    vals.append(self.buf[voff + k])
                elif typ == 2:
                    vals.append(chr(self.buf[voff + k]))
                elif typ == 5:
                    num = self.u32(voff + k * 8)
                    den = self.u32(voff + k * 8 + 4)
                    vals.append(num / den if den else 0)
                else:
                    vals.append(self.buf[voff + k])
            tags[tag] = vals[0] if cnt == 1 and typ not in (2,) else (vals if typ != 2 else "".join(vals))
        page = {
            "width": tags.get(256), "height": tags.get(257),
            "bits": tags.get(258, 8), "compression": tags.get(259, 1),
            "photometric": tags.get(262, 1), "stripoffsets": tags.get(273, []),
            "samples_per_pixel": tags.get(277, 1), "rows_per_strip": tags.get(278),
            "stripbytecounts": tags.get(279, []), "planar": tags.get(284, 1),
            "software": tags.get(305, ""), "desc": tags.get(270, ""),
            "xres": self._pair(tags.get(282)), "yres": self._pair(tags.get(283)),
            "unit": tags.get(296, 2), "next": tags.get(273) and self.u32(off + 2 + n * 12),
            "tags": tags,
        }
        page["next_ifd"] = self.u32(off + 2 + n * 12)
        self.ifd_offset_prev = off
        self.ifd_offset = page["next_ifd"]
        return page

    @staticmethod
    def _pair(v):
        if isinstance(v, list) and len(v) == 2:
            return (v[0], v[1])
        if isinstance(v, (int, float)):
            return (v, 1.0)
        return (None, None)

    def pixels(self, page_index=0):
        """Return list of rows, each row list of ints (grayscale 8/16-bit)."""
        p = self.pages[page_index]
        w, h = p["width"], p["height"]
        bits = p["bits"] if isinstance(p["bits"], int) else 16
        comp = p["compression"]
        offs = p["stripoffsets"]
        counts = p["stripbytecounts"]
        if not isinstance(offs, list):
            offs = [offs]
        if not isinstance(counts, list):
            counts = [counts]
        data = b"".join(self.buf[o:o + c] for o, c in zip(offs, counts))
        if comp == 5:
            data = _lzw_decode(data)
        elif comp == 32773:
            data = _packbits_decode(data)
        elif comp != 1:
            raise ValueError(f"unsupported compression {comp}")
        spl = p["samples_per_pixel"] or 1
        rows = []
        if bits == 16:
            stride = w * spl * 2
            for y in range(h):
                base = y * stride
                row = []
                for x in range(w):
                    v = struct.unpack_from("<H" if self.le else ">H", data, base + x * 2 * spl)[0]
                    row.append(v)
                rows.append(row)
        elif bits == 8:
            stride = w * spl
            for y in range(h):
                rows.append(list(data[y * stride:(y + 1) * stride:spl]))
        else:
            raise ValueError(f"unsupported bits {bits}")
        return w, h, bits, rows

    def ome_meta(self):
        """Extract a few OME-XML facts from ImageDescription if present."""
        desc = self.pages[0].get("desc") or ""
        import re
        out = {}
        m = re.search(r'PhysicalSizeX="([\d.]+)"', desc)
        if m:
            out["physical_size_x"] = float(m.group(1))
        m = re.search(r'PhysicalSizeY="([\d.]+)"', desc)
        if m:
            out["physical_size_y"] = float(m.group(1))
        m = re.search(r'PhysicalSizeXUnit="([^"]+)"', desc)
        if m:
            out["physical_size_unit"] = m.group(1)
        return out


def _lzw_decode(data):
    """TIFF LZW (MSB-first, early change 0)."""
    out = bytearray()
    dic = {i: bytes([i]) for i in range(256)}
    next_code = 258
    bits = 9
    bitbuf = 0
    bitcnt = 0
    prev = None
    pos = 0
    n = len(data)
    while pos < n or bitcnt >= bits:
        while bitcnt < bits and pos < n:
            bitbuf = (bitbuf << 8) | data[pos]
            pos += 1
            bitcnt += 8
        if bitcnt < bits:
            break
        code = (bitbuf >> (bitcnt - bits)) & ((1 << bits) - 1)
        bitcnt -= bits
        if code == 256:
            dic = {i: bytes([i]) for i in range(256)}
            next_code = 258
            bits = 9
            prev = None
            continue
        if code == 257:
            break
        if prev is None:
            entry = dic.get(code, b"")
            out.extend(entry)
            prev = entry
            continue
        if code in dic:
            entry = dic[code]
        elif prev is not None:
            entry = prev + prev[:1]
        else:
            entry = b""
        out.extend(entry)
        dic[next_code] = prev + entry[:1]
        next_code += 1
        if next_code + 1 >= (1 << bits) and bits < 12:
            bits += 1
        prev = entry
    return bytes(out)


def _packbits_decode(data):
    out = bytearray()
    i = 0
    while i < len(data):
        n = data[i]
        i += 1
        if n < 128:
            out.extend(data[i:i + n + 1])
            i += n + 1
        elif n > 128:
            out.extend(bytes([data[i]]) * (257 - n))
            i += 1
    return bytes(out)


def read_gray(path, page=0):
    t = TIFF(path)
    w, h, bits, rows = t.pixels(page)
    return {"width": w, "height": h, "bits": bits, "rows": rows, "pages": len(t.pages),
            "meta": t.ome_meta(), "tiff": t}
