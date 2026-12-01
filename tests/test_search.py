import os, sys, tempfile
import svcompat as S
P=F=0
def check(n,c,x=""):
    global P,F
    if c: P+=1; print("  ok  ",n)
    else: F+=1; print("  FAIL",n,x)
home=tempfile.mkdtemp(); h=S.Hub(home,os.path.join(home,"c"),None)
# SoundCloud: pages of 50, stops when a page is short, asks the search address with the text
sc=h.providers["soundcloud"]; calls=[]
def fake_get(path, params=None):
    calls.append((path, dict(params or {})))
    off=params.get("offset",0); n=50 if off<100 else 20
    return {"collection":[{"id":off+i+1,"title":f"Song {off+i}","user":{"username":"Artist"},"duration":180000,"permalink_url":"https://soundcloud.com/a/s%d"%(off+i)} for i in range(n)]}
sc._get=fake_get
r=sc.tracks("search:night drive",0)
check("SoundCloud search asks /search/tracks with the text", calls[0][0]=="/search/tracks" and calls[0][1]["q"]=="night drive", calls)
check("first page has 50 tracks and a next offset", len(r["tracks"])==50 and r["next"]==50, (len(r["tracks"]), r["next"]))
check("rows are playable remote tracks", r["tracks"][0]["svc"]=="soundcloud" and r["tracks"][0]["artist"]=="Artist")
r3=sc.tracks("search:night drive",100)
check("a short page ends the search", len(r3["tracks"])==20 and r3["next"] is None, r3["next"])
check("empty text gives an empty result without a request", sc.tracks("search:  ",0)["tracks"]==[] and len(calls)==2, calls)
# YouTube Music: songs only, cached, paged
y=h.providers["ytmusic"]; seen=[]
class FakeApi:
    def search(s,q,filter=None,limit=20):
        seen.append((q,filter,limit))
        return [{"videoId":f"v{i:010d}","title":f"T{i}","artists":[{"name":"A"}],"album":{"name":"LP"},"duration_seconds":200,"thumbnails":[{"url":"https://x/y.jpg"}]} for i in range(120)]+[{"videoId":None,"title":"no id"}]
y._api=lambda: FakeApi()
r=y.tracks("search:lofi",0)
check("YTM search asks for songs", seen and seen[0][1]=="songs", seen)
check("YTM first page and next", len(r["tracks"])==50 and r["next"]==50 and r["total"]==120, (len(r["tracks"]), r["next"], r["total"]))
r=y.tracks("search:lofi",100)
check("YTM last page, results without an id dropped", len(r["tracks"])==20 and r["next"] is None)
check("YTM search is cached while paging", len(seen)==1, seen)
check("YTM empty text", y.tracks("search:",0)["tracks"]==[])
print(P,"passed",F,"failed"); sys.exit(1 if F else 0)
