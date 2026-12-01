# Resona — made by aeliok · © aeliok, all rights reserved.
"""The bridge between the page and the engine: the Api class the web view calls (downloads, library, accounts, settings)."""
import base64
import collections
import hashlib
import json
import os
import re
import subprocess
import threading
import time
from rs_core import CACHE_DIR, DOWNLOADS_FILE, HOME, IS_WIN, MAX_DOWNLOADS, MINI_MIN, MINI_TITLE, NO_WINDOW, PLAYS_FILE, SPOTIFY_RE, TITLE, URL_RE, VERSION, VIDEO_EXT, find_tool, log, python_exe
from rs_debug import DBG_DIR, copy_to_clipboard, dbg_build, dbg_clear, dbg_count, dbg_prune, dbg_redact, note_exc, note_page_error, set_dbg_hook
from rs_library import Library, path_key, read_track, track_id
from rs_media import cache_size_mb, resize_jpeg
from rs_settings import clean_pref, load_settings, save_settings
from rs_smtc import Smtc
from rs_update import _get_json, check_app_update, download_installer, newer_on_pypi
from rs_util import Job, _PP_TEXT, _Quiet, clean_err, crop_square, safe_name, spotify_tracks, tag_file
from rs_win import DRAG_MODES, LOGIN_TITLE, Tray, _allow_login_popups, _cursor_pos, _dpi_of, _find_window, _foreground, _mini_placement, _place_window, _primary_down, _round_corners, _set_foreground, _show_window, _tool_window, _window_rect, _work_area_at, drag_rect, sync_page_visible


try:  # accounts (SoundCloud / YouTube Music); the rest of the app works without it
    from sv_base import clean as svc_clean, open_in_browser
    from sv_hub import Hub
except Exception as _e:  # pragma: no cover
    Hub, svc_clean = None, None

    def open_in_browser(url):
        import webbrowser
        return bool(str(url).startswith(("https://", "http://")) and webbrowser.open(url))
    try:
        log("services unavailable: " + str(_e))
    except Exception:
        pass


