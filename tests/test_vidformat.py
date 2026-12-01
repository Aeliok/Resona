import sys; import testenv
import yt_dlp, appcompat as app
P=F=0
def check(n,c,x=""):
    global P,F
    if c: P+=1; print("  ok  ",n)
    else: F+=1; print("  FAIL",n,x)
U="http://example.com/x"
fmts=[
 {"format_id":"137","ext":"mp4","vcodec":"avc1.640028","acodec":"none","height":1080,"width":1920,"tbr":4000,"protocol":"https","url":U,"fps":30},
 {"format_id":"248","ext":"webm","vcodec":"vp09","acodec":"none","height":1080,"width":1920,"tbr":2500,"protocol":"https","url":U,"fps":30},
 {"format_id":"313","ext":"webm","vcodec":"vp09","acodec":"none","height":2160,"width":3840,"tbr":9000,"protocol":"https","url":U,"fps":30},
 {"format_id":"136","ext":"mp4","vcodec":"avc1.4d401f","acodec":"none","height":720,"width":1280,"tbr":2000,"protocol":"https","url":U,"fps":30},
 {"format_id":"135","ext":"mp4","vcodec":"avc1.4d401f","acodec":"none","height":480,"width":854,"tbr":1000,"protocol":"https","url":U,"fps":30},
 {"format_id":"140","ext":"m4a","vcodec":"none","acodec":"mp4a.40.2","abr":128,"protocol":"https","url":U},
 {"format_id":"251","ext":"webm","vcodec":"none","acodec":"opus","abr":160,"protocol":"https","url":U},
 {"format_id":"18","ext":"mp4","vcodec":"avc1","acodec":"mp4a","height":360,"width":640,"tbr":500,"protocol":"https","url":U},
]
Q=type("L",(),{"debug":lambda *a:0,"info":lambda *a:0,"warning":lambda *a:0,"error":lambda *a:0})()
def pick(vo, formats=fmts):
    f,s=app.video_format_args(vo)
    with yt_dlp.YoutubeDL({"format":f,"format_sort":s,"quiet":True,"logger":Q}) as y:
        info={"id":"x","title":"t","formats":[dict(x) for x in formats],"extractor":"gen","webpage_url":U}
        proc=y.process_ie_result(info,download=False)
        rf=proc.get("requested_formats") or [proc]
        return [x["format_id"] for x in rf]
for vo,exp in (({"res":"1080","fmt":"mp4","audio":True},["137","140"]),
               ({"res":"best","fmt":"mp4","audio":True},["313","140"]),
               ({"res":"720","fmt":"mp4","audio":True},["136","140"]),
               ({"res":"480","fmt":"mp4","audio":True},["135","140"]),
               ({"res":"best","fmt":"webm","audio":True},["313","251"]),
               ({"res":"1080","fmt":"webm","audio":True},["248","251"]),
               ({"res":"1080","fmt":"mkv","audio":False},["137"]),
               ({"res":"360","fmt":"mp4","audio":True},["18"] )):
    got=pick(vo)
    check(f"{vo['res']} {vo['fmt']} sound={vo['audio']} -> {got}", got==exp or (vo["res"]=="360" and got[0] in ("18","135")) or (vo["fmt"]=="mkv" and got in (["248"],["137"])) , (got,exp))
only_muxed=[f for f in fmts if f["format_id"]=="18"]
check("a site with only one muxed format still works", pick({"res":"1080","fmt":"mp4","audio":True},only_muxed)==["18"])
print(P,"passed",F,"failed"); sys.exit(1 if F else 0)
