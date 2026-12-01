import os, sys, tempfile, threading, time
from http.cookies import SimpleCookie
import testenv
import svcompat as S
P=F=0
def check(n,c,x=""):
    global P,F
    if c: P+=1; print("  ok  ",n)
    else: F+=1; print("  FAIL",n,x)
class FakeWin:
    def __init__(s,url,closed): s.url=url; s.closed=closed; s.jar=[]; s.cur=url; s.dead=False
    def get_cookies(s): return s.jar
    def get_current_url(s): return s.cur
    def destroy(s): s.dead=True; s.closed()
def sc_cookie(name,val,dom):
    c=SimpleCookie(); c[name]=val; c[name]["domain"]=dom; c[name]["path"]="/"; return c
home=tempfile.mkdtemp(); h=S.Hub(home,os.path.join(home,"c"),None)
made=[]
h.make_window=lambda url,closed: made.append(FakeWin(url,closed)) or made[-1]
sc=h.providers["soundcloud"]; res={}; ev=threading.Event()
sc._get=lambda path,*a,**k: {"id":5,"username":"Tester"}
sc.POLL=0.05
r=sc.login(lambda st,err: (res.update(st=st,err=err),ev.set()))
check("starts in an app window", r["mode"]=="app" and made and made[0].url==sc.LOGIN_URL, r)
time.sleep(0.3); check("still waiting while signed out", not ev.is_set())
made[0].jar=[sc_cookie("oauth_token","2-123456-abcdef","soundcloud.com")]
check("sign-in noticed by itself", ev.wait(8) and res.get("st") and res["st"]["connected"] and res["st"]["user"]=="Tester", res)
time.sleep(0.2); check("window closed afterwards", made[0].dead)
# window closed by the user → an error, not an endless wait
made.clear(); res.clear(); ev.clear()
sc.logout(); sc.login(lambda st,err: (res.update(st=st,err=err),ev.set()))
time.sleep(0.2); made[0].closed()
check("closing the window gives an error to retry", ev.wait(8) and res.get("err") and "closed" in res["err"].lower(), res)
# Google refuses the window and there is no other browser to use → clear error
made.clear(); res.clear(); ev.clear(); sc.REJECT_CHECK=True
S.default_browser=lambda: ("other", None)
sc.login(lambda st,err: (res.update(st=st,err=err),ev.set()))
time.sleep(0.2); made[0].cur="https://accounts.google.com/signin/oauth/v2/rejected?x=1"
check("refused window: clear error", ev.wait(8) and res.get("err") and "refused" in res["err"], res)
print(P,"passed",F,"failed"); sys.exit(1 if F else 0)
