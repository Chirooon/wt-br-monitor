"""Read only manually shown Air RB stat cards, calculate the possible match BR.
No game memory, input injection, hidden data, screenshot files or network uploads.
"""
from pathlib import Path
import sys,os,ctypes,time,re,math,json,io,base64,subprocess,threading,concurrent.futures,queue
from collections import Counter
from ctypes import wintypes
from runtime_paths import ROOT,STATE,helper_args
VALID={f'{i/3:.1f}':i for i in range(3,47)}
def br_tick(x):
    return VALID.get(str(x).strip().replace(',','.'))
def br_str(t):return f'{t/3:.1f}'
# Official Air RB uses one BR step = one third, with a maximum
# 3-step spread and at most four players at the match's top BR per team.
# The dated official aircraft catalog currently extends to 15.3.
AIR_RB_CEILING=max(VALID.values())
TOP_PLAYERS_PER_TEAM=4

def bracket(own,observed,confirmed_counts=None):
    """Bounds on match maximum, not the team's average.

    observed is one rating per verified scoreboard row (including duplicates).
    Do not add our own rating to the top-player count: our row may already
    be in the board. The known own rating still constrains the range.
    confirmed_counts, when provided, limits the top count to simultaneous
    verified detections repeated in two distinct frames.
    """
    if own not in VALID.values():return None
    ratings=list(observed)
    if any(t not in VALID.values() for t in ratings):return None
    lo=max([own,*ratings])
    hi=min(min([own,*ratings])+3,AIR_RB_CEILING)
    if hi<lo:return None
    counts=Counter(ratings)
    top_count=counts[lo]
    if confirmed_counts is not None:
        top_count=min(top_count,confirmed_counts.get(lo,0))
    # More than four at a candidate top excludes that candidate. Do not
    # infer an impossible BR past the catalog ceiling. If readings conflict
    # with a forced non-ceiling bracket, abstain rather than guess.
    if top_count>TOP_PLAYERS_PER_TEAM and lo!=AIR_RB_CEILING:
        lo+=1
        if lo>hi:return None
    return lo,hi

def simultaneous_counts(snapshots,trusted):
    """Require five distinct same-team rows in two separate captures.

    A changing scoreboard can move a vehicle between vertical anchors.
    Counting a union of several snapshots could then count it twice.
    Inferred ambiguous ratings are not independent direct proof.
    """
    per_frame=[]
    for frame in snapshots:
        used=set();counts=Counter()
        for kind,tick,anchor,_ in frame:
            if kind!="fixed" or tick is None:continue
            side,y,h=anchor
            candidates=[]
            for idx,(tk,tt,ta,_) in enumerate(trusted):
                if idx in used or tk!="fixed" or tt!=tick or ta[0]!=side:continue
                dist=abs(ta[1]-y)
                if dist<=max(6,min(11,min(ta[2],h)*.55)):candidates.append((dist,idx))
            if candidates:
                _,idx=min(candidates)
                used.add(idx);counts[(side,tick)]+=1
        per_frame.append(counts)
    result=Counter()
    for side,tick in set().union(*(set(f) for f in per_frame)):
        amounts=sorted((f[(side,tick)] for f in per_frame),reverse=True)
        if len(amounts)>=2:result[tick]=max(result[tick],amounts[1])
    return result

def classify(own,bounds):
    if bounds is None:return 'CHECK BR'
    lo,hi=bounds
    if lo==hi:return ['FULL DOWNTIER','LIGHT UPTIER','PARTIAL UPTIER','FULL UPTIER'][lo-own]
    if lo>own:return 'AT LEAST +'+br_str(lo-own)
    return 'RANGE NOT CONFIRMED'
def tier_text(own,bounds):
    if bounds is None:return "TIER UNKNOWN"
    lo,hi=bounds
    d1=lo-own;d2=hi-own
    if d1==d2:
        label="FULL DOWNTIER" if d1==0 else "UPTIER"
        return f"{label} (+{br_str(d1)} BR)"
    if d1>0:return f"UPTIER (+{br_str(d1)}–{br_str(d2)} BR)"
    return f"POSSIBLE +0.0–{br_str(d2)} BR"

def consensus_board(snapshots,own,catalog,details=False):
    """Consensus plus reason counts, without storing player names or screenshots."""
    count=max(map(len,snapshots),default=0)
    reference=max(range(len(snapshots)),key=lambda i:(len(snapshots[i]),i),default=-1)
    groups=[]
    for frame,board in enumerate(snapshots):
        for kind,tick,anchor,name in board:
            side,y,h=anchor
            matches=[g for g in groups if g[0]==side and abs(g[1]-y)<=max(6,min(11,min(g[2],h)*.55)) and frame not in g[3]]
            if matches:g=min(matches,key=lambda g:abs(g[1]-y))
            else:g=[side,y,h,{}];groups.append(g)
            g[3][frame]=(kind,tick,anchor,name)
    trusted=[];ambiguous=[];excluded={}
    for i,(_,_,_,votes) in enumerate(groups):
        fixed=[v for v in votes.values() if v[0]=="fixed"]
        custom=[v for v in votes.values() if v[0]=="custom"]
        unclear=[v for v in votes.values() if v[0]=="ambiguous"]
        if custom:
            excluded[i]="conflict" if fixed else "custom";continue
        if fixed:
            ticks={v[1] for v in fixed}
            if len(ticks)>1:
                excluded[i]="conflict";continue
            if len(fixed)>=2:
                tick=fixed[0][1]
                incompatible=any(catalog.possible_fixed(v[3]) and tick not in catalog.possible_fixed(v[3]) for v in unclear)
                if not incompatible:trusted.append(fixed[0]);continue
                excluded[i]="conflict";continue
            excluded[i]="unconfirmed";continue
        options=[]
        for v in unclear:
            possibilities=frozenset(catalog.possible_fixed(v[3]))
            if possibilities:options.append((possibilities,v))
        if len(options)>=2 and len({x[0] for x in options})==1:
            ambiguous.append((i,*options[0]))
        excluded[i]="ambiguous" if unclear else "unreadable"
    bounds=bracket(own,[v[1] for v in trusted],simultaneous_counts(snapshots,trusted))
    if own is not None and bounds is not None:
        lo,hi=bounds
        inferred=[]
        for i,ticks,v in ambiguous:
            legal={t for t in ticks if lo-3<=t<=hi}
            if len(legal)==1:inferred.append((i,("fixed",next(iter(legal)),v[2],v[3])))
        allrows=trusted+[v for _,v in inferred]
        if bracket(own,[v[1] for v in allrows],simultaneous_counts(snapshots,trusted)) is not None:
            trusted=allrows
            for i,_ in inferred:excluded.pop(i,None)
    seen=max(count,len(trusted))
    if not details:return trusted,seen
    skipped=max(0,seen-len(trusted))
    ordered=sorted(excluded,key=lambda i:(reference in groups[i][3],len(groups[i][3])),reverse=True)
    reasons=Counter(excluded[i] for i in ordered[:skipped])
    if sum(reasons.values())<skipped:reasons["unreadable"]+=skipped-sum(reasons.values())
    return trusted,seen,dict(reasons)

