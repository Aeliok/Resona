import os, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import testenv
import svcompat as S
P=F=0
def check(n,c,x=""):
    global P,F
    if c: P+=1; print("  ok  ",n)
    else: F+=1; print("  FAIL",n,x)
hits=[]
class H(BaseHTTPRequestHandler):
    def log_message(s,*a): pass
    def do_GET(s):
        hits.append(s.path)
        s.send_response(403); s.send_header("Content-Length","0"); s.end_headers()
srv=ThreadingHTTPServer(("127.0.0.1",0),H); PORT=srv.server_address[1]
threading.Thread(target=srv.serve_forever,daemon=True).start()
home=tempfile.mkdtemp(); cache=os.path.join(home,"cache")
class FakeYDL:
    def __init__(s,o): s.o=o; s.cookiejar=None
    def __enter__(s): return s
    def __exit__(s,*a): return False
    def extract_info(s,url,download=True):
        if not s.o.get("skip_download",True):
            p=os.path.join(cache,"rs-x.m4a"); os.makedirs(cache,exist_ok=True); open(p,"wb").write(b"AUDIO")
            return {"requested_downloads":[{"filepath":p}]}
        return {"url":f"http://127.0.0.1:{PORT}/audio","protocol":"https","ext":"m4a","http_headers":{}}
class FakeYT: YoutubeDL=FakeYDL
h=S.Hub(home,cache,FakeYT())
sc=h.providers["soundcloud"]; sc.stream_target=lambda m:{"url":"http://x/y"}
t=h.track("soundcloud","1","Song","Artist")
r=h.open_stream(t["id"])
check("403 twice → the audio is downloaded and served as a file", r[0]=="file" and open(r[1],"rb").read()==b"AUDIO", r)
check("the direct address was tried twice first", hits.count("/audio")==2, hits)
print(P,"passed",F,"failed"); sys.exit(1 if F else 0)
