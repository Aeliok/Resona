#!/usr/bin/env python3
# Resona — made by aeliok · © aeliok, all rights reserved.
# Generates rsrc_windows_amd64.syso: icon, manifest and version information inside the .exe (Go links .syso files by itself).
# Usage: python3 make_syso.py --ico ../icon.ico [--out rsrc_windows_amd64.syso] [--name Resona] [--desc "..."] [--original Resona.exe]
#                              [--version 0.8.34.0] [--product-version 0.8.34R] [--dpi]
import struct
import xml.dom.minidom

LANG = 0x0409

MANIFEST = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <assemblyIdentity type="win32" name="aeliok.{ident}" version="{ver}" processorArchitecture="amd64"/>
  <description>{desc}</description>
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3">
    <security><requestedPrivileges><requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security>
  </trustInfo>
  <dependency><dependentAssembly>
    <assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0" processorArchitecture="*" publicKeyToken="6595b64144ccf1df" language="*"/>
  </dependentAssembly></dependency>
  <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application>
    <supportedOS Id="{{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}}"/>
  </application></compatibility>{dpi}
</assembly>
"""
DPI = """
  <application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>
    <dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true/pm</dpiAware>
    <dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2,PerMonitor</dpiAwareness>
  </windowsSettings></application>"""

VERSION = (0, 4, 0, 0)
STRINGS = {}


def align(n, a=4):
    return (n + a - 1) // a * a


def parse_ico(path):
    d = open(path, "rb").read()
    _, typ, count = struct.unpack_from("<HHH", d, 0)
    assert typ == 1, "not an .ico file"
    out = []
    for i in range(count):
        w, h, cc, _, planes, bpp, size, off = struct.unpack_from("<BBBBHHII", d, 6 + 16 * i)
        out.append((w, h, cc, planes, bpp, d[off:off + size]))
    return out


def ver_block(key, value=b"", children=(), wtype=1, vlen=None):
    k = (key + "\0").encode("utf-16le")
    head = struct.pack("<HHH", 0, len(value) if vlen is None else vlen, wtype) + k
    head += b"\0" * (-len(head) % 4)
    body = head + value
    if children:
        body += b"\0" * (-len(body) % 4)
        kids = [bytes(c) for c in children]
        body += b"".join(c + b"\0" * (-len(c) % 4) for c in kids[:-1]) + kids[-1]
    return struct.pack("<H", len(body)) + body[2:]


def version_resource():
    v = VERSION
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x00010000, (v[0] << 16) | v[1], (v[2] << 16) | v[3],
                        (v[0] << 16) | v[1], (v[2] << 16) | v[3], 0x3F, 0, 0x00040004, 1, 0, 0, 0)
    strs = [ver_block(k, (s + "\0").encode("utf-16le"), vlen=len(s) + 1) for k, s in STRINGS.items()]
    table = ver_block("040904B0", children=strs)
    sfi = ver_block("StringFileInfo", children=[table])
    vfi = ver_block("VarFileInfo", children=[ver_block("Translation", struct.pack("<HH", 0x409, 0x4B0), wtype=0, vlen=4)])
    return ver_block("VS_VERSION_INFO", fixed, children=[sfi, vfi], wtype=0, vlen=52)


def build_tree(res):
    """res: {tipo: {nome: {lingua: bytes}}} -> (sezione .rsrc grezza, [(offset campo RVA, offset dati)])"""
    types = sorted(res)
    off = 16 + 8 * len(types)
    type_dir, name_dir, de, entries = {}, {}, {}, []
    for t in types:
        type_dir[t] = off
        off += 16 + 8 * len(res[t])
    for t in types:
        for n in sorted(res[t]):
            name_dir[(t, n)] = off
            off += 16 + 8 * len(res[t][n])
    for t in types:
        for n in sorted(res[t]):
            for lg in sorted(res[t][n]):
                de[(t, n, lg)] = off
                entries.append((t, n, lg))
                off += 16
    blob = {}
    for k in entries:
        off = align(off)
        blob[k] = off
        off += len(res[k[0]][k[1]][k[2]])
    buf = bytearray(align(off))

    def dirhdr(pos, nid):
        struct.pack_into("<IIHHHH", buf, pos, 0, 0, 0, 0, 0, nid)

    dirhdr(0, len(types))
    p = 16
    for t in types:
        struct.pack_into("<II", buf, p, t, 0x80000000 | type_dir[t])
        p += 8
    for t in types:
        names = sorted(res[t])
        dirhdr(type_dir[t], len(names))
        p = type_dir[t] + 16
        for n in names:
            struct.pack_into("<II", buf, p, n, 0x80000000 | name_dir[(t, n)])
            p += 8
    for t in types:
        for n in sorted(res[t]):
            langs = sorted(res[t][n])
            dirhdr(name_dir[(t, n)], len(langs))
            p = name_dir[(t, n)] + 16
            for lg in langs:
                struct.pack_into("<II", buf, p, lg, de[(t, n, lg)])
                p += 8
    relocs = []
    for k in entries:
        data = res[k[0]][k[1]][k[2]]
        struct.pack_into("<IIII", buf, de[k], blob[k], len(data), 0, 0)  # offset nella sezione (addendo; il linker somma la base), size, codepage, 0
        buf[blob[k]:blob[k] + len(data)] = data
        relocs.append((de[k], blob[k]))
    return bytes(buf), relocs


def coff_object(raw, relocs):
    raw_off = 20 + 40
    reloc_off = raw_off + len(raw)
    sym_off = reloc_off + 10 * len(relocs)
    header = struct.pack("<HHIIIHH", 0x8664, 1, 0, sym_off, 1, 0, 0)  # un solo simbolo: la sezione .rsrc
    section = struct.pack("<8sIIIIIIHHI", b".rsrc\0\0\0", 0, 0, len(raw), raw_off, reloc_off, 0, len(relocs), 0, 0x40000040)
    rel = b"".join(struct.pack("<IIH", va, 0, 3) for va, _ in relocs)  # IMAGE_REL_AMD64_ADDR32NB verso il simbolo 0
    syms = struct.pack("<8sIHHBB", b".rsrc\0\0\0", 0, 1, 0, 3, 0)  # sezione .rsrc, valore 0, classe STATIC
    return header + section + raw + rel + syms + struct.pack("<I", 4)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--ico", required=True)
    ap.add_argument("--out", default="rsrc_windows_amd64.syso")
    ap.add_argument("--name", default="Resona")
    ap.add_argument("--desc", default="Resona")
    ap.add_argument("--original", default="Resona.exe")
    ap.add_argument("--version", default="0.8.34.0")
    ap.add_argument("--product-version", default="0.8.34R")
    ap.add_argument("--dpi", action="store_true", help="declare per-monitor DPI awareness (for windows drawn by the program itself)")
    a = ap.parse_args()
    global VERSION, STRINGS
    VERSION = tuple(int(x) for x in a.version.split("."))
    assert len(VERSION) == 4
    STRINGS = {"CompanyName": "aeliok", "FileDescription": a.desc, "FileVersion": a.version, "InternalName": a.name,
               "LegalCopyright": "\u00a9 aeliok \u2014 all rights reserved", "OriginalFilename": a.original,
               "ProductName": "Resona", "ProductVersion": a.product_version}
    manifest = MANIFEST.format(ident=a.name, ver=a.version, desc=a.desc.replace("&", "&amp;"), dpi=DPI if a.dpi else "")
    xml.dom.minidom.parseString(manifest.encode("utf-8"))  # the manifest must be valid XML
    icons = parse_ico(a.ico)
    group = struct.pack("<HHH", 0, 1, len(icons))
    res = {3: {}, 14: {}, 16: {}, 24: {}}
    for i, (w, h, cc, planes, bpp, data) in enumerate(icons, 1):
        res[3][i] = {LANG: data}
        group += struct.pack("<BBBBHHIH", w, h, cc, 0, planes, bpp, len(data), i)
    res[14][1] = {LANG: group}
    res[16][1] = {LANG: version_resource()}
    res[24][1] = {LANG: manifest.encode("utf-8")}
    raw, relocs = build_tree(res)
    open(a.out, "wb").write(coff_object(raw, relocs))
    print(f"{a.out}: {len(icons)} icons, {len(raw)} bytes of resources")


if __name__ == "__main__":
    main()