def voice_key(own,bounds,has_rows=True):
    if not has_rows or not bounds:return "unknown"
    lo,hi=bounds
    d1=lo-own;d2=hi-own
    if d1==d2:return {0:"down",1:"up03",2:"up07",3:"up10"}.get(d1,"unknown")
    if d1>0:return {1:"min03",2:"min07"}.get(d1,"unknown")
    if d1==0:return {1:"range03",2:"range07",3:"range10"}.get(d2,"unknown")
    return "unknown"

_speech_process=None
def speak_tier(key):
    global _speech_process
    # Independent helper restores the app audio levels even when this
    # monitor is closed or restarted while a clip is speaking.
    if _speech_process and _speech_process.poll() is None:return
    _speech_process=subprocess.Popen(helper_args("--speech",key,str(os.getpid())),creationflags=subprocess.CREATE_NO_WINDOW)

class RowRatings:
    def __init__(self):self.rows=[]
    def add(self,anchor,value):
        if not anchor:return
        side,y,h=anchor
        matches=[row for row in self.rows if row[0]==side and abs(row[1]-y)<=max(6,min(12,min(row[2],h)*.55))]
        if matches:
            row=min(matches,key=lambda r:abs(r[1]-y));row[3][value]=row[3].get(value,0)+1
        else:self.rows.append([side,y,h,{value:1}])
    def values(self):
        result=[]
        for _,_,_,votes in self.rows:
            ranked=sorted(votes.items(),key=lambda x:-x[1])
            if len(ranked)==1 or ranked[0][1]>ranked[1][1]:result.append(ranked[0][0])
        return result
    def average(self):
        vals=self.values()
        return sum(vals)/len(vals)/3 if vals else None

def row_anchor(near,cursor,w,h):
    if not cursor:return None
    cx,cy=cursor;px=cx*w;py=cy*h
    candidates=[]
    for r in (near or []):
        x,y,rw,rh=[float(r[k]) for k in ("x","y","w","h")]
        if not 6<=rh<=max(48,h*.03):continue
        dx=max(0,x-px,px-x-rw)
        dy=abs(py-y-rh/2)
        if dx<=max(40,w*.035) and dy<=max(10,rh*.85):
            candidates.append((dx*.35+dy*1.6,y+rh/2,rh))
    if not candidates:return (0 if cx<.5 else 1,cy*1440,25)
    _,ry,rh=min(candidates)
    return (0 if cx<.5 else 1,ry/h*1440,rh/h*1440)

LABEL=re.compile(r'(?i)\b(?:batt[Ille]{2,3}\s*rat[il1]ng|battle\s*rating|kampf\s*wertung|kampf\s*wert|br)\b')
VALUE=re.compile(r'(?<![\d.,])(\d{1,2}[.,][037])(?![\d.,])')
def parse_card(lines):
    vals=set()
    for i,line in enumerate(lines):
        match=LABEL.search(line)
        if not match:continue
        # A standalone "BR" can occur in scoreboard headers or usernames.
        # Only accept a real label or explicitly colon-separated BR.
        if match.group().casefold()=='br' and not re.search(r'(?i)\bbr\s*[:=]',line):continue
        suffix=line[match.end():]
        # Aircraft cards can show the current Air RB value followed by
        # alternate-mode BR(s) in parentheses. Only the leading value counts.
        primary=re.match(r"^\s*[:=]?\s*(\d{1,2}[.,][037])\s*[\[(]",suffix)
        if primary:
            v=br_tick(primary[1])
            if v is not None:vals.add(v)
            continue
        found=[br_tick(v) for v in VALUE.findall(suffix)]
        # Windows OCR sometimes drops a tiny decimal point: 12.0 -> 120.
        # Only recover an exact value immediately after an explicit rating label.
        if not found and match.group().casefold()!='br':
            compact=re.fullmatch(r'\s*[:=]?\s*(\d{1,2})\s*([037])\s*',suffix)
            if compact:found=[br_tick(compact[1]+'.'+compact[2])]
        if not found and i+1<len(lines):
            nxt=lines[i+1].strip()
            if re.fullmatch(r'\d{1,2}[.,][037]',nxt):found=[br_tick(nxt)]
        vals.update(v for v in found if v is not None)
    return next(iter(vals)) if len(vals)==1 else None
