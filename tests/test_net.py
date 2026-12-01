import os, sys, ssl, threading, subprocess, tempfile, time
import testenv
import svcompat as S
P=F=0
def check(n,c,x=""):
    global P,F
    if c: P+=1; print("  ok  ",n)
    else: F+=1; print("  FAIL",n,x)
# classification
import requests
check("ssl text is a network error", S._is_network_error(Exception("HTTPSConnectionPool: Max retries exceeded ... SSLError(certificate verify failed)")))
check("OSError is a network error", S._is_network_error(ConnectionError("x")))
check("401 is not", not S._is_network_error(Exception("Server returned HTTP 401: sign in")))
class Fake(S.YouTubeMusic):
    def __init__(s): s.expired=False
y=Fake()
def boom(): raise Exception("HTTPSConnectionPool(host='music.youtube.com'): Max retries exceeded with url: /youtubei/v1/browse (Caused by SSLError(SSLCertVerificationError(1, 'certificate verify failed: unable to get local issuer certificate')))")
try: y._call(boom)
except S.AuthError: check("ssl error NOT shown as expired", False)
except S.ServiceError as e: check("ssl error NOT shown as expired", not y.expired and "Network error" in str(e), str(e))
def auth(): raise Exception("Server returned HTTP 401: Unauthorized, please sign in")
try: y._call(auth)
except S.AuthError: check("real 401 is expired", y.expired)
# a server with an untrusted cert: urllib gives a clear message
d=tempfile.mkdtemp()
subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-keyout",d+"/k.pem","-out",d+"/c.pem","-days","2","-subj","/CN=localhost","-addext","subjectAltName=DNS:localhost"],capture_output=True,check=True)
from http.server import HTTPServer, BaseHTTPRequestHandler
class H(BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.send_header("Content-Length","2"); s.end_headers(); s.wfile.write(b"{}")
    def log_message(s,*a): pass
srv=HTTPServer(("127.0.0.1",0),H)
ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(d+"/c.pem",d+"/k.pem")
srv.socket=ctx.wrap_socket(srv.socket,server_side=True)
threading.Thread(target=srv.serve_forever,daemon=True).start()
try:
    S.http_json(f"https://localhost:{srv.server_address[1]}/",retries=0); check("untrusted cert refused",False)
except S.ServiceError as e:
    check("untrusted cert gives a clear, non-auth error", "certificate" in str(e) and not e.auth and e.status==0, str(e))
# truststore trusts a cert installed in the system store (Linux: SSL_CERT_FILE)
env=dict(os.environ,SSL_CERT_FILE=d+"/c.pem")
code=f"import sys;sys.path.insert(0,{testenv.SRC!r});sys.path.insert(0,{testenv.HERE!r});import svcompat as S;print(S.use_system_certificates());print(S.http_json('https://localhost:{srv.server_address[1]}/',retries=0))"
r=subprocess.run([sys.executable,"-c",code],env=env,capture_output=True,text=True)
check("truststore injection works and a system-trusted cert is accepted", r.stdout.split()[:2]==["True","{}"], r.stdout+r.stderr[-300:])
print(P,"passed",F,"failed"); sys.exit(1 if F else 0)
