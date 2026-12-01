import os, sys, tempfile
import testenv
import svcompat as S
P=F=0
def check(n,c,x=""):
    global P,F
    if c: P+=1; print("  ok  ",n)
    else: F+=1; print("  FAIL",n,x)
ACC=[("Anna Rossi","@anna"),("Anna Lavoro","@lavoro"),]
made=[]
class FakeAPI:
    def __init__(s,h): s.h=h; s.i=int(h["x-goog-authuser"])
    def get_account_info(s):
        if s.i>=len(ACC): raise Exception("HTTP 401 unauthorized")
        return {"accountName":ACC[s.i][0],"channelHandle":ACC[s.i][1]}
home=tempfile.mkdtemp(); h=S.Hub(home,os.path.join(home,"c"),None); y=h.providers["ytmusic"]
def mk(hd): made.append(hd); return FakeAPI(hd)
y._make=mk
y._finish([{"name":"SAPISID","value":"x","domain":".youtube.com"},{"name":"SID","value":"y","domain":".google.com"}])
check("default is the first account", y.status()["user"]=="Anna Rossi" and made[-1]["x-goog-authuser"]=="0", made[-1])
a=y.accounts()
check("both accounts found, first in use", [x["name"] for x in a]==["Anna Rossi","Anna Lavoro"] and a[0]["current"] and not a[1]["current"], a)
y.pick_account(1)
check("second account chosen and remembered", y.cfg()["authuser"]==1 and y.status()["user"]=="Anna Lavoro")
check("requests now use authuser 1", y._api().h["x-goog-authuser"]=="1")
check("current flag moved", [x["current"] for x in y.accounts()]==[False,True])
try: y.pick_account(5); check("missing account refused",False)
except S.ServiceError: check("missing account refused and the first one restored", y.cfg()["authuser"]==0)
y.pick_account(1)
y._finish([{"name":"SAPISID","value":"z","domain":".youtube.com"}])
check("a new sign-in starts again from the first account", y.cfg().get("authuser") in (None,0) and y._api().h["x-goog-authuser"]=="0")
try: y.pick_account("abc"); check("bad index refused",False)
except S.ServiceError: check("bad index refused", True)
print(P,"passed",F,"failed"); sys.exit(1 if F else 0)
