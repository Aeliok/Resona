"""Resona - controllo automatico su Windows (e anche su Linux/Mac, con meno voci).
Uso:   python tests\\windows_check.py            -> controlli + test del backend
       python tests\\windows_check.py --finestra -> in piu' apre una finestra di prova (WebView2)
Scrive il risultato anche in Controllo-Windows.txt. Non invia nessun dato: i cookie non vengono mai stampati."""
import glob, importlib, importlib.util, os, platform, subprocess, sys, tempfile, time, urllib.request
import testenv

OUT = []
BAD = [0]


def say(s=""):
    print(s)
    OUT.append(s)


def check(name, ok, detail=""):
    if not ok:
        BAD[0] += 1
    say("  %s  %s%s" % ("OK  " if ok else "FAIL", name, ("  (%s)" % detail) if detail and not ok else ""))
    return ok


def info(name, v):
    say("  ..    %s: %s" % (name, v))


say("RESONA - controllo Windows   %s" % time.strftime("%Y-%m-%d %H:%M"))
say("")
say("[1] Sistema")
info("Windows" if os.name == "nt" else "Sistema", platform.platform())
info("Python", sys.version.split()[0])
check("Python 3.9 o piu' recente", sys.version_info >= (3, 9), sys.version.split()[0])

say("")
say("[2] Librerie")
for mod, label in (("webview", "pywebview"), ("yt_dlp", "yt-dlp"), ("mutagen", "mutagen"), ("PIL", "pillow"),
                   ("ytmusicapi", "ytmusicapi")):
    check(label, importlib.util.find_spec(mod) is not None, "mancante: pip install -r requirements.txt")
for mod, label in (("pystray", "pystray (icona nella tray)"), ("truststore", "truststore"), ("clr", "pythonnet (solo Windows)")):
    if mod == "clr" and os.name != "nt":
        continue
    if importlib.util.find_spec(mod) is None:
        say("  ..    %s non installata (facoltativa)" % label)
    else:
        say("  OK    %s" % label)

say("")
say("[3] Programmi esterni")
for exe in ("ffmpeg", "deno"):
    try:
        r = subprocess.run([exe, "-version" if exe == "ffmpeg" else "--version"], capture_output=True, timeout=15)
        check(exe, r.returncode == 0)
    except Exception:
        say("  ..    %s non trovato nel PATH (l'app usa la sua copia in %%LOCALAPPDATA%%\\Resona)" % exe)

say("")
say("[4] WebView2 (necessario per la finestra)")
if os.name == "nt":
    import winreg
    found = ""
    for hive, key in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
                      (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}")):
        try:
            with winreg.OpenKey(hive, key) as k:
                found = winreg.QueryValueEx(k, "pv")[0]
                break
        except OSError:
            pass
    check("WebView2 Runtime installato", bool(found), "installalo da microsoft.com/edge/webview2")
    if found:
        info("versione", found)
else:
    say("  ..    saltato (non e' Windows)")

say("")
say("[4b] Controlli multimediali di Windows (SMTC)")
if os.name == "nt":
    try:
        from winrt.windows.media.playback import MediaPlayer
        mp = MediaPlayer(); mp.command_manager.is_enabled = False
        s = mp.system_media_transport_controls; s.is_enabled = True
        check("WinRT funziona e il controllo multimediale si crea", s is not None)
    except Exception as e:
        check("WinRT / SMTC", False, "%s: %s - pip install winrt-runtime winrt-Windows.Media winrt-Windows.Media.Playback winrt-Windows.Storage winrt-Windows.Storage.Streams winrt-Windows.Foundation winrt-Windows.Foundation.Collections" % (type(e).__name__, e))
else:
    say("  ..    saltato (non e' Windows)")

