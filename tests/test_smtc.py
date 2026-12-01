"""Windows media controls: the logic is tested here with fake WinRT modules (the real ones only exist on Windows)."""
import http.server, os, sys, threading, time, types, tempfile
import testenv
os.environ["RESONA_HOME"] = tempfile.mkdtemp(prefix="resona-smtc-")
PASS = FAIL = 0
def check(n, ok, d=""):
    global PASS, FAIL
    PASS += bool(ok); FAIL += not ok
    print(("  ok   " if ok else "  FAIL ") + n + ("" if ok else "  " + str(d)))

# ---- fake winrt ----
class Ns(types.SimpleNamespace): pass
class Enum:
    def __init__(s, *names):
        for i, n in enumerate(names): setattr(s, n, i)
Status = Enum("CLOSED", "CHANGING", "STOPPED", "PLAYING", "PAUSED"); Type = Enum("UNKNOWN", "VIDEO", "MUSIC"); Btn = Enum("PLAY", "PAUSE", "STOP", "RECORD", "FAST_FORWARD", "REWIND", "NEXT", "PREVIOUS")
LOG = []
class Music:  title = artist = album_title = ""
class Updater:
    def __init__(s): s.type = None; s.app_media_id = None; s.music_properties = Music(); s.thumbnail = "unset"
    def update(s): LOG.append(("update", s.music_properties.title, s.music_properties.artist, s.music_properties.album_title, s.thumbnail, s.type, s.app_media_id))
    def clear_all(s): LOG.append(("clear",))
class Ctl:
    def __init__(s): s.display_updater = Updater(); s.handlers = {}; s.is_enabled = None
    def add_button_pressed(s, h): s.handlers["b"] = h
    def add_playback_position_change_requested(s, h): s.handlers["s"] = h
    def update_timeline_properties(s, t): LOG.append(("timeline", t.position.total_seconds(), t.end_time.total_seconds()))
    def __setattr__(s, k, v):
        object.__setattr__(s, k, v)
        if k == "playback_status": LOG.append(("status", v))
class Player:
    def __init__(s): s.command_manager = Ns(is_enabled=True); s.system_media_transport_controls = CTL
CTL = Ctl()
class Timeline: pass
class Op:                                   # like a WinRT IAsyncOperation: awaitable, but NOT a coroutine
    def __init__(s, v): s.v = v
    def __await__(s):
        yield from ()
        return s.v
class File:
    @staticmethod
    def get_file_from_path_async(p): return Op(("file", p))
class Ref:
    @staticmethod
    def create_from_file(f): return ("ref", f)
def mod(name, **kw):
    import importlib.machinery
    m = types.ModuleType(name); m.__dict__.update(kw); m.__spec__ = importlib.machinery.ModuleSpec(name, None); sys.modules[name] = m
mod("winrt"); mod("winrt.windows"); mod("winrt.windows.media", MediaPlaybackStatus=Status, MediaPlaybackType=Type, SystemMediaTransportControlsButton=Btn, SystemMediaTransportControlsTimelineProperties=Timeline)
mod("winrt.windows.media.playback", MediaPlayer=Player); mod("winrt.windows.storage", StorageFile=File); mod("winrt.windows.storage.streams", RandomAccessStreamReference=Ref)

import rs_smtc
rs_smtc.IS_WIN = True
rs_smtc.register_app = lambda p: None
# cover server
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.end_headers(); s.wfile.write(b"\xff\xd8JPEGDATA")
    def log_message(*a): pass
srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = "http://127.0.0.1:%d/c/abc" % srv.server_port

check("available() sees the WinRT packages", rs_smtc.available() is True)
sys.modules.pop("winrt.windows.media.playback"); 
rs_smtc.IS_WIN = False; check("available() is False off Windows", rs_smtc.available() is False); rs_smtc.IS_WIN = True
mod("winrt.windows.media.playback", MediaPlayer=Player)
cmds = []
sm = rs_smtc.Smtc(lambda n, v: cmds.append((n, v)), "")
sm.start()
for _ in range(50):
    if sm.ok: break
    time.sleep(.1)
