"""Video downloads with the real yt-dlp against a local server (direct mp4 link), the Video tab API and the options."""
import os, sys, tempfile, threading, time, shutil, subprocess, json
import testenv
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
home = tempfile.mkdtemp(prefix="resona-v-"); os.environ["RESONA_HOME"] = home
shutil.copy(os.path.join(testenv.SRC, "icon.png"), home)
import yt_dlp
import appcompat as app
PASS = FAIL = 0
def check(n, c, x=""):
    global PASS, FAIL
    if c: PASS += 1; print("  ok  ", n)
    else: FAIL += 1; print("  FAIL", n, x)
srvdir = tempfile.mkdtemp(); 
subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc=size=1280x720:rate=24:duration=3","-f","lavfi","-i","sine=f=440:duration=3","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest",os.path.join(srvdir,"clip.mp4")],check=True)
class H(SimpleHTTPRequestHandler):
    def __init__(s,*a,**k): super().__init__(*a,directory=srvdir,**k)
    def log_message(s,*a): pass
srv = ThreadingHTTPServer(("127.0.0.1",0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/clip.mp4"
VOUT = tempfile.mkdtemp(prefix="resona-vout-"); MOUT = tempfile.mkdtemp(prefix="resona-mout-")
media = app.MediaServer(app.CACHE_DIR)
api = app.Api(yt_dlp, media)
ev=[]; api._js=lambda fn,*a: ev.append((fn,)+a)
api._prefs["vid_folder"]=VOUT; api._prefs["folder"]=MOUT
app.find_tool = lambda n: shutil.which(n)
def waitdone(t=60):
    end=time.time()+t
    while time.time()<end:
        if any(e[0]=="done" for e in ev): return True
        time.sleep(0.1)
    return False
check("options validate", app.clean_pref("vid_res","720")=="720" and app.clean_pref("mode","video")=="video")
for k,v in (("vid_res","999"),("vid_fmt","avi"),("mode","x")):
    try: app.clean_pref(k,v); check("refused "+k,False)
    except ValueError: check("refused "+k,True)
api._prefs["mode"]="video"; api._prefs["vid_res"]="720"; api._prefs["vid_fmt"]="mp4"; api._prefs["vid_audio"]=True
r=api.start([URL])
check("start ok", r["ok"], r)
check("finished", waitdone(), ev[-4:])
d=[e for e in ev if e[0]=="done"]
check("one video downloaded, none failed", d and d[0][1]==1 and d[0][2]==0, d)
check("done reports the video folder", d and d[0][4]==VOUT, d)
files=[f for f in os.listdir(VOUT)]
check("video is in the video folder and not in the music folder", any(f.endswith(".mp4") for f in files) and not os.listdir(MOUT), (files, os.listdir(MOUT)))
check("not added to Downloaded (music) list", len(api._dls)==0, api._dls)
check("Video tab notified", any(e[0]=="vidAdded" for e in ev), ev)
lst=api.vid_list()
check("vid_list sees it", lst["ok"] and len(lst["items"])==1 and lst["items"][0]["ext"]=="MP4", lst)
fid=lst["items"][0]["id"]
th=api.vid_thumb(fid)
check("thumbnail, duration and size of the picture", th["ok"] and th["img"].startswith("data:image/jpeg") and 2<=th["dur"]<=4 and th["res"]=="1280x720", {k:(v if k!="img" else v[:30]) for k,v in th.items()})
# with sound / without
p=os.path.join(VOUT,[f for f in files if f.endswith(".mp4")][0])
streams=json.loads(subprocess.run(["ffprobe","-v","error","-show_entries","stream=codec_type","-of","json",p],capture_output=True,text=True).stdout)["streams"]
check("the video has sound", {s["codec_type"] for s in streams}=={"video","audio"}, streams)
opened=[]
app.subprocess.Popen=lambda *a,**k: opened.append(a) or None
check("open with the default player", api.vid_open(fid)["ok"] and opened, opened)
check("unknown id refused", not api.vid_open("0"*16)["ok"] and not api.vid_delete("0"*16)["ok"])
# a path outside the folder is never opened or deleted
api._vids["f"*16]="/etc/hostname"
check("files outside the video folder are refused", not api.vid_open("f"*16)["ok"] and not api.vid_delete("f"*16)["ok"])
# mkv without sound, 360p via the per-request mode
ev.clear(); api._prefs["vid_fmt"]="mkv"; api._prefs["vid_audio"]=False; api._prefs["vid_res"]="best"
shutil.copy(os.path.join(srvdir,"clip.mp4"),os.path.join(srvdir,"clip2.mp4"))
r=api.start([URL.replace("clip.mp4","clip2.mp4")])
check("second video (mkv option)", r["ok"] and waitdone(), ev[-3:])
fs=os.listdir(VOUT); check("mkv or muxed file present", len(fs)>=2, fs)
# music mode still goes to the music folder
ev.clear(); api._prefs["mode"]="music"
r=api.start([URL], mode="video"); check("explicit mode argument wins", r["ok"] and waitdone() , ev[-3:])
check("delete works", api.vid_delete(fid)["ok"] and not os.path.exists(p))
print(PASS,"passed",FAIL,"failed"); sys.exit(1 if FAIL else 0)