class Api:
    """Exposed to the pages. Attributes starting with _ are not visible to JavaScript."""

    def __init__(self, yt, media=None):
        self._yt = yt
        self._media = media
        self._win = None
        self._mini = None
        self._mini_vis = False
        self._mini_hidden_by_user = False
        self._minimized = False
        self._has_track = False
        self._mini_state = {}
        self._mini_hwnd = None
        self._drag_lock = threading.Lock()
        self._prefs = load_settings()
        self._smtc = Smtc(self._smtc_cmd, os.path.join(HOME, "icon.png"))
        self._plays = self._load_plays()
        self._dl_lock = threading.Lock()
        self._dls = self._load_dls()
        self._cancel = threading.Event()
        # downloads: a pool of workers (Settings > Downloads: 1-20 at the same time)
        self._q_lock = threading.Lock()
        self._q = collections.deque()          # (id, Job, (folder, fmt, q, square)) waiting for a worker
        self._q_plan = self._q_run = self._q_workers = 0
        self._q_seq = self._q_done = self._q_fail = 0
        self._q_keys = set()
        self._q_started = False
        self._q_folder = ""
        self._pg_lock = threading.Lock()
        self._pg, self._pg_timer = {}, None
        self._tray = None
        self._quitting = False
        self._upd_engine = ""          # newer yt-dlp version that was installed (restart needed)
        self._upd_app = None           # newer app version offered by the update source
        self._upd_file = ""            # the downloaded installer, ready to run
        self._upd_busy = ""
        self._upd_lock = threading.Lock()
        self._get_json = _get_json
        self._run_installer = self._spawn_installer
        self._dbg_last = ""            # the newest Debug report file
        set_dbg_hook(lambda n: self._js("dbgCount", n))
        self._lib = Library(media, os.path.join(CACHE_DIR, "meta.json"), self._fav_set, lambda: self._plays)
        if media:
            media.lib = self._lib
        self._hub = None
        if media and Hub is not None:
            try:
                self._hub = Hub(HOME, CACHE_DIR, yt, resize=resize_jpeg)
                if IS_WIN:
                    self._hub.make_window = self._login_window
                media.hub = self._hub
            except Exception as e:
                log("accounts disabled: " + str(e))

    def _login_window(self, url, closed):
        """A sign-in page in a window of Resona itself (used by the accounts instead of an outside browser)."""
        import webview
        _allow_login_popups()
        w = webview.create_window(LOGIN_TITLE, url=url, width=520, height=740, background_color="#ffffff")
        w.events.closed += closed
        return w

    # --- helpers ---
    def _fav_set(self):
        return set(self._prefs["favs"])

    @staticmethod
    def _load_plays():
        try:
            with open(PLAYS_FILE, encoding="utf-8") as f:
                j = json.load(f)
            return {k: (int(v[0]), int(v[1])) for k, v in j.items()} if isinstance(j, dict) else {}
        except (OSError, ValueError, TypeError, IndexError):
            return {}

    def _save_plays(self):
        try:
            tmp = PLAYS_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._plays, f, separators=(",", ":"))
            os.replace(tmp, PLAYS_FILE)
        except OSError:
            pass

    # --- what Resona downloaded itself (the "Downloaded" tab shows only these) ---
    @staticmethod
    def _load_dls():
        try:
            with open(DOWNLOADS_FILE, encoding="utf-8") as f:
                j = json.load(f)
            return [(str(p), int(t)) for p, t in j.get("items", [])][-MAX_DOWNLOADS:]
        except (OSError, ValueError, TypeError, AttributeError):
            return []

    def _save_dls(self):
        try:
            tmp = DOWNLOADS_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"v": 1, "items": self._dls}, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, DOWNLOADS_FILE)
        except OSError:
            pass

    def _dl_add(self, path):
        key = os.path.normcase(os.path.abspath(path))
        with self._dl_lock:
            self._dls = [(p, t) for p, t in self._dls if os.path.normcase(os.path.abspath(p)) != key]
            self._dls.append((os.path.abspath(path), int(time.time())))
            del self._dls[:-MAX_DOWNLOADS]
            self._save_dls()

    def dl_remove(self, fid):
        """Takes one track off the Downloaded list (the file itself stays on disk)."""
        p = self._path(fid)
        if not p:
            return False
        key = os.path.normcase(os.path.abspath(p))
        with self._dl_lock:
            n = len(self._dls)
            self._dls = [(q, t) for q, t in self._dls if os.path.normcase(os.path.abspath(q)) != key]
            if len(self._dls) != n:
                self._save_dls()
        return True

    def dl_clear(self):
        """Empties the Downloaded list (files stay on disk). Returns how many entries were removed."""
        with self._dl_lock:
            n = len(self._dls)
            self._dls = []
            self._save_dls()
        return n

    def _path(self, fid):
        return self._media.path_of(fid) if self._media else None

    def _js(self, fn, *args):
        if self._win is not None:
            try:
                self._win.evaluate_js(f"ui.{fn}({','.join(json.dumps(a) for a in args)})")
            except Exception:
                pass

    # --- calls from the main page ---
    def boot(self):
        d = dict(self._prefs)
        d.pop("favs", None)
        d.update(version=VERSION, engine=getattr(getattr(self._yt, "version", None), "__version__", "?"),
                 ffmpeg=bool(find_tool("ffmpeg")), deno=bool(find_tool("deno")),
                 media=self._media.base if self._media else "", mini_ok=self._mini is not None,
                 accounts=self._hub is not None,
                 tray_ok=bool(self._tray is not None and self._tray.ok),
                 default_music=self.default_music_dir(), dbg=dbg_count())
        return d

    def tray_ok(self):
        return bool(self._tray is not None and self._tray.ok)

    # --- Debug button: everything that went wrong, in one report ---
    def dbg_note(self, src, msg, stack="", level="error"):
        """An error of the page (main window or mini player) reaches the collector. Floods are dropped."""
        return note_page_error(src, msg, stack, level)

    def dbg_state(self):
        return {"errors": dbg_count(), "dir": DBG_DIR, "last": os.path.basename(self._dbg_last)}

    def dbg_report(self, ui=None):
        """Builds the report (errors, page, system, state, logs), saves it in the Debug folder and copies it to the
        clipboard. Returns the text too, so the page can show it and copy it by itself if the clipboard was busy."""
        try:
            text = dbg_redact(dbg_build(self, ui))
            os.makedirs(DBG_DIR, exist_ok=True)
            name = time.strftime("resona-debug-%Y%m%d-%H%M%S.txt")
            path = os.path.join(DBG_DIR, name)
            with open(path, "w", encoding="utf-8-sig", newline="\r\n" if IS_WIN else "\n") as f:
                f.write(text)
            self._dbg_last = path
            dbg_prune()
            return {"ok": True, "name": name, "text": text, "bytes": len(text.encode("utf-8")),
                    "copied": copy_to_clipboard(text), "errors": dbg_count()}
        except Exception as e:
            note_exc("debug report", e)
            return {"ok": False, "error": clean_err(e)}

    def dbg_open(self, target="file"):
        """Shows the newest report in Explorer (target 'file') or opens the Debug folder."""
        try:
            os.makedirs(DBG_DIR, exist_ok=True)
            p = self._dbg_last
            if IS_WIN:
                if target == "file" and p and os.path.exists(p):
                    subprocess.Popen('explorer /select,"%s"' % p)
                else:
                    os.startfile(DBG_DIR)  # noqa: S606
            else:
                subprocess.Popen(["xdg-open", DBG_DIR])
            return True
        except Exception as e:
            note_exc("debug open", e, "warn")
            return False

    def dbg_clear(self):
        dbg_clear()
        return 0

    def set_pref(self, key, value):
        v = clean_pref(key, value)
        self._prefs[key] = v
        save_settings(self._prefs)
        if key == "tray":
            self._tray_sync()
        if key == "smtc":
            if v:
                self._smtc.start()
            else:
                self._smtc.push(None)
        if key == "mini":
            if not v:
                self._mini_hide()
            elif self._minimized and self._has_track and not self._mini_hidden_by_user:
                self._mini_show()
        return v

    def _smtc_cmd(self, name, value):
        """A button of the Windows media flyout / keyboard / another app: handled by the page."""
        if self._win is not None:
            try:
                self._win.evaluate_js("smtcCmd(%s,%s)" % (json.dumps(name), json.dumps(value)))
            except Exception:
                pass

    def smtc_update(self, d):
        """The page tells Windows what is playing: {id, title, artist, album, cover, dur, pos, playing} or None."""
        if not self._prefs["smtc"]:
            return
        if d:
            d = {"id": str(d.get("id", "")), "title": str(d.get("title") or "")[:200], "artist": str(d.get("artist") or "")[:200],
                 "album": str(d.get("album") or "Resona")[:200], "cover": str(d.get("cover") or ""),
                 "dur": float(d.get("dur") or 0), "pos": float(d.get("pos") or 0), "playing": bool(d.get("playing"))}
        self._smtc.push(d or None)

    def pick_folder(self):
        r = self._win.create_file_dialog(webview_folder_dialog())
        if not r:
            return None
        return self.set_pref("folder", r[0])

    def open_folder(self):
        self._open_dir(self._prefs["folder"])

    def _open_dir(self, folder):
        try:
            if IS_WIN:
                os.makedirs(folder, exist_ok=True)
                os.startfile(folder)  # noqa: S606
            elif os.path.isdir(folder):
                subprocess.Popen(["xdg-open", folder])
        except OSError:
            pass

    def default_music_dir(self):
        p = os.path.join(os.path.expanduser("~"), "Music")
        return p if os.path.isdir(p) else ""

    # --- libraries ---
    def scan(self, kind):
        """Starts (or refreshes) the scan of 'dl' (the songs Resona downloaded) or 'my' (the My Music folders)."""
        files = None
        if kind == "dl":
            with self._dl_lock:
                files = list(self._dls)
            folders, recursive = [], False
        elif kind == "my":
            folders, recursive = [d for d in self._prefs["music_dirs"] if os.path.isdir(d)], True
        else:
            return {"ok": False}
        r = self._lib.scan(kind, folders, recursive, files=files)
        r.update(ok=True, dirs=folders, missing=[d for d in self._prefs["music_dirs"] if not os.path.isdir(d)]
                 if kind == "my" else [])
        return r

    def add_music_folder(self, path=None):
        if not path:
            r = self._win.create_file_dialog(webview_folder_dialog())
            if not r:
                return None
            path = r[0]
        dirs = list(self._prefs["music_dirs"])
        if path not in dirs:
            dirs.append(path)
        return self.set_pref("music_dirs", dirs)

    def remove_music_folder(self, path):
        return self.set_pref("music_dirs", [d for d in self._prefs["music_dirs"] if d != path])

    def toggle_fav(self, fid):
        if self._hub is not None and self._hub.is_remote(fid):   # a track from an account: favorite by service id
            key = self._hub.key_of(fid)
            favs = list(self._prefs["favs"])
            on = key not in favs
            self.set_pref("favs", favs + [key] if on else [f for f in favs if f != key])
            return on
        p = self._path(fid)
        if not p:
            return None
        key, base = path_key(p), os.path.basename(p)
        favs = list(self._prefs["favs"])
        on = key not in favs and base not in favs
        if on:
            favs.append(key)
        else:
            favs = [f for f in favs if f not in (key, base)]
        self.set_pref("favs", favs)
        return on

    def played(self, fid):
        p = self._path(fid)
        if not p:
            return None
        c, _ = self._plays.get(path_key(p), (0, 0))
        self._plays[path_key(p)] = (c + 1, int(time.time()))
        self._save_plays()
        return c + 1

    # --- accounts: SoundCloud / YouTube Music ---
    def _svc(self, fn):
        if self._hub is None:
            return {"ok": False, "error": "Accounts are not available in this installation."}
        try:
            r = fn(self._hub)
            return r if isinstance(r, dict) else {"ok": True}
        except Exception as e:
            log("accounts: " + repr(e))
            note_exc("accounts", e, "warn" if getattr(e, "auth", False) else "error")
            return {"ok": False, "error": svc_clean(e), "auth": bool(getattr(e, "auth", False))}

    def svc_list(self):
        return self._svc(lambda h: {"ok": True, "items": h.statuses()})

    def svc_login(self, sid, plain=False):
        """Starts the sign-in. The result arrives later through ui.svcDone(sid, status, error).
        plain=True: use the normal browser window (the other one can be refused by Google)."""
        def go(h):
            p = h.provider(sid)
            if plain:
                p.use_plain()
            r = p.login(lambda st, err: self._js("svcDone", sid, st, err), note=lambda m: self._js("svcMode", sid, m))
            # mode: 'window' / 'browser' = Resona notices the sign-in by itself, 'manual' = the user pastes it
            return {"ok": True, "mode": r.get("mode") or "browser"}
        return self._svc(go)

    def svc_cancel(self, sid):
        def go(h):
            p = h.provider(sid)
            p.cancel_login()
            return {"ok": True}
        return self._svc(go)

    def svc_login_manual(self, sid, text):
        def go(h):
            p = h.provider(sid)
            p.cancel_login()        # a browser window that is still being watched is not needed any more
            p.login_manual(text)
            return {"ok": True, "status": p.status()}
        return self._svc(go)

    def svc_accounts(self, sid):
        """Google accounts available in the saved sign-in (YouTube Music): [{index, name, handle, current}]."""
        def go(h):
            p = h.provider(sid)
            if not hasattr(p, "accounts"):
                return {"ok": False, "error": "This service has a single account."}
            return {"ok": True, "items": p.accounts()}
        return self._svc(go)

    def svc_pick_account(self, sid, index):
        def go(h):
            p = h.provider(sid)
            if not hasattr(p, "pick_account"):
                return {"ok": False, "error": "This service has a single account."}
            p.pick_account(index)
            return {"ok": True, "status": p.status()}
        return self._svc(go)

    def svc_logout(self, sid):
        def go(h):
            p = h.provider(sid)
            p.logout()
            return {"ok": True, "status": p.status()}
        return self._svc(go)

    def svc_collections(self, sid):
        return self._svc(lambda h: {"ok": True, "items": h.provider(sid).collections()})

    def svc_tracks(self, sid, coll, offset=0):
        def go(h):
            page = h.provider(sid).tracks(str(coll), max(0, int(offset)))
            favs = set(self._prefs["favs"])
            for t in page["tracks"]:
                t["fav"] = 1 if t["key"] in favs else 0
            return {"ok": True, **page}
        return self._svc(go)

    def svc_open(self, rid):
        m = self._hub.meta(rid) if self._hub else None
        if m and str(m.get("web", "")).startswith("http"):
            return open_in_browser(m["web"])
        return False

    def svc_warm(self, ids):
        if self._hub and isinstance(ids, list):
            self._hub.warm([i for i in ids[:6] if isinstance(i, str) and re.fullmatch(r"[0-9a-f]{16}", i)])
        return True

    def svc_error(self, rid):
        return self._hub.error_of(rid) if self._hub else ""

    def reveal(self, fid):
        p = self._path(fid)
        if not p:
            return False
        try:
            if IS_WIN:
                subprocess.Popen(f'explorer /select,"{os.path.normpath(p)}"')
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(p)])
            return True
        except OSError:
            return False

    def cache_info(self):
        return {"mb": cache_size_mb(CACHE_DIR)}

    def clear_cache(self):
        n = 0
        try:
            for e in os.scandir(CACHE_DIR):
                if e.is_file() and e.name != "meta.json":
                    try:
                        os.remove(e.path)
                        n += 1
                    except OSError:
                        pass
        except OSError:
            pass
        return {"removed": n, "mb": cache_size_mb(CACHE_DIR)}

    # --- mini player ---
    def mini_boot(self):
        return {"media": self._media.base if self._media else "", "state": self._mini_state,
                "theme": self._prefs["theme"]}

    def mini_push(self, state):
        """Called by the main page whenever what the mini player shows changes."""
        if not isinstance(state, dict):
            return
        self._mini_state = state
        self._has_track = bool(state.get("has"))
        if self._tray is not None:
            if not state.get("has"):
                tip = "Resona"
            else:
                tip = f"{state.get('artist', '')} - {state.get('title', '')}".strip(" -")
                if not state.get("playing"):
                    tip += " (paused)"
            self._tray.title(tip)
        if self._mini_vis:
            self._mini_js("set", state)

    def mini_cmd(self, cmd):
        """Commands from the mini player: toggle, prev, next, fav, mute, seek:<0..1>, vol:<0..1>, volsave:<0..1>, restore, dismiss."""
        cmd = str(cmd)
        if cmd == "restore":
            self._restore_main()
        elif cmd == "dismiss":
            self._mini_hidden_by_user = True
            self._mini_hide()
        elif re.fullmatch(r"(toggle|prev|next|fav|mute|seek:[0-9.]+|vol:[0-9.]+|volsave:[0-9.]+)", cmd):
            self._js("miniCmd", cmd)

    def _restore_main(self):
        self._mini_hide()
        self._minimized = False
        if self._win is not None:
            try:
                self._win.restore()
            except Exception:
                pass
            if IS_WIN:
                hwnd = _find_window(TITLE, 2)
                if hwnd:
                    _show_window(hwnd, 9)  # SW_RESTORE
                    _set_foreground(hwnd)

    def _mini_js(self, fn, *args):
        if self._mini is not None:
            try:
                self._mini.evaluate_js(f"mini.{fn}({','.join(json.dumps(a) for a in args)})")
            except Exception:
                pass

    def prepare_mini(self):
        """Once at start-up (the mini window is still hidden): no taskbar button, rounded corners."""
        if not IS_WIN or self._mini is None:
            return
        try:
            hwnd = _find_window(MINI_TITLE, 100)
            if hwnd:
                self._mini_hwnd = hwnd
                _tool_window(hwnd)
                try:
                    _round_corners(hwnd)
                except Exception:
                    pass
        except Exception as e:
            log("mini prepare failed: " + repr(e))

    def _mini_show(self):
        if self._mini is None or self._mini_vis:
            return
        self._mini_vis = True
        prev = _foreground() if IS_WIN else None
        # Let pywebview/WinForms show the window: showing it with a bare Win32 call leaves the WebView2
        # control "invisible" to Chromium, and the page stays black.
        try:
            self._mini.show()
        except Exception as e:
            log("mini show failed: " + repr(e))
        if IS_WIN:
            try:
                hwnd = self._mini_hwnd = _find_window(MINI_TITLE, 20)
                if hwnd:
                    _tool_window(hwnd)
                    x, y, w, h = _mini_placement(hwnd, self._prefs["mini_rect"])
                    _place_window(hwnd, x, y, w, h)
                    if prev and prev != hwnd:  # showing a window activates it: give the focus back to what the user was using
                        _set_foreground(prev)
            except Exception as e:
                log("mini placement failed: " + repr(e))
        self._mini_js("set", self._mini_state)
        self._js("miniVisible", True)

    # --- moving and resizing the frameless mini window (done natively: no dependence on the web view) ---
    def mini_drag(self, mode):
        """Called by the mini page on mouse-down on its body (move) or on an edge / corner (resize)."""
        if not IS_WIN or self._mini is None or str(mode) not in DRAG_MODES or self._drag_lock.locked():
            return False
        threading.Thread(target=self._drag_loop, args=(str(mode),), daemon=True).start()
        return True

    def _drag_loop(self, mode):
        with self._drag_lock:
            try:
                hwnd = self._mini_hwnd or _find_window(MINI_TITLE, 5)
                if not hwnd:
                    return
                r0, p0, dpi = _window_rect(hwnd), _cursor_pos(), _dpi_of(hwnd)
                work = _work_area_at(p0[0], p0[1])
                lim = (round(MINI_MIN[0] * dpi / 96), round(MINI_MIN[1] * dpi / 96),
                       work[2] - work[0], work[3] - work[1])
                last = r0
                while _primary_down():
                    px, py = _cursor_pos()
                    nr = drag_rect(mode, r0, px - p0[0], py - p0[1], lim)
                    if nr != last:
                        _place_window(hwnd, *nr, show=False)
                        last = nr
                    time.sleep(0.008)
                if last != r0:
                    x, y, w, h = last
                    self.set_pref("mini_rect", [x, y, round(w * 96 / dpi), round(h * 96 / dpi)])
            except Exception as e:
                log("mini drag failed: " + repr(e))

    def mini_reset(self):
        """Back to the default size and corner (settings button)."""
        self.set_pref("mini_rect", [])
        if self._mini_vis and IS_WIN and self._mini_hwnd:
            try:
                _place_window(self._mini_hwnd, *_mini_placement(self._mini_hwnd, []))
            except Exception as e:
                log("mini reset failed: " + repr(e))
        return True

    def _mini_hide(self):
        if self._mini is None or not self._mini_vis:
            return
        self._mini_vis = False
        try:
            self._mini.hide()
        except Exception:
            pass
        self._js("miniVisible", False)

    def on_minimized(self):
        self._minimized = True
        sync_page_visible(self._win)
        if self._prefs["mini"] and self._has_track and not self._mini_hidden_by_user:
            self._mini_show()

    def on_restored(self):
        self._minimized = False
        sync_page_visible(self._win)
        self._mini_hidden_by_user = False
        self._mini_hide()

    def on_closed(self):
        self._quitting = True
        if self._tray is not None:
            self._tray.stop()
            self._tray = None
        if self._mini is not None:
            try:
                self._mini.destroy()
            except Exception:
                pass

    # --- engine ---
    def cancel(self):
        self._cancel.set()

    # --- tray icon ---
    def _tray_sync(self):
        want = bool(self._prefs["tray"]) and IS_WIN
        if want and self._tray is None:
            self._tray = Tray(self, os.path.join(HOME, "icon.png"))
            if not self._tray.start():
                self._tray = None
        elif not want and self._tray is not None:
            self._tray.stop()
            self._tray = None

    def tray_show(self):
        w = self._win
        if w is None:
            return
        for fn in ("show", "restore"):
            try:
                getattr(w, fn)()
            except Exception:
                pass
        if IS_WIN:
            hwnd = _find_window(TITLE, 2)
            if hwnd:
                _show_window(hwnd, 9)
                _set_foreground(hwnd)
        self._minimized = False
        self._mini_hide()
        sync_page_visible(w)

    def tray_quit(self):
        self._quitting = True
        if self._tray is not None:
            self._tray.stop()
            self._tray = None
        try:
            self._win.destroy()
        except Exception:
            pass

    def on_closing(self):
        """Closing the window: with «keep playing in the tray» the window only hides. Returning False cancels."""
        if self._quitting or not (self._prefs["tray"] and self._prefs["close_tray"] and self._tray and self._tray.ok):
            return True
        try:
            self._win.hide()
            self._mini_hide()
            return False
        except Exception:
            return True

    # --- updates: yt-dlp and Resona itself ---
    def _engine_version(self):
        return getattr(getattr(self._yt, "version", None), "__version__", "?")

    def upd_status(self):
        return {"engine": self._engine_version(), "engine_new": self._upd_engine, "app": VERSION,
                "app_new": self._upd_app, "ready": bool(self._upd_file and os.path.isfile(self._upd_file)),
                "busy": self._upd_busy, "source": self._prefs["update_url"]}

    def _push_upd(self):
        self._js("updState", self.upd_status())

    def update_engine(self, auto=False):
        """Looks for a newer yt-dlp on PyPI and installs it (it is used after the next start)."""
        def work():
            with self._upd_lock:
                self._upd_busy = "engine"
                self._push_upd()
                try:
                    cur = self._engine_version()
                    new = newer_on_pypi(cur, self._get_json)
                    self._prefs["ytdlp_check"] = time.time()
                    save_settings(self._prefs)
                    if not new:
                        if not auto:
                            self._js("toast", f"yt-dlp is up to date ({cur}).", "ok")
                        return
                    subprocess.run([python_exe(), "-m", "pip", "install", "-U", "--disable-pip-version-check",
                                    "yt-dlp[default]", "yt-dlp-ejs"], check=True, creationflags=NO_WINDOW,
                                   stdin=subprocess.DEVNULL, capture_output=True)
                    self._upd_engine = new
                    self._js("toast", f"yt-dlp {new} installed. Restart Resona to use it.", "ok")
                except Exception as e:
                    if not auto:
                        self._js("toast", "Update failed: " + clean_err(e), "err")
                    note_exc("update · yt-dlp", e)
                    log("yt-dlp update: " + str(e))
                finally:
                    self._upd_busy = ""
                    self._push_upd()
        threading.Thread(target=work, daemon=True).start()
        return True

    def upd_check(self, auto=False):
        """Asks the update source (Settings > Updates) whether a newer Resona exists; downloads it when asked to."""
        def work():
            with self._upd_lock:
                src = self._prefs["update_url"]
                if not src:
                    if not auto:
                        self._js("toast", "Add the update address first (Settings > Updates).", "err")
                    return
                self._upd_busy = "check"
                self._push_upd()
                try:
                    man = check_app_update(src, VERSION, self._get_json)
                    self._prefs["upd_check"] = time.time()
                    save_settings(self._prefs)
                    self._upd_app = man
                    if not man:
                        if not auto:
                            self._js("toast", f"Resona {VERSION} is the latest version.", "ok")
                        return
                    if auto and self._prefs["auto_app"]:
                        self._fetch_installer(man)
                    elif not auto:
                        self._js("toast", f"Resona {man['version']} is available.", "ok")
                except Exception as e:
                    if not auto:
                        self._js("toast", "Could not check for updates: " + clean_err(e), "err")
                    note_exc("update · check", e, "warn")
                    log("app update check: " + str(e))
                finally:
                    self._upd_busy = ""
                    self._push_upd()
        threading.Thread(target=work, daemon=True).start()
        return True

    def _fetch_installer(self, man):
        dest = os.path.join(HOME, "update", "Resona-Setup.exe")
        self._upd_busy = "download"
        last = [-1]

        def prog(p):
            if p != last[0] and p % 5 == 0:
                last[0] = p
                self._js("updProgress", p)
        download_installer(man["url"], man.get("sha256", ""), dest, prog)
        self._upd_file = dest
        self._js("toast", f"Resona {man['version']} is ready. Open Settings > Updates to restart into it.", "ok")

    def upd_install(self):
        """Runs the downloaded installer silently; it closes Resona, replaces the files and starts the new version."""
        def work():
            try:
                if not (self._upd_file and os.path.isfile(self._upd_file)):
                    if not self._upd_app:
                        self._js("toast", "There is no update to install.", "err")
                        return
                    with self._upd_lock:
                        self._fetch_installer(self._upd_app)
                self._run_installer(self._upd_file)
                self._js("toast", "Updating Resona…", "ok")
                time.sleep(1.0)
                self.tray_quit()
            except Exception as e:
                note_exc("update · install", e)
                self._js("toast", "Update failed: " + clean_err(e), "err")
            finally:
                self._upd_busy = ""
                self._push_upd()
        threading.Thread(target=work, daemon=True).start()
        return True

    @staticmethod
    def _spawn_installer(path):
        flags = (0x00000008 | 0x00000200) if IS_WIN else 0     # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen([path, "/S", "/nodesktop", "/launch"], creationflags=flags, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def start_background(self):
        """Started once the window is up: tray icon, Windows media controls and the quiet update checks (a day apart for yt-dlp)."""
        self._tray_sync()
        if self._prefs["smtc"]:
            self._smtc.start()

        def loop():
            time.sleep(25)
            while not self._quitting:
                try:
                    now = time.time()
                    if self._prefs["auto_ytdlp"] and now - self._prefs["ytdlp_check"] > 86400:
                        self.update_engine(auto=True)
                    if self._prefs["update_url"] and now - self._prefs["upd_check"] > 6 * 3600:
                        self.upd_check(auto=True)
                except Exception as e:
                    log("update loop: " + str(e))
                time.sleep(3600)
        threading.Thread(target=loop, daemon=True).start()

    def _vopts(self, over=None):
        p = self._prefs
        o = {"res": p["vid_res"], "fmt": p["vid_fmt"], "audio": bool(p["vid_audio"])}
        for k, vv in (over or {}).items():
            if k in o:
                o[k] = clean_pref("vid_" + {"res": "res", "fmt": "fmt", "audio": "audio"}[k], vv)
        return o

    def _begin(self, video=None):
        """Common to every download request: checks the tools and the folder and opens a burst of downloads when the
        pool is idle. Returns (error, snapshot of the settings, was it busy). video: None for music, or the video options."""
        if not find_tool("ffmpeg"):
            return "FFmpeg not found: restart Resona.exe (or run install.bat).", None, False
        folder = self._prefs["vid_folder"] if video else self._prefs["folder"]
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            return "Invalid folder: " + clean_err(e), None, False
        with self._q_lock:
            busy = self._dl_busy()
            if busy and self._cancel.is_set():
                return "Cancelling… try again in a moment.", None, True
            if not busy:
                self._cancel.clear()
                self._q_done = self._q_fail = 0
                self._q_started = True
                self._q_folder = folder
            self._q_plan += 1
        p = self._prefs
        return None, (folder, p["fmt"], p["q"], p["square"], video), busy

    def _dl_busy(self):                       # the caller holds _q_lock
        return bool(self._q_plan or self._q or self._q_run or self._q_workers)

    def start(self, lines, mode=None):
        mode = mode if mode in ("music", "video") else self._prefs["mode"]
        err, snap, busy = self._begin(self._vopts() if mode == "video" else None)
        if err:
            return {"ok": False, "error": err}
        threading.Thread(target=self._plan_run, args=(list(lines), snap, not busy), daemon=True).start()
        return {"ok": True, "busy": busy}

    def svc_download(self, rid, mode="music", vopts=None):
        """Downloads one track of SoundCloud / YouTube Music; as a song it lands in Downloaded like any other,
        as a video (mode='video') in the Video tab."""
        m = self._hub.meta(rid) if (self._hub and isinstance(rid, str) and re.fullmatch(r"[0-9a-f]{16}", rid)) else None
        if not m:
            return {"ok": False, "error": "This track is not in the list any more. Open it again from Accounts."}
        video = mode == "video"
        if video and m["svc"] == "soundcloud":
            return {"ok": False, "error": "SoundCloud tracks have no video. Download it as a song."}
        try:
            vo = self._vopts(vopts if isinstance(vopts, dict) else None) if video else None
        except ValueError:
            return {"ok": False, "error": "Invalid video options."}
        err, snap, busy = self._begin(vo)
        if err:
            return {"ok": False, "error": err}
        label = f"{m['artist']} - {m['title']}" if m["artist"] else m["title"]

        def where():
            if video and m["svc"] == "ytmusic":
                return "https://www.youtube.com/watch?v=" + m["nid"]
            return self._hub.download_target(rid)[1]
        job = Job(label, None, None,
                  resolve=where, notify=True, key=f"{m['svc']}:{m['nid']}" + (":v" if video else ""), rid=rid)
        threading.Thread(target=self._plan_run, args=([], snap, False, [job]), daemon=True).start()
        return {"ok": True, "busy": busy}

    def _plan_run(self, lines, snap, first, jobs=None):
        try:
            if jobs is None:
                if first:
                    self._js("phase", "Reading links…")
                jobs = self._plan(lines)
                if not jobs:
                    self._js("toast", "No valid link found.", "err")
            self._enqueue(jobs, snap)
        except Exception as e:
            self._js("toast", "Error: " + clean_err(e, "download · reading links"), "err")
        finally:
            with self._q_lock:
                self._q_plan -= 1
            self._spawn()
            self._maybe_done()

    def _count(self, good):
        with self._q_lock:
            if good:
                self._q_done += 1
            else:
                self._q_fail += 1

    def _enqueue(self, jobs, snap):
        for job in jobs:
            with self._q_lock:
                self._q_seq += 1
                i = self._q_seq
                dup = bool(job.key) and job.key in self._q_keys and not job.error
                if job.key and not dup and not job.error:
                    self._q_keys.add(job.key)
            self._js("add", i, job.label)
            if dup or job.error:
                self._count(False)
                self._js("state", i, False, "Already in the queue" if dup else job.error)
                continue
            with self._q_lock:
                self._q.append((i, job, snap))
            self._spawn()

    def _spawn(self):
        with self._q_lock:
            n = max(1, int(self._prefs.get("parallel", 3)))
            while self._q_workers < n and len(self._q) > self._q_workers - self._q_run:
                self._q_workers += 1
                threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        while True:
            with self._q_lock:
                if not self._q or self._q_workers > max(1, int(self._prefs.get("parallel", 3))):
                    self._q_workers -= 1
                    break
                i, job, snap = self._q.popleft()
                self._q_run += 1
            try:
                self._run_job(i, job, snap)
            except Exception as e:                 # a bad job must never stop the pool
                self._count(False)
                self._js("state", i, False, clean_err(e, "download · worker"))
            finally:
                with self._q_lock:
                    self._q_run -= 1
                    self._q_keys.discard(job.key)
        self._maybe_done()

    def _maybe_done(self):
        with self._q_lock:
            if self._dl_busy() or not self._q_started:
                return
            self._q_started = False
            done, fail, folder = self._q_done, self._q_fail, self._q_folder
        self._prog_flush()
        cancelled = self._cancel.is_set()
        self._js("done", done, fail, cancelled, folder)
        if done and not cancelled and self._prefs["open_when_done"]:
            self._open_dir(folder)

    def _run_job(self, i, job, snap):
        folder, fmt, q, square, video = snap
        saved = False
        try:
            if self._cancel.is_set():
                self._count(False)
                self._js("state", i, False, "Cancelled")
                return
            self._js("active", i)
            if job.resolve:
                job.target = job.resolve()
            if video:
                path = self._download_video(job, i, folder, video)
            else:
                path = self._download(job, i, folder, fmt, q, square)
            self._count(True)
            saved = True
            self._js("state", i, True, "Done")
            if video:
                if path and os.path.isfile(path):
                    self._js("meta", i, os.path.splitext(os.path.basename(path))[0], "Video · " + os.path.splitext(path)[1][1:].upper())
                    self._js("vidAdded", os.path.basename(path))
                    if job.notify:
                        self._js("toast", "Saved as a video. It is in the Video tab.", "ok")
            elif path and os.path.isfile(path):
                self._dl_add(path)
                t = read_track(path)
                if self._media:
                    self._media.register(path)
                self._js("meta", i, t["title"], t["artist"])
                self._js("cover", i, t["id"], t["file"])
                if job.notify:
                    self._js("toast", f"Saved: {t['title']}. It is in Downloaded.", "ok")
        except self._yt.utils.DownloadCancelled:
            self._count(False)
            self._js("state", i, False, "Cancelled")
        except Exception as e:
            self._count(False)
            self._js("state", i, False, clean_err(e, f"download · {job.label[:70]} · {str(job.target or '')[:110]}"))
        finally:
            if job.rid:
                self._js("trackDone", job.rid, saved)

    # --- processing ---
    def _expand(self, url):
        """One link → one or more jobs (playlists become one job per track)."""
        opts = {"quiet": True, "no_warnings": False, "noplaylist": True, "skip_download": True,
                "extract_flat": "in_playlist", "logger": _Quiet()}
        try:
            with self._yt.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as e:
            return [Job(url, None, error=clean_err(e, f"link · {url[:140]}"))]
        if not info:
            return [Job(url, None, error="Link not recognised")]
        if info.get("entries") is None:
            return [Job(info.get("title") or url, url)]
        jobs = []
        for e in info["entries"]:
            if not e:
                continue
            u = e.get("webpage_url") or e.get("url")
            if u and not u.startswith("http") and e.get("id") and "youtube" in (e.get("ie_key") or "").lower():
                u = f"https://www.youtube.com/watch?v={e['id']}"
            if u:
                jobs.append(Job(e.get("title") or u, u))
        return jobs or [Job(info.get("title") or url, None, error="The playlist is empty")]

    def _plan(self, lines):
        jobs = []
        for line in lines:
            line = (line or "").strip()
            if not line:
                continue
            urls = URL_RE.findall(line)
            if not urls:
                jobs.append(Job(line[:80], None, error="Not a link"))
                continue
            for url in urls:
                m = SPOTIFY_RE.search(url)
                if not m:
                    jobs.extend(self._expand(url))
                    continue
                try:
                    for artist, title in spotify_tracks(*m.groups()):
                        label = f"{artist} - {title}" if artist else title
                        jobs.append(Job(label, f"ytsearch1:{label} audio", (artist, title)))
                except Exception as e:
                    jobs.append(Job(url, None, error="Spotify: " + clean_err(e, f"spotify · {url[:140]}")))
        return jobs

    def _prog_push(self, i, pct, speed):
        """Progress of all running downloads is sent to the page together, four times a second."""
        with self._pg_lock:
            self._pg[i] = (pct, speed)
            if self._pg_timer:
                return
            self._pg_timer = threading.Timer(0.25, self._prog_flush)
            self._pg_timer.daemon = True
            self._pg_timer.start()

    def _prog_flush(self):
        with self._pg_lock:
            items = [[i, p, sp] for i, (p, sp) in self._pg.items()]
            self._pg.clear()
            self._pg_timer = None
        if items:
            self._js("progressMany", items)

    def _hooks(self, i):
        st = {"t": 0.0}

        def on_progress(d):
            if self._cancel.is_set():
                raise self._yt.utils.DownloadCancelled()
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                now = time.monotonic()
                if total and now - st["t"] > 0.2:
                    st["t"] = now
                    speed = d.get("speed")
                    self._prog_push(i, min(99, int(d.get("downloaded_bytes", 0) * 100 / total)),
                                    f"{speed / 1048576:.1f} MB/s" if speed else "")
            elif d.get("status") == "finished":
                self._js("note", i, "Download finished…")

        def on_pp(d):
            if d.get("status") == "started" and d.get("postprocessor") in _PP_TEXT:
                self._js("note", i, _PP_TEXT[d["postprocessor"]])
        return on_progress, on_pp

    def _square_pp(self, ydl):
        class SquareCover(self._yt.postprocessor.PostProcessor):
            def run(self, info):
                for t in info.get("thumbnails") or []:
                    p = t.get("filepath")
                    if p and os.path.isfile(p):
                        try:
                            crop_square(p)
                        except Exception:
                            pass
                return [], info
        return SquareCover(ydl)

    def _download_video(self, job, i, folder, vo):
        """Downloads one video (best quality up to the chosen resolution) and returns its path."""
        target = job.target
        if job.meta and isinstance(target, str) and target.startswith("ytsearch1:"):
            target = target[:-len(" audio")] + " official video" if target.endswith(" audio") else target
        ffdir = os.path.dirname(find_tool("ffmpeg"))
        on_progress, on_pp = self._hooks(i)
        fmt_sel, sort = video_format_args(vo)
        cont = vo.get("fmt", "mp4")
        pps = [{"key": "FFmpegMetadata", "add_metadata": True}]
        thumb = cont in ("mp4", "mkv")
        if thumb:
            pps.insert(0, {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"})
            pps.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})
        opts = {
            "format": fmt_sel, "format_sort": sort, "merge_output_format": cont,
            "paths": {"home": folder},
            "outtmpl": {"default": "%(title).150s [%(height)sp].%(ext)s" if vo.get("res") == "best" else "%(title).150s.%(ext)s",
                        "pl_thumbnail": ""},
            "noplaylist": True, "writethumbnail": thumb, "windowsfilenames": IS_WIN, "ffmpeg_location": ffdir,
            "postprocessors": pps, "progress_hooks": [on_progress], "postprocessor_hooks": [on_pp],
            "logger": _Quiet(), "quiet": True, "no_warnings": False,
            "retries": 5, "fragment_retries": 5, "socket_timeout": 30, "concurrent_fragment_downloads": 4,
        }
        os.makedirs(folder, exist_ok=True)
        with self._yt.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target, download=True)
        if not info:
            raise RuntimeError("download failed")
        entry = info
        if info.get("entries"):
            entry = next((e for e in info["entries"] if e), info)
        path = None
        for rd in entry.get("requested_downloads") or []:
            path = rd.get("filepath") or path
        return path

    # --- the Video tab: the videos in the video folder ---
    def _vid_folder(self):
        return self._prefs["vid_folder"]

    def vid_list(self):
        """Videos of the video folder (and below it), newest first: [{id, name, ext, size, mtime}]."""
        folder = self._vid_folder()
        out, paths = [], {}
        if os.path.isdir(folder):
            for root, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for fn in files:
                    ext = os.path.splitext(fn)[1].lower()
                    if ext not in VIDEO_EXT:
                        continue
                    p = os.path.join(root, fn)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    fid = track_id(p)
                    paths[fid] = p
                    out.append({"id": fid, "name": os.path.splitext(fn)[0], "ext": ext[1:].upper(), "size": st.st_size,
                                "mtime": int(st.st_mtime)})
        with self._dl_lock:
            self._vids = paths
        out.sort(key=lambda x: x["mtime"], reverse=True)
        return {"ok": True, "items": out, "folder": folder}

    def _vid_path(self, fid):
        with self._dl_lock:
            p = (getattr(self, "_vids", None) or {}).get(fid)
        if p and os.path.isfile(p) and _vid_dirs_ok(p, self._vid_folder()):
            return p
        return None

    def vid_thumb(self, fid):
        """{img: data address of a frame, dur: seconds, res: '1920x1080'} of one video (cached)."""
        p = self._vid_path(fid)
        if not p:
            return {"ok": False}
        try:
            st = os.stat(p)
        except OSError:
            return {"ok": False}
        key = hashlib.sha1(f"{p}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:20]
        jpg, meta = os.path.join(CACHE_DIR, f"vt-{key}.jpg"), os.path.join(CACHE_DIR, f"vt-{key}.json")
        info = {}
        try:
            with open(meta, encoding="utf-8") as f:
                info = json.load(f)
        except (OSError, ValueError):
            info = {}
        if not info:
            info = {"dur": 0, "res": ""}
            ff, fp = find_tool("ffmpeg"), find_tool("ffprobe")
            if fp:
                try:
                    r = subprocess.run([fp, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                        "stream=width,height:format=duration", "-of", "json", p],
                                       capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
                    j = json.loads(r.stdout or "{}")
                    s = (j.get("streams") or [{}])[0]
                    info["dur"] = round(float((j.get("format") or {}).get("duration") or 0), 1)
                    if s.get("width") and s.get("height"):
                        info["res"] = f"{s['width']}x{s['height']}"
                except Exception:
                    pass
            if ff:
                os.makedirs(CACHE_DIR, exist_ok=True)
                at = "0" if info["dur"] and info["dur"] < 6 else "3"
                try:
                    subprocess.run([ff, "-v", "error", "-y", "-ss", at, "-i", p, "-frames:v", "1", "-vf", "scale=480:-2",
                                    "-q:v", "5", jpg], capture_output=True, timeout=40, creationflags=NO_WINDOW)
                except Exception:
                    pass
            try:
                with open(meta, "w", encoding="utf-8") as f:
                    json.dump(info, f)
            except OSError:
                pass
        img = ""
        try:
            with open(jpg, "rb") as f:
                img = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
        except OSError:
            pass
        return {"ok": True, "img": img, "dur": info.get("dur", 0), "res": info.get("res", "")}

    def vid_open(self, fid):
        """Opens a video with the default player of Windows."""
        p = self._vid_path(fid)
        if not p:
            return {"ok": False, "error": "This video is not in the folder any more."}
        try:
            if IS_WIN:
                os.startfile(p)  # noqa: S606
            else:
                subprocess.Popen(["xdg-open", p])
            return {"ok": True}
        except OSError as e:
            return {"ok": False, "error": "Could not open it: " + clean_err(e, "video · open")}

    def vid_reveal(self, fid):
        p = self._vid_path(fid)
        if not p:
            return False
        try:
            if IS_WIN:
                subprocess.Popen(f'explorer /select,"{os.path.normpath(p)}"')
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(p)])
            return True
        except OSError:
            return False

    def vid_delete(self, fid):
        p = self._vid_path(fid)
        if not p:
            return {"ok": False, "error": "This video is not in the folder any more."}
        try:
            os.remove(p)
        except OSError as e:
            return {"ok": False, "error": "Could not delete it: " + clean_err(e, "video · delete")}
        return {"ok": True}

    def vid_folder_open(self):
        self._open_dir(self._vid_folder())

    def pick_vid_folder(self):
        r = self._win.create_file_dialog(webview_folder_dialog())
        if not r:
            return None
        return self.set_pref("vid_folder", r[0])

    def _download(self, job, i, folder, fmt, q, square):
        """Downloads one track and returns the final file path (or None if it cannot be found)."""
        name = safe_name(job.label) if job.meta else None
        outtmpl = (name.replace("%", "%%") if name else "%(title).150s") + ".%(ext)s"
        ffdir = os.path.dirname(find_tool("ffmpeg"))
        on_progress, on_pp = self._hooks(i)
        opts = {
            "format": "bestaudio/best",
            "paths": {"home": folder},
            "outtmpl": {"default": outtmpl, "pl_thumbnail": ""},
            "noplaylist": True,
            "writethumbnail": True,
            "windowsfilenames": IS_WIN,
            "ffmpeg_location": ffdir,
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": fmt,
                 "preferredquality": None if fmt == "flac" else q},
                {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
                {"key": "FFmpegMetadata", "add_metadata": True},
                {"key": "EmbedThumbnail", "already_have_thumbnail": False},
            ],
            "progress_hooks": [on_progress],
            "postprocessor_hooks": [on_pp],
            "logger": _Quiet(), "quiet": True, "no_warnings": False,
            "retries": 5, "fragment_retries": 5, "socket_timeout": 30,
            "concurrent_fragment_downloads": 4,
        }
        with self._yt.YoutubeDL(opts) as ydl:
            if square:
                ydl.add_post_processor(self._square_pp(ydl), when="before_dl")
            info = ydl.extract_info(job.target, download=True)
        if not info:
            raise RuntimeError("download failed")
        entry = info
        if info.get("entries"):
            entry = next((e for e in info["entries"] if e), info)
        path = None
        for rd in entry.get("requested_downloads") or []:
            path = rd.get("filepath") or path
        if not path and name:
            path = os.path.join(folder, f"{name}.{fmt}")
        if job.meta and path:
            tag_file(path, *job.meta)
        return path


def video_format_args(vo):
    """yt-dlp 'format' and 'format_sort' for the chosen resolution / container / sound."""
    res = str(vo.get("res", "best"))
    sort = ["res:" + res] if res != "best" else ["res"]      # the best picture up to the chosen height
    fmt = vo.get("fmt", "mp4")
    if fmt == "mp4":
        sort += ["vcodec:h264", "acodec:aac", "ext"]         # what every player opens, when the site offers it
    elif fmt == "webm":
        sort += ["vcodec:vp9", "acodec:opus"]
    sound = vo.get("audio", True)
    return ("bv*+ba/b" if sound else "bv*/b"), sort


def _vid_dirs_ok(path, folder):
    try:
        return os.path.commonpath([os.path.realpath(path), os.path.realpath(folder)]) == os.path.realpath(folder)
    except ValueError:
        return False


def webview_folder_dialog():
    import webview
    return webview.FileDialog.FOLDER if hasattr(webview, "FileDialog") else webview.FOLDER_DIALOG