check("starts with the (fake) WinRT", sm.ok)
check("the page keeps playing the sound: the player's own command manager is off", sm._player.command_manager.is_enabled is False)
sm.push({"id": "t1", "title": "Song", "artist": "Artist", "album": "Alb", "cover": url, "dur": 200.0, "pos": 12.5, "playing": True})
time.sleep(.8)
up = [l for l in LOG if l[0] == "update"]
check("title / artist / album published", up and up[-1][1:4] == ("Song", "Artist", "Alb"), up)
check("type is music and the app id is set", up and up[-1][5] == Type.MUSIC and up[-1][6] == rs_smtc.AUMID)
check("cover downloaded and handed over as a file", up and isinstance(up[-1][4], tuple) and os.path.isfile(up[-1][4][1][1]), up)
check("status playing + timeline position / duration", ("status", Status.PLAYING) in LOG and ("timeline", 12.5, 200.0) in LOG, LOG)
LOG.clear()
sm.push({"id": "t1", "title": "Song", "artist": "Artist", "album": "Alb", "cover": url, "dur": 200.0, "pos": 30.0, "playing": False})
time.sleep(.5)
check("same track: no new metadata, only status and position", not [l for l in LOG if l[0] == "update"] and ("status", Status.PAUSED) in LOG and ("timeline", 30.0, 200.0) in LOG, LOG)
LOG.clear()
sm.push({"id": "t2", "title": "Other", "artist": "", "album": "Resona", "cover": "", "dur": 0, "pos": 0, "playing": True}); time.sleep(.5)
up = [l for l in LOG if l[0] == "update"]
check("new track without cover: thumbnail cleared", up and up[-1][1] == "Other" and up[-1][4] is None, up)
for b, name in ((Btn.PLAY, "play"), (Btn.PAUSE, "pause"), (Btn.NEXT, "next"), (Btn.PREVIOUS, "prev"), (Btn.STOP, "stop")):
    CTL.handlers["b"](CTL, Ns(button=b))
check("buttons from Windows reach the page", [c[0] for c in cmds] == ["play", "pause", "next", "prev", "stop"], cmds)
import datetime
CTL.handlers["s"](CTL, Ns(requested_playback_position=datetime.timedelta(seconds=77)))
check("seek from Windows gives seconds", cmds[-1] == ("seek", 77.0), cmds[-1])
LOG.clear(); sm.push(None); time.sleep(.4)
check("nothing playing: session cleared", ("clear",) in LOG, LOG)
bad = sm._cover("file:///etc/passwd", "x") or sm._cover("http://evil.example/x", "x")
check("cover only from localhost or https", bad == "")
check("only one cover file kept", len([f for f in os.listdir(rs_smtc.CACHE_DIR) if f.startswith("smtc-")]) == 1)
# Api glue
import appcompat as app
api = app.Api(None, None) if hasattr(app, "Api") else None
if api is not None:
    pushed = []; api._smtc = Ns(push=lambda d: pushed.append(d), start=lambda: None)
    api._prefs["smtc"] = True
    api.smtc_update({"id": 5, "title": "T" * 500, "artist": None, "dur": "12", "pos": 3, "playing": 1, "cover": url})
    check("Api cleans the data from the page", pushed and pushed[0]["id"] == "5" and len(pushed[0]["title"]) == 200 and pushed[0]["dur"] == 12.0 and pushed[0]["artist"] == "" and pushed[0]["playing"] is True, pushed)
    api.smtc_update(None); check("Api passes 'nothing playing'", pushed[-1] is None)
    api._prefs["smtc"] = False; n = len(pushed); api.smtc_update({"id": 1}); check("switch off: nothing is sent", len(pushed) == n)
    check("smtc pref validated", api.set_pref("smtc", 0) is False)
print(f"\n{PASS} passed, {FAIL} failed"); sys.exit(1 if FAIL else 0)
