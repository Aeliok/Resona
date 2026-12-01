# Resona — made by aeliok · © aeliok, all rights reserved.
"""Updates: reading the manifest, checking for a newer version, downloading the installer."""
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request


# ───────────────────────────── updates ─────────────────────────────
def _get_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Resona-updater", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read(2 * 1048576).decode("utf-8", "replace"))


def version_key(v):
    """'0.8R' -> (0, 8, 0); anything without numbers -> ()."""
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", str(v or ""))
    return tuple(int(x or 0) for x in m.groups()) if m else ()


def parse_manifest(j):
    """Reads what an update source says: either a GitHub «latest release» ({tag_name, assets}) or a small
    latest.json ({version, url, sha256, notes}). Returns {version, url, sha256, notes} or None."""
    if not isinstance(j, dict):
        return None
    if "tag_name" in j:
        asset = next((a for a in j.get("assets") or []
                      if isinstance(a, dict) and re.search(r"setup.*\.exe$", str(a.get("name", "")), re.I)), None)
        if not asset:
            return None
        sha = ""
        m = re.search(r"\b([0-9a-fA-F]{64})\b", str(j.get("body") or ""))
        if m:
            sha = m.group(1).lower()
        return {"version": str(j["tag_name"]).lstrip("vV"), "url": asset.get("browser_download_url", ""),
                "sha256": sha, "notes": str(j.get("body") or "")[:600]}
    if j.get("version") and j.get("url"):
        return {"version": str(j["version"]), "url": str(j["url"]), "sha256": str(j.get("sha256", "")).lower(),
                "notes": str(j.get("notes", ""))[:600]}
    return None


def source_url(src):
    """'owner/repo', a github.com address or a direct https address of a latest.json -> the address to ask."""
    src = str(src or "").strip()
    m = re.fullmatch(r"https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?", src) or re.fullmatch(r"([\w.-]+)/([\w.-]+)", src)
    if m:
        return f"https://api.github.com/repos/{m.group(1)}/{m.group(2)}/releases/latest"
    return src if src.startswith("https://") else ""


def check_app_update(src, current, get_json):
    """The newer version offered by the source, or None. get_json(url) -> parsed JSON."""
    url = source_url(src)
    if not url:
        return None
    man = parse_manifest(get_json(url))
    if not man or not str(man["url"]).startswith("https://"):
        return None
    return man if version_key(man["version"]) > version_key(current) else None


def download_installer(url, sha256, dest, progress=None, opener=None):
    """Downloads the installer to dest (https only), checks size, 'MZ' header and the sha256 when it is known."""
    if not str(url).startswith("https://"):
        raise ValueError("The update must come from an https address.")
    opener = opener or urllib.request.urlopen
    req = urllib.request.Request(url, headers={"User-Agent": "Resona-updater"})
    h, n = hashlib.sha256(), 0
    tmp = dest + ".part"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with opener(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        while True:
            chunk = r.read(262144)
            if not chunk:
                break
            f.write(chunk)
            h.update(chunk)
            n += len(chunk)
            if n > 400 * 1048576:
                raise ValueError("The update file is too big.")
            if progress and total:
                progress(min(99, n * 100 // total))
    with open(tmp, "rb") as f:
        head = f.read(2)
    if n < 1000000 or head != b"MZ":
        os.remove(tmp)
        raise ValueError("The downloaded file is not a Resona installer.")
    if sha256 and h.hexdigest() != sha256.lower():
        os.remove(tmp)
        raise ValueError("The downloaded update is damaged (checksum mismatch).")
    os.replace(tmp, dest)
    return dest


def newer_on_pypi(installed, get_json):
    """The newest yt-dlp version on PyPI when it is newer than the installed one, else ''."""
    j = get_json("https://pypi.org/pypi/yt-dlp/json")
    latest = str((j.get("info") or {}).get("version", ""))
    def key(v):
        return tuple(int(x) for x in re.findall(r"\d+", v))
    return latest if latest and key(latest) > key(installed) else ""
