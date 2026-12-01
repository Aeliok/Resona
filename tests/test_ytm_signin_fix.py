import os, sys, tempfile, json
import testenv
import svcompat as S
P=F=0
def check(n,c,x=""):
    global P,F
    if c: P+=1; print("  ok  ",n)
    else: F+=1; print("  FAIL",n,x)
MODE={"m":"ok"}
class Fake:
    def __init__(s,h): s.h=h; s.i=int(h["x-goog-authuser"])
    def get_account_info(s):
        m=MODE["m"]
        if m=="html": raise json.JSONDecodeError("Expecting value","<html>",0)
        if m=="signedout": return {}
        if m=="second": return {"accountName":"Second"} if s.i==1 else {}
        return {"accountName":"Anna"}
home=tempfile.mkdtemp(); h=S.Hub(home,os.path.join(home,"c"),None); y=h.providers["ytmusic"]
y._make=lambda hd: Fake(hd)
CK=[{"name":"SAPISID","value":"x","domain":".youtube.com"},{"name":"SID","value":"y","domain":".youtube.com"}]
y._finish(CK)
hdr=y.cookie_header()
check("cookie header is the plain cookies", hdr == "SAPISID=x; SID=y; __Secure-3PAPISID=x", hdr)
y.save({"cookies":CK+[{"name":"ST-abc","value":"z","domain":".youtube.com"}]})
check("ST-* cookies are not sent", "ST-" not in y.cookie_header(), y.cookie_header())
y._finish(CK)
check("normal sign-in kept", y.status()["user"]=="Anna" and y.connected())
MODE["m"]="second"; y.logout(); y._finish(CK)
check("account behind index 1 is found", y.status()["user"]=="Second" and y.cfg()["authuser"]==1, y.cfg())
for m in ("html","signedout"):
    MODE["m"]=m; y.logout()
    try: y._finish(CK); check(m+": sign-in refused",False)
    except S.ServiceError as e: check(m+": sign-in refused and not kept", not y.connected() and "did not accept" in str(e), str(e))
def boom(): raise json.JSONDecodeError("Expecting value","<html>",0)
try: y._call(boom); check("json error mapped",False)
except S.ServiceError as e: check("web page error is not shown as 'expired'", not isinstance(e,S.AuthError) and "web page" in str(e), str(e))
# SoundCloud hands guests a token too: a token that /me refuses is not kept, and the error is an AuthError
sc=h.providers["soundcloud"]
def refuse(path, *a, **k): raise S.AuthError("SoundCloud session expired. Sign in again.")
sc._get=refuse
try: sc.finish([{"name":"oauth_token","value":"guest-token-123456","domain":".soundcloud.com"}]); check("guest token refused",False)
except S.AuthError: check("guest token refused and not kept", not sc.connected(), sc.cfg())
print(P,"passed",F,"failed"); sys.exit(1 if F else 0)
