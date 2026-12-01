"""SoundCloud stays connected: the short-lived web token (a JWT) is renewed with the single-use refresh token
before it runs out, after a 401, and in the background. Fake network."""
import base64, json, os, tempfile, time
import testenv  # noqa: F401
import svcompat as S

PASS = FAIL = 0
def check(name, ok, info=""):
    global PASS, FAIL
    if ok: PASS += 1; print("  ok  ", name)
    else: FAIL += 1; print("  FAIL", name, info)

def jwt(exp, cid="webcid"):
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return enc({"alg": "RS256"}) + "." + enc({"exp": exp, "client_id": cid}) + ".sig"

home = tempfile.mkdtemp()
hub = S.Hub(home, os.path.join(home, "cache"), None)
sc = hub.providers["soundcloud"]
sc.client_id = lambda force=False: "cid"
calls = []
state = {"refresh_ok": True, "n": 0, "api401": False}

def fake(url, headers=None, data=None, **k):
    calls.append((url, headers, data))
    if url == S.TOKEN_URL:
        if not state["refresh_ok"]:
            raise S.ServiceError("invalid_grant", 400)
        state["n"] += 1
        return {"access_token": jwt(time.time() + 3600 * 24), "refresh_token": "R%d" % state["n"]}
    if "/me?" in url:
        return {"id": 7, "username": "Aeliok"}
    if state["api401"] and headers and headers["Authorization"] == "OAuth " + state["api401"]:
        raise S.ServiceError("unauthorized", 401)
    return {"collection": [], "next_href": None}
S.http_json = fake

# sign-in through the browser keeps both cookies
old = jwt(time.time() + 3600 * 20)
sc.finish([{"name": "oauth_token", "value": old}, {"name": "oauth_refresh_token", "value": "R0"}, {"name": "x", "value": "y"}])
check("sign-in stores token and refresh token", sc.cfg().get("token") == old and sc.cfg().get("refresh") == "R0", sc.cfg())
check("connected as the user", sc.status()["connected"] and sc.status()["user"] == "Aeliok")

# token still valid: nothing renewed
calls.clear(); sc._get("/me/likes")
check("valid token: no renewal", not any(c[0] == S.TOKEN_URL for c in calls))

# token about to expire: renewed before the request, with the web client id and the refresh token
c = sc.cfg(); c["token"] = jwt(time.time() + 60); sc.save(c); calls.clear()
sc._get("/me/likes")
ren = [c for c in calls if c[0] == S.TOKEN_URL]
check("expiring token: renewed first", len(ren) == 1 and ren[0][2] == {"client_id": "webcid", "grant_type": "refresh_token", "refresh_token": "R0"}, ren)
check("new refresh token stored at once (single use)", sc.cfg().get("refresh") == "R1")
api = [c for c in calls if "likes" in c[0]]
check("the request uses the new token", api and api[0][1]["Authorization"] == "OAuth " + sc.cfg()["token"], api)

# expired a day ago (the old bug): renewed, not disconnected
c = sc.cfg(); c["token"] = jwt(time.time() - 86400); sc.save(c)
sc._get("/me/likes")
check("token expired a day ago: renewed, still connected", sc.status()["connected"] and not sc.expired and sc.cfg()["refresh"] == "R2")

# 401 with a token that should still be valid: renewed once, request repeated
cur = sc.cfg()["token"]; state["api401"] = cur; calls.clear()
sc._get("/me/likes")
check("401: renews and retries", sum(c[0] == S.TOKEN_URL for c in calls) == 1 and sc.cfg()["token"] != cur and not sc.expired)
state["api401"] = False

# the stream uses a fresh token too
c = sc.cfg(); c["token"] = jwt(time.time() + 30); sc.save(c)
t = sc.stream_target({"nid": "5", "web": "https://soundcloud.com/a/b"})
check("stream gets a renewed token", t["opts"]["password"] == sc.cfg()["token"] and sc.cfg()["refresh"] == "R4", sc.cfg())

# network down while renewing: session kept
c = sc.cfg(); c["token"] = jwt(time.time() + 30); sc.save(c); keep = c["token"]
def offline(url, **k): raise S.ServiceError("Network error: offline")
S.http_json = offline
try:
    sc._get("/me/likes"); check("offline: error raised", False)
except S.ServiceError as e:
    check("offline: network error, not 'expired'", not isinstance(e, S.AuthError) and not sc.expired, repr(e))
check("offline: token and refresh kept", sc.cfg()["token"] == keep and sc.cfg()["refresh"])
S.http_json = fake

# refresh refused and token expired: asks to sign in again
state["refresh_ok"] = False
c = sc.cfg(); c["token"] = jwt(time.time() - 10); sc.save(c)
try:
    sc._get("/me/likes"); check("refused: AuthError", False)
except S.AuthError:
    check("refused refresh + expired token: sign in again", sc.expired and sc.status()["expired"])

# old-style tokens (not JWT) are left alone
sc.logout(); state["refresh_ok"] = True; calls.clear()
sc.login_manual("oauth_token=2-123456-789-AbCdEfGhIjKl")
sc._get("/me/likes")
check("old opaque token: never renewed", not any(c[0] == S.TOKEN_URL for c in calls) and sc.cfg()["token"].startswith("2-"))
# pasting both cookies works
sc.login_manual("oauth_token=%s; oauth_refresh_token=RP" % jwt(time.time() + 999))
check("pasted cookies: refresh token kept", sc.cfg().get("refresh") == "RP")

# background keep-alive renews without any request
S.KEEPALIVE = 0.05
c = sc.cfg(); c["token"] = jwt(time.time() + 30); sc.save(c); before = c["token"]
import threading
threading.Thread(target=sc._keepalive, daemon=True).start()
for _ in range(40):
    time.sleep(0.05)
    if sc.cfg()["token"] != before: break
check("background keep-alive renews the token", sc.cfg()["token"] != before)
print(f"{PASS} passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