def selftest():
    assert parse_card(['Battle Rating: 13.7'])==41
    assert parse_card(['Rank: VIII   Battle rating: 12.0'])==36
    assert parse_card(['Rank: VIII Battle rating: 120'])==36
    assert parse_card(['Rank VII Battle rating: 13 7'])==41
    assert parse_card(['Score 137']) is None
    assert parse_card(['Total battle rating 12.0'])==36
    assert parse_card(['Kampfwertung','12,3'])==37
    assert parse_card(['Battle rating: 12.7 / 13.0']) is None
    assert parse_card(['Rank VIII Battle rating: 12.7 (12.3 | 13.0)'])==38
    assert parse_card(['Score 13.7','BR player']) is None
    assert parse_card(['Battle rating:','Speed 13.7']) is None
    assert bracket(38,{41})==(41,41)
    assert bracket(38,{35})==(38,38)
    assert bracket(38,{39})==(39,41)
    assert bracket(38,{36,39})==(39,39)
    assert bracket(38,{35,41}) is None
    assert classify(38,(41,41))=='FULL UPTIER'
    assert classify(38,(38,38))=='FULL DOWNTIER'
    assert tier_text(36,(39,39))=="UPTIER (+1.0 BR)"
    assert tier_text(38,(38,38))=="FULL DOWNTIER (+0.0 BR)"
    assert voice_key(38,(40,40))=="up07"
    assert voice_key(38,(38,38))=="down"
    assert voice_key(38,(39,41))=="min03"
    assert voice_key(38,(38,41))=="range10"
    assert voice_key(38,(40,40),False)=="unknown"
    assert tier_text(38,(40,40))=="UPTIER (+0.7 BR)"
    rows=RowRatings()
    rows.add((0,100,20),36);rows.add((0,102,20),36)
    rows.add((0,132,20),36);rows.add((0,164,20),39)
    assert rows.values()==[36,36,39] and abs(rows.average()-12.33333333)<1e-6
    # Match-specific evidence: preserve duplicate aircraft and enforce 4 top players.
    assert bracket(38,[38]*4+[36])==(38,39)
    assert bracket(38,[38]*5+[36])==(39,39)
    assert bracket(38,[39]*5+[37])==(40,40)
    assert bracket(38,[40]*5+[38])==(41,41)
    assert bracket(38,[38]*5+[36],{38:4})==(38,39)
    assert bracket(38,[41]*5) is None
    assert bracket(45,[46])==(46,46)
    assert bracket(46,[46]*5)==(46,46)
    assert bracket(38,[35,41]) is None
    assert bracket(38,[None]) is None
    assert bracket(None,[38]) is None
    # Five observations need to be simultaneous and repeat across frames.
    direct=[("fixed",38,(0,100+i*30,20),"fixture") for i in range(5)]
    assert simultaneous_counts([direct,direct],direct)[38]==5
    assert simultaneous_counts([direct,direct[:4]],direct)[38]==4
    shifted=[("fixed",38,(0,100+(i+1)*30,20),"fixture") for i in range(4)]
    assert simultaneous_counts([direct[:4],shifted],direct)[38]==4
    other_side=[("fixed",38,(1,100+i*30,20),"fixture") for i in range(4)]
    assert simultaneous_counts([direct[:4]+other_side]*2,direct+other_side)[38]==4
    assert voice_key(38,bracket(38,[38]*5+[36]))=="up03"
    assert voice_key(38,bracket(38,[39]*5+[37]))=="up07"
    assert voice_key(38,bracket(38,[40]*5+[38]))=="up10"
    assert voice_key(38,bracket(38,[41]*5))=="unknown"
    print('PASS: strict BR OCR parsing, thirds-step matchmaking, partial vs proven uptier/downtier, inconsistent observation rejection')
if '--selftest' in sys.argv:
    selftest();sys.exit()
from PySide6.QtCore import Qt,QTimer,QPoint,QRectF
from PySide6.QtGui import QFont,QPainter,QColor,QIcon
from PySide6.QtWidgets import QApplication,QWidget,QLabel,QPushButton,QComboBox,QVBoxLayout,QHBoxLayout,QSystemTrayIcon,QMenu,QStyle
import urllib.request,mss
from PIL import Image,ImageOps,ImageFilter
from board_catalog import Catalog
from range_solver import stable_evidence,solve,constrained_observed_max,rating_diagnostics,bounds as range_bounds
from voice_profiles import PROFILES,ENGINES,DISPLAYS,load_profile,save_profile,load_engine,save_engine,load_display,save_display
u=ctypes.windll.user32;k=ctypes.windll.kernel32
u.GetForegroundWindow.restype=wintypes.HWND
u.GetWindowThreadProcessId.argtypes=(wintypes.HWND,ctypes.POINTER(wintypes.DWORD))
k.OpenProcess.argtypes=(wintypes.DWORD,wintypes.BOOL,wintypes.DWORD)
k.OpenProcess.restype=wintypes.HANDLE
k.QueryFullProcessImageNameW.argtypes=(wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD))
k.CloseHandle.argtypes=(wintypes.HANDLE,)
u.GetAsyncKeyState.restype=ctypes.c_short
def game_bounds():
    hwnd=u.GetForegroundWindow()
    if not hwnd or not (u.GetAsyncKeyState(9)&0x8000):return None
    pid=wintypes.DWORD();u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
    handle=k.OpenProcess(0x1000,False,pid.value)
    if not handle:return None
    try:
        path=ctypes.create_unicode_buffer(1024);n=wintypes.DWORD(len(path))
        if not k.QueryFullProcessImageNameW(handle,0,path,ctypes.byref(n)):return None
        name=Path(path.value).name.lower()
        if name not in ('aces.exe','aces64.exe','aces-dev.exe'):return None
        if not ('war thunder' in path.value.lower() or 'warthunder' in path.value.lower()):return None
    finally:k.CloseHandle(handle)
    r=wintypes.RECT();a=wintypes.POINT(0,0);p=wintypes.POINT()
    if not u.GetClientRect(hwnd,ctypes.byref(r)) or not u.ClientToScreen(hwnd,ctypes.byref(a)):return None
    u.GetCursorPos(ctypes.byref(p))
    if r.right<800 or r.bottom<480:return None
    x,y,w,h=a.x,a.y,r.right,r.bottom
    return (hwnd,x,y,w,h,p.x,p.y)
