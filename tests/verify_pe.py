import io, sys, struct, hashlib
import pefile
from PIL import Image, ImageChops
ico = open("Resona/icon.ico", "rb").read()
_, _, cnt = struct.unpack_from("<HHH", ico, 0)
ICO = {}
for i in range(cnt):
    w, h, _, _, _, _, size, off = struct.unpack_from("<BBBBHHII", ico, 6 + 16 * i)
    ICO[ico[off:off + size]] = (w or 256)
def png_score(b):
    im = Image.open(io.BytesIO(b)).convert("RGBA")
    r = ref.resize(im.size, Image.LANCZOS)
    h = ImageChops.difference(im, r).convert("L").histogram()
    return round(sum(i * c for i, c in enumerate(h)) / sum(h), 2)
ok = True
for path, want_desc in (("build2/Resona.exe", "Resona"), ("build2/Resona-Setup.exe", "Resona Setup")):
    pe = pefile.PE(path)
    print(path)
    icons = {}
    ver = {}
    manifest = False
    for t in pe.DIRECTORY_ENTRY_RESOURCE.entries:
        tid = t.id
        for n in t.directory.entries:
            for l in n.directory.entries:
                data = pe.get_data(l.data.struct.OffsetToData, l.data.struct.Size)
                if tid == 3:
                    icons[n.id] = data
                if tid == 24:
                    manifest = b"PerMonitorV2" in data
    for fi in pe.FileInfo:
        for e in fi:
            if hasattr(e, "StringTable"):
                for st in e.StringTable:
                    ver = {k.decode(): v.decode() for k, v in st.entries.items()}
    same = [ICO.get(d) for i, d in sorted(icons.items())]
    print("   icons:", len(icons), "byte-identical to icon.ico:", same)
    scores = [0 if x else 99 for x in same]
    print("   version:", ver.get("FileVersion"), ver.get("ProductVersion"), "|", ver.get("FileDescription"), "|", ver.get("OriginalFilename"))
    print("   manifest DPI:", manifest)
    good = len(icons) == 11 and max(scores) < 3 and ver.get("ProductVersion") == "0.8.35R" and ver.get("FileDescription") == want_desc and manifest
    print("   RESULT:", "OK" if good else "PROBLEM")
    ok &= good
# embedded content
d = open("build2/Resona.exe", "rb").read()
for needle in (b"BrowserLogin", b'"0.8.35R"', b"open_in_browser", b"Not connecting? Paste", b"Sleep timer", b"parallel", b"pystray", b"dbg_report", b"Collect report", b"install_diagnostics", b"PlainWindow", b"Reverse order", b"pick_account", b"Switch Google account", b"inject_into_ssl", b"_is_network_error", b"use_plain", b"Use a normal browser window", b"_download_video", b"vid_list", b"Highest resolution", b"Download a video", b"SEARCH_MAX", b"search:", b"winrt.windows.media", b"smtc_update"):
    print("   launcher payload contains", needle.decode(), needle in d)
    ok &= needle in d
s = open("build2/Resona-Setup.exe", "rb").read()
print("   installer embeds the new Resona.exe:", d in s)
ok &= d in s
print("ALL OK" if ok else "SOMETHING IS WRONG")
sys.exit(0 if ok else 1)