say("")
say("[5] Moduli di Resona")
for f in sorted(glob.glob(os.path.join(testenv.SRC, "rs_*.py")) + glob.glob(os.path.join(testenv.SRC, "sv_*.py"))):
    m = os.path.splitext(os.path.basename(f))[0]
    try:
        os.environ.setdefault("RESONA_HOME", tempfile.mkdtemp(prefix="resona-chk-"))
        importlib.import_module(m)
        check(m, True)
    except Exception as e:
        check(m, False, "%s: %s" % (type(e).__name__, e))
for n in ("ui.html", "mini.html", "app.py"):
    check(n, os.path.isfile(os.path.join(testenv.SRC, n)))

say("")
say("[6] Cassaforte dei login (services.dat)")
try:
    import sv_base
    d = tempfile.mkdtemp(prefix="resona-vault-")
    v = sv_base.Vault(os.path.join(d, "services.dat"))
    v.put("test", {"k": "valore-di-prova"})
    v2 = sv_base.Vault(os.path.join(d, "services.dat"))
    got = v2.get("test")
    check("scrittura e rilettura", (got or {}).get("k") == "valore-di-prova")
    raw = open(os.path.join(d, "services.dat"), "rb").read()
    check("il file non contiene testo in chiaro", b"valore-di-prova" not in raw)
    if os.name == "nt":
        check("cifratura DPAPI attiva", b'"dpapi"' in raw)
except Exception as e:
    check("cassaforte", False, "%s: %s" % (type(e).__name__, e))

say("")
say("[7] Rete (solo raggiungibilita', nessun login)")
for url in ("https://soundcloud.com", "https://music.youtube.com", "https://www.youtube.com", "https://github.com"):
    try:
        urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=15).close()
        check(url.split("//")[1], True)
    except Exception as e:
        check(url.split("//")[1], False, "%s" % type(e).__name__)

say("")
say("[8] Test automatici del backend")
here = os.path.dirname(os.path.abspath(__file__))
tests = [t for t in ("test_backend2", "test_downloads", "smoke_api", "test_dbg", "test_net", "test_search", "test_video_backend",
                     "test_ytm_signin_fix", "test_appwindow", "test_stream_fallback", "test_smtc") if os.path.isfile(os.path.join(here, t + ".py"))]
for t in tests:
    try:
        r = subprocess.run([sys.executable, os.path.join(here, t + ".py")], capture_output=True, timeout=300, cwd=here,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        out = r.stdout.decode("utf-8", "replace").strip().splitlines()
        last = out[-1] if out else ""
        import re
        m = re.findall(r"(\d+) (?:ok|passed),? (\d+) failed", "\n".join(out))
        ok = r.returncode == 0 and bool(m) and m[-1][1] == "0"
        check(t, ok, last[:80])
    except subprocess.TimeoutExpired:
        check(t, False, "timeout")

if importlib.util.find_spec("playwright") is None:
    say("  ..    test dell'interfaccia saltati (serve: pip install playwright && playwright install chromium)")

if "--finestra" in sys.argv:
    say("")
    say("[9] Finestra di prova")
    try:
        import webview
        res = {}

        def fn(w):
            time.sleep(2.5)
            res["title"] = w.title
            w.destroy()
        w = webview.create_window("Resona - prova", html="<h1>Resona</h1><p>Se vedi questa finestra, WebView2 funziona.</p>", width=420, height=200)
        webview.start(fn, w)
        check("la finestra si apre e si chiude", res.get("title") == "Resona - prova")
    except Exception as e:
        check("finestra", False, "%s: %s" % (type(e).__name__, e))

say("")
say("RISULTATO: %s" % ("tutto a posto" if not BAD[0] else "%d controlli falliti" % BAD[0]))
try:
    root = os.path.dirname(here)
    open(os.path.join(root if os.path.isdir(root) else here, "Controllo-Windows.txt"), "w", encoding="utf-8").write("\n".join(OUT) + "\n")
except OSError:
    pass
sys.exit(1 if BAD[0] else 0)