class OCR:
    def __init__(self):self.p=None;self.catalog=Catalog()
    def warm(self):
        if self.p is None or self.p.poll() is not None:
            self.close()
            self.p=subprocess.Popen([r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe","-NoProfile","-NonInteractive","-ExecutionPolicy","RemoteSigned","-File",str(ROOT/"ocr.ps1")],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
            if not json.loads(self.p.stdout.readline().decode("utf-8-sig")).get("ready"):raise RuntimeError("Windows OCR unavailable")
    def read_image(self,gray,cursor=None):
        # Native pixels first: no expensive full-frame upscale. Preserve all
        # positions of the popup, including its header at a screen edge.
        b=io.BytesIO();gray=ImageOps.autocontrast(gray,cutoff=0)
        scale=min(1.35,3900/max(gray.size))
        if abs(scale-1)>.05:gray=gray.resize(tuple(round(d*scale) for d in gray.size),Image.Resampling.BICUBIC)
        gray.save(b,format="PNG",compress_level=1)
        self.warm()
        prefix=(f"{round(cursor[0]*gray.width)},{round(cursor[1]*gray.height)}|".encode() if cursor else b"")
        self.p.stdin.write(prefix+base64.b64encode(b.getvalue())+b"\n");self.p.stdin.flush()
        result=json.loads(self.p.stdout.readline().decode("utf-8-sig"))
        if "error" in result:raise RuntimeError("OCR unavailable")
        lines=result.get("lines",[])
        value=parse_card(lines)
        return ("read" if value is not None else ("no-rating" if lines else "no-text"),value,row_anchor(result.get("near",[]),cursor,gray.width,gray.height))
    def read_board(self,gray,side):
        w,h=gray.size
        # Team names occupy the center sides of the scoreboard; aircraft
        # names are in the separate, left/right mirrored vehicle column.
        variant=gray.info.get("ocr_variant",0)%3
        # Alternate broad discovery with focused reads, preventing distant
        # scores and player-name text from reducing OCR segmentation quality.
        l,r=((.06,.48) if variant==0 else (.115,.36)) if side==0 else ((.52,.94) if variant==0 else (.64,.885))
        top,bottom=(.10,.95) if variant==0 else (.14,.90)
        crop=gray.crop((round(w*l),round(h*top),round(w*r),round(h*bottom)))
        crop=ImageOps.autocontrast(crop,cutoff=.5 if variant in (1,2) else 0)
        if variant in (1,2):
            # Lift faint/dead-player text without a second OCR pass.
            crop=crop.point([round(255*(v/255)**.72) for v in range(256)])
        scale=min(3,3800/max(crop.size))
        if scale>1:crop=crop.resize(tuple(round(d*scale) for d in crop.size),Image.Resampling.BICUBIC)
        if variant==2:crop=crop.filter(ImageFilter.UnsharpMask(radius=1,percent=35,threshold=5))
        b=io.BytesIO();crop.save(b,format="PNG",compress_level=1)
        self.warm();self.p.stdin.write(b"board|"+base64.b64encode(b.getvalue())+b"\n");self.p.stdin.flush()
        result=json.loads(self.p.stdout.readline().decode("utf-8-sig"))
        if "error" in result:raise RuntimeError("Board OCR unavailable")
        boxes=result.get("boxes",[])
        found=self.catalog.extract_wide(boxes,crop.width,crop.height,top,bottom-top,side,l,r-l)
        # Keep aggregate, non-identifying statistics in RAM until the sweep
        # completes. Individual OCR workers no longer race to write a file.
        stats={"time":time.time(),"ocr_words":len(boxes),"matched_rows":sum(x[0]!="unknown" for x in found),"detected_rows":len(found),"fixed":sum(x[0]=="fixed" for x in found),"side":side}
        stats.update(self.catalog.last_extract_stats);stats["variant"]=variant;self.last_stats=stats
        return found
    def close(self):
        if self.p is not None:
            p=self.p;self.p=None
            try:p.stdin.write(b"quit\n");p.stdin.flush();p.wait(timeout=1)
            except Exception:
                try:p.terminate()
                except Exception:pass

class Sweep:
    # Capture independently of OCR. Buffer brief cards in RAM, even if the
    # pointer has already moved or Tab has been released before OCR finishes.
    def __init__(self,workers=3):
        self.frames=queue.Queue(maxsize=12)
        self.results=queue.Queue()
        self.stop=threading.Event()
        self.config=(0,"Left")
        self.captured=0;self.dropped=0;self.active=False;self.sweep_id=0;self.last_hwnd=0
        self.workers=[threading.Thread(target=self.worker,daemon=True) for _ in range(workers)]
        for t in self.workers:t.start()
        self.capture_thread=None
    def start(self):
        self.capture_thread=threading.Thread(target=self.capture,daemon=True);self.capture_thread.start()
    def submit(self,epoch,gray,cursor=None,sweep_id=0,board_side=None,hover=True):
        try:self.frames.put_nowait((epoch,gray,cursor,sweep_id,board_side,hover));self.captured+=1
        except queue.Full:
            # Drop the incoming image rather than overwriting previously
            # captured brief cards. Counter makes overload explicit.
            self.dropped+=1
    def capture(self):
        last=None;last_time=0.;held_since=None;last_board=0.
        try:
            with mss.mss() as ss:
                while not self.stop.is_set():
                    then=time.monotonic();epoch,side=self.config;snap=game_bounds()
                    if snap:
                        if held_since is None:held_since=then
                        # Require a deliberate hold, not a quick Tab tap.
                        if not self.active and then-held_since<.18:
                            self.stop.wait(.04);continue
                        if not self.active:self.sweep_id+=1;self.active=True;last_board=0.;self.captured=0;self.dropped=0
                        hwnd,x,y,w,h,mx,my=snap
                        self.last_hwnd=hwnd
                        pos=(hwnd,mx,my,epoch)
                        changed=last is None or pos[0]!=last[0] or pos[3]!=last[3] or abs(mx-last[1])+abs(my-last[2])>=4
                        board_due=last_board==0 or then-last_board>=.35
                        # Manual hover OCR only in the approximate vehicle column, or if
                        # the user is moving across the scoreboard. Board reads require no hover.
                        nx=(mx-x)/w
                        hover_column=(.12<=nx<=.34 or .66<=nx<=.88)
                        hover=False # scoreboard only; never read individual hover cards
                        if board_due:
                            img=ss.grab({"left":x,"top":y,"width":w,"height":h})
                            # Discard if focus or Tab changed mid-capture.
                            if u.GetForegroundWindow()==hwnd and (u.GetAsyncKeyState(9)&0x8000) and epoch==self.config[0]:
                                rgb=Image.frombytes("RGB",img.size,img.bgra,"raw","BGRX")
                                gray=rgb.convert("L")
                                if gray.width*gray.height>4_000_000:gray.thumbnail((2560,1600),Image.Resampling.BICUBIC)
                                gray.info["ocr_variant"]=self.captured%3
                                self.submit(epoch,gray,((mx-x)/w,(my-y)/h),self.sweep_id, 0 if board_due else None,hover);last=pos;last_time=then
                                if board_due:last_board=then
                    else:last=None;held_since=None;self.active=False
                    self.stop.wait(max(.005,.065-(time.monotonic()-then)))
        except Exception as exc:self.results.put((self.config[0],"capture-error",None,None,self.sweep_id))
    def worker(self):
        ocr=OCR()
        try:
            try:ocr.warm()
            except Exception:pass
            while not self.stop.is_set():
                try:epoch,gray,cursor,sweep_id,board_side,hover=self.frames.get(timeout=.2)
                except queue.Empty:continue
                try:
                    if epoch==self.config[0]:
                        if board_side is not None:
                            board=ocr.read_board(gray,board_side)
                            self.results.put((epoch,"board",board,ocr.last_stats,sweep_id))
                        if hover:
                            reason,value,anchor=ocr.read_image(gray,cursor)
                            self.results.put((epoch,reason,value,anchor,sweep_id))
                except Exception:
                    self.results.put((epoch,"ocr-error",None,None,sweep_id));ocr.close()
                finally:self.frames.task_done()
        finally:ocr.close()
    def reset(self,epoch,side):
        self.config=(epoch,side)
        self.captured=0;self.dropped=0
        while True:
            try:self.frames.get_nowait();self.frames.task_done()
            except queue.Empty:break
    def close(self):
        self.stop.set()
        for t in self.workers:t.join(timeout=.5)

def telemetry():
    # Official local API used only to detect match transitions and user's own vehicle.
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open('http://127.0.0.1:8111/map_info.json',timeout=.4) as f:m=json.load(f)
        with opener.open('http://127.0.0.1:8111/indicators',timeout=.4) as f:i=json.load(f)
        return (m.get('valid'),m.get('map_generation'),i.get('type') if i.get('valid') else None)
    except Exception:return None
class ScanOverlay(QWidget):
    """External, click-through Windows bar; no game injection or input hooks."""
    def __init__(self):
        super().__init__()
        self.setWindowTitle("WT BR scanning")
        self.setWindowFlags(Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating,True)
        self.setAttribute(Qt.WA_TranslucentBackground,True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents,True)
        self.setFixedSize(350,9)
        self.phase="idle";self.started=0.;self.done_at=0.
        self.timer=QTimer(self);self.timer.timeout.connect(self.animate);self.timer.setInterval(16)
    def begin(self):
        if self.phase=="scan":return
        self.phase="scan";self.started=time.monotonic()
        g=QApplication.primaryScreen().geometry()
        self.move(g.x()+(g.width()-self.width())//2,g.y()+5)
        hwnd=int(self.winId())
        try:
            style=u.GetWindowLongW(hwnd,-20)
            # WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW.
            u.SetWindowLongW(hwnd,-20,style|0x08000000|0x20|0x80)
        except Exception:pass
        self.show();self.timer.start();self.update()
    def finish(self):
        if self.phase!="scan":return
        self.phase="done";self.done_at=time.monotonic();self.update()
    def cancel(self):
        self.phase="idle";self.timer.stop();self.hide()
    def animate(self):
        if self.phase=="done" and time.monotonic()-self.done_at>=.15:self.cancel();return
        self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing,True)
        track=QRectF(1,1,self.width()-2,self.height()-2)
        p.setPen(Qt.NoPen);p.setBrush(QColor(13,16,19,210));p.drawRoundedRect(track,3.5,3.5)
        if self.phase=="done":
            p.setBrush(QColor(222,239,231));p.drawRoundedRect(track,3.5,3.5)
        else:
            # A smooth indeterminate sweep, rather than a made-up percentage.
            t=((time.monotonic()-self.started)%1.15)/1.15
            ease=(1-math.cos(t*math.pi))/2
            seg=track.width()*.27
            left=track.left()+(track.width()+seg)*ease-seg
            low=max(track.left(),left);high=min(track.right(),left+seg)
            if high>low:
                p.setBrush(QColor(220,232,230));p.drawRoundedRect(QRectF(low,track.top(),high-low,track.height()),3.5,3.5)
        p.end()

class ResultOverlay(QWidget):
    """Small, click-through result card, separate from the settings window."""
    def __init__(self):
        super().__init__()
        self.setWindowTitle("WT BR result")
        self.setWindowFlags(Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating,True)
        self.setAttribute(Qt.WA_TranslucentBackground,True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents,True)
        self.setFixedSize(420,138)
        self.location=None
        layout=QVBoxLayout(self);layout.setContentsMargins(15,9,15,9);layout.setSpacing(2)
        self.title=QLabel("WAITING");self.title.setAlignment(Qt.AlignCenter);layout.addWidget(self.title)
        self.detail=QLabel();self.detail.setAlignment(Qt.AlignCenter);self.detail.setWordWrap(True);layout.addWidget(self.detail)
        self.count=QLabel();self.count.setAlignment(Qt.AlignCenter);self.count.setWordWrap(True);layout.addWidget(self.count)
        for label in (self.detail,self.count):label.setStyleSheet("color:#d5dcda;background:transparent;font-family:Segoe UI;font-size:12px;")
        self.set_result("WAITING","","","#e3e3df")
    def set_result(self,title,detail,count,color):
        self.title.setText(title)
        self.title.setStyleSheet("color:"+color+";background:transparent;font-family:Segoe UI;font-weight:700;font-size:20px;")
        self.detail.setText(detail);self.count.setText(count)
        self.update()
    def show_at(self,location):
        if self.isVisible() and self.location==location:return
        self.location=location
        primary=QApplication.primaryScreen()
        if location=="main":
            g=primary.geometry();self.move(g.x()+(g.width()-self.width())//2,g.y()+23)
        else:
            others=[x for x in QApplication.screens() if x!=primary]
            target=next((x for x in others if x.geometry().height()>x.geometry().width()),others[0] if others else primary)
            g=target.availableGeometry();self.move(g.x()+18,g.y()+18)
        hwnd=int(self.winId())
        try:u.SetWindowLongW(hwnd,-20,u.GetWindowLongW(hwnd,-20)|0x08000000|0x20|0x80)
        except Exception:pass
        self.show()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing,True)
        p.setPen(Qt.NoPen);p.setBrush(QColor(19,22,25,232));p.drawRoundedRect(QRectF(0,0,self.width(),self.height()),10,10);p.end()

class ReadyOverlay(ResultOverlay):
    """Brief nonactivating launch acknowledgement, independent of scan results."""
    def __init__(self):
        super().__init__()
        self.setWindowTitle("WT BR ready")
        self.setFixedSize(300,65)
        self.count.hide()
        self.set_result("BR SCANNER READY","Hold Tab to scan","","#acd0b4")
        self.title.setStyleSheet("color:#acd0b4;background:transparent;font-family:Segoe UI;font-weight:650;font-size:16px;")
    def show_at(self,location):
        primary=QApplication.primaryScreen()
        others=[x for x in QApplication.screens() if x!=primary]
        target=primary if location=="main" else next((x for x in others if x.geometry().height()>x.geometry().width()),others[0] if others else primary)
        g=target.availableGeometry()
        self.move(g.right()-self.width()-18,g.y()+18)
        try:
            hwnd=int(self.winId())
            u.SetWindowLongW(hwnd,-20,u.GetWindowLongW(hwnd,-20)|0x08000000|0x20|0x80)
        except Exception:pass
        self.show()

class Monitor(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("WT BR Monitor")
        self.setWindowIcon(QIcon(str(ROOT/"app.ico")))
        self.setWindowFlags(Qt.Tool|Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating,True)
        self.setStyleSheet('QWidget{background:#17191a;color:#eee;font-family:"Segoe UI";font-size:13px;} QLabel{background:transparent;} QComboBox,QPushButton{background:#252829;border:1px solid #45494a;border-radius:6px;padding:7px;}')
        self.setFixedSize(390,145)
        self.overlay=ScanOverlay();self.result_popup=ResultOverlay();self.ready_popup=ReadyOverlay()
        self.ready_timer=QTimer(self);self.ready_timer.setSingleShot(True);self.ready_timer.timeout.connect(self.ready_popup.hide)
        self.v=QVBoxLayout(self);self.v.setContentsMargins(15,9,15,9);self.v.setSpacing(4)
        self.big=QLabel("WAITING");self.big.setStyleSheet("font-size:22px;font-weight:700;color:#e3e3df;");self.v.addWidget(self.big)
        self.seen=QLabel("Team average: —");self.seen.setWordWrap(True);self.seen.setStyleSheet("color:#a7adac;font-size:12px");self.v.addWidget(self.seen)
        self.debug=QLabel("Waiting for scoreboard");self.debug.setWordWrap(True);self.debug.setStyleSheet("color:#b4bdba;font-size:12px");self.v.addWidget(self.debug)
        self.controls=QWidget();cv=QVBoxLayout(self.controls);cv.setContentsMargins(0,0,0,0)
        row=QHBoxLayout();row.addWidget(QLabel("Your BR (automatic)"))
        self.own_label=QLabel("Waiting for aircraft");self.own_label.setAlignment(Qt.AlignRight)
        self.own_label.setStyleSheet("color:#b4bdba;font-weight:600");row.addWidget(self.own_label,1);cv.addLayout(row)
        cv.addWidget(QLabel("Voice profile"))
        vr=QHBoxLayout();self.voice=QComboBox()
        for profile,(label,desc) in PROFILES.items():self.voice.addItem(label,profile)
        idx=self.voice.findData(load_profile());self.voice.setCurrentIndex(max(0,idx));vr.addWidget(self.voice,1)
        self.preview=QPushButton("Preview");self.preview.clicked.connect(lambda:speak_tier("up07"));vr.addWidget(self.preview);cv.addLayout(vr)
        er=QHBoxLayout();er.addWidget(QLabel("Voice engine"));self.engine=QComboBox()
        for engine,label in ENGINES.items():self.engine.addItem(label,engine)
        self.engine.setCurrentIndex(max(0,self.engine.findData(load_engine())));er.addWidget(self.engine,1);cv.addLayout(er)
        self.engine.currentIndexChanged.connect(self.engine_changed)
        dr=QHBoxLayout();dr.addWidget(QLabel("Result display"));self.result_display=QComboBox()
        for mode,label in DISPLAYS.items():self.result_display.addItem(label,mode)
        self.result_display.setCurrentIndex(max(0,self.result_display.findData(load_display())));dr.addWidget(self.result_display,1);cv.addLayout(dr)
        self.result_display.currentIndexChanged.connect(self.display_changed)
        self.voicedesc=QLabel(PROFILES[self.voice.currentData()][1]);self.voicedesc.setWordWrap(True);self.voicedesc.setStyleSheet("color:#a7adac;font-size:12px");cv.addWidget(self.voicedesc)
        self.voice.currentIndexChanged.connect(self.voice_changed)
        self.status=QLabel("Hold Tab to scan the aircraft list.");self.status.setWordWrap(True);cv.addWidget(self.status)
        self.scanlabel=QLabel("Scanner idle");self.scanlabel.setWordWrap(True);cv.addWidget(self.scanlabel)
        r=QHBoxLayout();reset=QPushButton("Reset match");reset.clicked.connect(self.reset);r.addWidget(reset)
        cv.addLayout(r)
        close=QPushButton("Hide settings");close.clicked.connect(lambda:self.settings(False));cv.addWidget(close);self.v.addWidget(self.controls);self.controls.hide()
        self.observed=[];self.rows=RowRatings();self.row_sweep=0;self.epoch=0;self.own_next=False;self.last_telemetry=0.;self.generation=None;self.invalid_since=None;self.sweep=Sweep();self.sweep.start();self.telex=concurrent.futures.ThreadPoolExecutor(max_workers=1);self.tjob=None;self.scan_count=0;self.read_count=0;self.settings_open=False;self.has_result=False;self.has_scanned=False;self.ui_sweep=0;self.spoken_sweep=0;self.debug_until=0.;self.sweep_reads=0;self.board_skipped=0;self.frame_stats=[];self.finish_since=0.;self.skip_details={};self.best_board=[];self.board_frames=[];self.board_seen=0
        self.catalog=Catalog();self.own_type=None;self.own_br=None;self.own_reliable=False;self.own_options=set();self.verdict_key="unknown";self.solver_diagnostics={};self.last_telemetry_ok=0.
        self.tray=QSystemTrayIcon(QIcon(str(ROOT/"app.ico")),self)
        self.tray.setToolTip("WT BR Monitor | "+PROFILES[self.voice.currentData()][0])
        menu=QMenu();menu.addAction("Settings",lambda:self.settings(True))
        voice_menu=menu.addMenu("Select voice")
        for profile,(label,_) in PROFILES.items():voice_menu.addAction(label,lambda checked=False,p=profile:self.choose_voice(p))
        menu.addAction("Reset match",self.reset);menu.addAction("Quit",self.quit)
        self.tray.setContextMenu(menu);self.tray.activated.connect(lambda why:self.settings(True) if why==QSystemTrayIcon.DoubleClick else None);self.tray.show()
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(65);self.update_result()
    def ready(self):
        # A normal launch uses the existing profile, engine and display.
        # Only the explicit tray settings action opens the settings window.
        self.settings(False)
        self.ready_popup.show_at("main" if self.result_display.currentData()=="main" else "second")
        self.ready_timer.start(2500)
    def choose_voice(self,profile):
        idx=self.voice.findData(profile)
        if idx>=0:self.voice.setCurrentIndex(idx)
    def display_changed(self,*args):
        mode=self.result_display.currentData()
        if mode in DISPLAYS:
            try:save_display(mode)
            except OSError:self.status.setText("Could not save result display.")
            self.result_popup.hide()
    def engine_changed(self,*args):
        engine=self.engine.currentData()
        if engine in ENGINES:
            try:save_engine(engine)
            except OSError:self.status.setText("Could not save engine choice.")
    def voice_changed(self,*args):
        profile=self.voice.currentData()
        if profile not in PROFILES:return
        try:save_profile(profile)
        except OSError:self.status.setText("Could not save voice choice.");return
        self.voicedesc.setText(PROFILES[profile][1])
        if hasattr(self,"tray"):self.tray.setToolTip("WT BR Monitor | "+PROFILES[profile][0])
    def show_result(self):
        hwnd=int(self.winId())
        try:
            style=u.GetWindowLongW(hwnd,-20)
            u.SetWindowLongW(hwnd,-20,style|0x08000000)
        except Exception:pass
        self.show()
    def settings(self,show):
        self.settings_open=show;self.controls.setVisible(show);self.setFixedSize(450 if show else 390,500 if show else 145)
        if show:
            hwnd=int(self.winId())
            try:u.SetWindowLongW(hwnd,-20,u.GetWindowLongW(hwnd,-20)&~0x08000000)
            except Exception:pass
            self.show()
        else:self.hide()
    def update_own_aircraft(self,typ):
        # 8111 can report a dummy before spawning or after dying. Keep a
        # previously verified own aircraft ONLY within the same match.
        if not typ or typ=="dummy_plane":return
        if typ==self.own_type:return
        self.own_type=typ
        veh=self.catalog.by_id.get(typ)
        self.own_options=set(range(veh["tick"],veh.get("max_tick",veh["tick"])+1)) if veh else set()
        self.own_br=next(iter(self.own_options)) if len(self.own_options)==1 else None
        self.own_reliable=self.own_br is not None
        if self.own_reliable:
            self.own_label.setText(br_str(self.own_br)+"  •  8111")
        elif veh and veh["variable"]:
            self.own_label.setText(f"{br_str(min(self.own_options))}-{br_str(max(self.own_options))} (custom)")
        else:self.own_label.setText("Aircraft BR unavailable")
        self.update_result()
    def clear_own(self):
        self.own_type=None;self.own_br=None;self.own_reliable=False;self.own_options=set()
        self.own_label.setText("Waiting for aircraft")
    def reset(self):
        self.epoch+=1;self.sweep.reset(self.epoch,"Left");self.scan_count=0;self.read_count=0;self.observed.clear();self.rows=RowRatings();self.row_sweep=0;self.own_next=False;self.has_result=False;self.has_scanned=False;self.ui_sweep=self.sweep.sweep_id;self.spoken_sweep=self.ui_sweep;self.debug_until=0.;self.sweep_reads=0;self.board_skipped=0;self.frame_stats=[];self.finish_since=0.;self.skip_details={};self.best_board=[];self.board_frames=[];self.board_seen=0;self.status.setText("Hold Tab to scan the aircraft list.");self.update_result()
        self.result_popup.hide()
        if not self.settings_open:self.hide()
    def update_result(self):
        evidence=stable_evidence(self.board_frames,self.catalog)
        own_options=self.own_options
        pairs,method=solve(own_options,evidence,AIR_RB_CEILING)
        possible_deltas=sorted({top-own for own,top in pairs})
        delta=range_bounds(possible_deltas)
        top=range_bounds(t for _,t in pairs)
        self.has_result=bool(evidence)
        self.verdict_key=voice_key(0,delta,bool(pairs) and bool(evidence))
        if not self.has_scanned:title="WAITING"
        elif not own_options:title="OWN BR UNAVAILABLE"
        elif not evidence:title="NOT ENOUGH BR DATA"
        elif not pairs:title="CHECK BR - RESCAN"
        else:title=tier_text(0,delta)
        self.big.setText(title)
        color="#f0b18c" if delta and delta[0]>0 else "#acd0b4" if delta==(0,0) else "#e3e3df"
        self.big.setStyleSheet("font-size:22px;font-weight:700;color:"+color+";")
        # Custom/ambiguous domains constrain the ceiling, but are never
        # represented as an individually verified exact aircraft rating.
        seen=max(self.board_seen,len(evidence))
        fixed=sum(len(opts)==1 and kind=="fixed" for _,opts,_,kind in evidence)
        custom=sum(kind=="custom" for _,_,_,kind in evidence)
        ambiguous=sum(kind=="ambiguous" for _,_,_,kind in evidence)
        skipped=max(0,seen-len(evidence))
        count_text=f"{len(evidence)} used / {seen} detected  |  {fixed} exact"
        if skipped:count_text+=f"  |  {skipped} unresolved"
        reasons=[]
        if custom:reasons.append(f"Custom BR ranges: {custom}")
        if ambiguous:reasons.append(f"Variants: {ambiguous}")
        if reasons:count_text+="\n"+"  |  ".join(reasons)
        def fmt(b):
            if not b:return "-"
            return br_str(b[0]) if b[0]==b[1] else f"{br_str(b[0])}-{br_str(b[1])}"
        own_text=fmt(range_bounds(own_options))
        seen_max=constrained_observed_max(own_options,evidence,pairs,method) if evidence else None
        # The highest certain observed BR is not necessarily the lobby ceiling.
        seen_text=fmt(seen_max)
        details=f"You {own_text}  |  Seen max {seen_text}  |  Match {fmt(top)}"
        if method=="possible_squad":count_text+="\nPossible low-BR squad member"
        elif method=="cap_conflict":count_text+="\nProvisional: top-player limit inconsistent"
        elif method=="high_conflict":count_text+="\nAircraft above expected BR spread"
        if len(possible_deltas)>1 and 0 in possible_deltas:details+=" (downtier possible)"
        self.seen.setText(count_text);self.debug.setText(details)
        self.result_popup.set_result(title,details,count_text,color)
        self.solver_diagnostics={"own_candidates":sorted(own_options),"ceiling_candidates":sorted({t for _,t in pairs}),"delta_candidates":possible_deltas,"used":len(evidence),"exact":fixed,"custom_ranges":custom,"ambiguous_ranges":ambiguous,"unresolved":skipped,"method":method,"observed_max":list(seen_max) if seen_max else [],"evidence":rating_diagnostics(evidence)}
    def tick(self):
        now=time.monotonic()
        if self.tjob and self.tjob.done():
            try:
                result=self.tjob.result()
                if result:
                    valid,gen,typ=result
                    self.last_telemetry_ok=now
                    if valid is True:
                        new_match=(self.generation is not None and gen!=self.generation) or (self.invalid_since is not None and now-self.invalid_since>2)
                        if new_match:
                            self.clear_own();self.reset()
                        self.invalid_since=None;self.generation=gen
                        self.update_own_aircraft(typ)
                    elif valid is False:
                        if self.invalid_since is None:self.invalid_since=now
                        elif now-self.invalid_since>2 and self.own_type is not None:
                            self.clear_own();self.reset()
            except Exception:pass
            self.tjob=None
        if self.last_telemetry_ok and now-self.last_telemetry_ok>4 and self.own_type is not None:
            self.clear_own();self.reset()
        if self.tjob is None and now-self.last_telemetry>=1.5:
            self.last_telemetry=now;self.tjob=self.telex.submit(telemetry)
        if self.sweep.sweep_id>self.ui_sweep:
            self.debug_until=0.;self.ui_sweep=self.sweep.sweep_id;self.row_sweep=self.ui_sweep
            self.rows=RowRatings();self.has_scanned=True;self.sweep_reads=0;self.board_skipped=0;self.frame_stats=[];self.finish_since=0.;self.skip_details={};self.best_board=[];self.board_frames=[];self.board_seen=0;self.observed.clear()
        while True:
            try:epoch,reason,val,anchor,sweep_id=self.sweep.results.get_nowait()
            except queue.Empty:break
            if epoch!=self.epoch:continue
            if reason=="board":
                if sweep_id==self.ui_sweep:
                    if anchor:self.frame_stats=(self.frame_stats+[anchor])[-16:]
                    self.finish_since=0.
                if sweep_id==self.ui_sweep and val:
                    self.board_frames.append(val)
                    # Bound stored data to current sweep; only vehicle names and
                    # ratings, never player names or screenshots.
                    self.board_frames=self.board_frames[-12:]
                    self.board_seen=max(map(len,self.board_frames),default=0)
                    self.update_result()
                continue
            if reason.endswith("error"):self.status.setText("Scanner error: "+reason)
        pending=self.sweep.frames.unfinished_tasks
        self.scanlabel.setText(f"{len(self.board_frames)} scans  |  {pending} pending"+(f"  |  {self.sweep.dropped} dropped" if self.sweep.dropped else ""))
        # Show a separate nonactivating bar only while scanning or OCR is
        # finishing and the game remains foreground.
        foreground=(self.sweep.last_hwnd!=0 and u.GetForegroundWindow()==self.sweep.last_hwnd)
        if foreground and (self.sweep.active or pending):
            self.overlay.begin()
        elif not foreground:self.overlay.cancel()
        else:self.overlay.finish()
        # The result itself remains audio-only.
        # Announce exactly once after each deliberate held-Tab sweep.
        finished=not self.sweep.active and pending==0 and self.sweep.results.empty()
        if not finished:self.finish_since=0.
        elif not self.finish_since:self.finish_since=now
        if self.has_scanned and self.ui_sweep>self.spoken_sweep and finished and now-self.finish_since>=.10 and (self.own_options or not self.board_frames or now-self.finish_since>=1.8):
            self.spoken_sweep=self.ui_sweep
            self.update_result();key=self.verdict_key
            try:speak_tier(key)
            except Exception:self.status.setText("Voice playback unavailable")
            self.debug_until=time.monotonic()+5.
            try:
                payload={"time":time.time(),"frames":len(self.frame_stats),"nonempty_frames":len(self.board_frames),"seen":max(self.board_seen,self.solver_diagnostics.get("used",0)),"verified":self.solver_diagnostics.get("exact",0),"skipped":self.solver_diagnostics.get("unresolved",0),"dropped_frames":self.sweep.dropped,"frame_stats":self.frame_stats,"voice":key,"solver":self.solver_diagnostics}
                for file,data in (("consensus-diagnostics.json",payload),("board-diagnostics.json",max(self.frame_stats,key=lambda f:f.get("matched_rows",0),default={}))):
                    target=STATE/file;temp=target.with_suffix(".tmp")
                    temp.write_text(json.dumps(data),encoding="utf-8");temp.replace(target)
            except OSError:pass
            self.update_result()
        mode=self.result_display.currentData()
        visible=(mode!="off" and self.debug_until>now and not self.sweep.active and pending==0
                 and (mode!="main" or foreground) and not (self.settings_open and mode=="second"))
        if visible:self.result_popup.show_at(mode)
        else:self.result_popup.hide()
        if not self.settings_open and self.isVisible():self.hide()
    def quit(self):
        self.timer.stop();self.ready_timer.stop();self.ready_popup.hide();self.overlay.cancel();self.result_popup.hide();self.sweep.close();self.telex.shutdown(wait=False,cancel_futures=True);self.tray.hide();QApplication.quit()
    def closeEvent(self,event):
        self.settings_open=False;self.controls.hide();self.hide();event.ignore()
def main():
    app=QApplication(sys.argv);app.setQuitOnLastWindowClosed(False);win=Monitor()
    screens=app.screens();primary=app.primaryScreen();others=[s for s in screens if s!=primary]
    if others:
        target=next((x for x in others if x.geometry().height()>x.geometry().width()),others[0]);g=target.availableGeometry()
        win.move(g.x()+18,g.y()+18)
    if "--settings" in sys.argv:win.settings(True)
    else:QTimer.singleShot(100,win.ready)
    return app.exec()
if __name__=="__main__":sys.exit(main())
