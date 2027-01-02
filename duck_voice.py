"""Local speech playback with temporary default-playback-session ducking.
Never touches microphone, system master volume, or non-default render devices.
"""
from pathlib import Path
import sys,os,time,json,subprocess,wave,psutil,random,ctypes
from runtime_paths import ROOT,STATE,helper_args
from pycaw.pycaw import AudioUtilities
from voice_output import VoiceOutput,SESSION_TAG
from voice_profiles import PROFILES,ENGINES,load_profile,load_engine
GAIN=.1  # -20 dB relative to each other app's own current volume
FADE_DOWN=.30
FADE_UP=.45
KEYS={"down","up03","up07","up10","min03","min07","range03","range07","range10","unknown"}
def snapshot():
    return AudioUtilities.GetAllSessions()
def save_ledger(path,rows):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows),encoding="utf-8");os.replace(tmp,path)
def restore_rows(rows,sessions=None):
    if sessions is None:sessions=snapshot()
    by_id={s.InstanceIdentifier:s for s in sessions}
    for r in rows:
        try:
            s=by_id.get(r["id"])
            if not s:continue
            vol=s.SimpleAudioVolume;current=vol.GetMasterVolume()
            # Respect a user's explicit slider change while the voice spoke.
            if not r.get("abandoned") and any(abs(current-x)<.002 for x in (r.get("last",r["duck"]),r.get("previous",r["duck"]))):
                vol.SetMasterVolume(r["old"],None)
        except Exception:pass
def restore_ledger(path):
    try:
        rows=json.loads(path.read_text(encoding="utf-8"))
        restore_rows(rows)
    except Exception:pass
def guard(path,owner):
    deadline=time.monotonic()+10
    while time.monotonic()<deadline and psutil.pid_exists(owner):
        if not path.exists():return
        time.sleep(.15)
    if path.exists():restore_ledger(path)
def ramp(rows,selected,sessions,target,duration,ledger=None):
    """Smoothstep in decibels, not a series of abrupt full-level changes."""
    by_id={s.InstanceIdentifier:s for s in sessions}
    active=[]
    for r in selected:
        try:
            if r.get("abandoned"):continue
            s=by_id.get(r["id"])
            if not s:continue
            vol=s.SimpleAudioVolume;current=vol.GetMasterVolume()
            last=r.get("last",r["duck"])
            if abs(current-last)>.002:
                r["abandoned"]=True;continue
            active.append((r,vol,max(current,1e-6),max(r[target],1e-6)))
        except Exception:pass
    if not active:return
    started=time.monotonic()
    while active:
        t=min(1.,(time.monotonic()-started)/duration)
        eased=t*t*(3-2*t)
        steps=[];remaining=[]
        for r,vol,start,end in active:
            try:
                current=vol.GetMasterVolume()
                if abs(current-r.get("last",r["duck"]))>.002:
                    r["abandoned"]=True;continue
                value=r[target] if t>=1 else start*((end/start)**eased)
                r["previous"]=r.get("last",current);r["last"]=value
                steps.append((r,vol,value));remaining.append((r,vol,start,end))
            except Exception:pass
        # The watchdog can recover either side of an interrupted write.
        if ledger:save_ledger(ledger,rows)
        for r,vol,val in steps:
            try:vol.SetMasterVolume(val,None)
            except Exception:pass
        if t>=1:break
        active=remaining
        time.sleep(.015)
def duck_new(rows,sessions,skip,ledger=None,duration=FADE_DOWN):
    known={r["id"] for r in rows};fresh=[]
    for s in sessions:
        try:
            pid=s.ProcessId
            if pid in skip or pid==0 or int(s.State)!=1 or s.InstanceIdentifier in known:continue
            if SESSION_TAG in s.Identifier.casefold():continue
            vol=s.SimpleAudioVolume;old=vol.GetMasterVolume()
            if vol.GetMute() or old<=.001:continue
            target=old*GAIN
            r={"id":s.InstanceIdentifier,"old":old,"duck":target,"last":old,"previous":old}
            rows.append(r);fresh.append(r);known.add(r["id"])
        except Exception:pass
    if fresh:ramp(rows,fresh,sessions,"duck",duration,ledger)
def fade_restore(rows,sessions=None,ledger=None):
    if sessions is None:sessions=snapshot()
    ramp(rows,rows,sessions,"old",FADE_UP,ledger)
NICKNAMES=("sweetheart","honey","darling","sunshine","baby","dearest")
def select_voice(key,previous=None,profile=None,engine=None):
    if key not in KEYS:return None,None
    profile=profile or load_profile();engine=engine or load_engine()
    if profile not in PROFILES or engine not in ENGINES:return None,None
    if profile!="asmr":
        path=ROOT/"voice-kokoro"/profile/(key+".wav")
        return (profile,path) if path.is_file() else (None,None)
    folder=ROOT/"voice-kokoro"/"asmr-personal"
    available={}
    for nick in NICKNAMES:
        path=folder/(key+("" if nick=="sweetheart" else "-"+nick)+".wav")
        if path.is_file() and path.stat().st_size>10000:available[nick]=path
    if not available:return None,None
    options=[n for n in available if n!=previous] or list(available)
    nick=random.choice(options)
    return nick,available[nick]
def play(key,parent):
    last=STATE/"voice-last-nickname.json"
    try:previous=json.loads(last.read_text(encoding="utf-8")).get("nickname")
    except Exception:previous=None
    nick,path=select_voice(key,previous)
    if path is None:return
    if nick in NICKNAMES:
        try:last.write_text(json.dumps({"nickname":nick}),encoding="utf-8")
        except OSError:pass
    if key not in KEYS or not path.is_file():return
    with wave.open(str(path),"rb") as f:duration=f.getnframes()/f.getframerate()
    if not .25<duration<6.5:return
    play_isolated(path,parent,duration)

def play_isolated(path,parent,duration):
    # Prevent a freshly restarted scanner from fighting a still-restoring announcer.
    k=ctypes.windll.kernel32
    k.CreateMutexW.restype=ctypes.c_void_p
    k.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]
    k.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_uint32]
    k.ReleaseMutex.argtypes=[ctypes.c_void_p]
    k.CloseHandle.argtypes=[ctypes.c_void_p]
    mutex=k.CreateMutexW(None,False,"Local\\WTBRMonitorVoiceExclusive-v2")
    if not mutex:return
    locked=k.WaitForSingleObject(mutex,1500) in (0,0x80)
    if not locked:
        k.CloseHandle(mutex);return
    output=None
    pid=os.getpid();ledger=STATE/f"duck-session-{pid}.json"
    rows=[]
    try:
        # Initialize the dedicated stream before lowering other applications.
        try:output=VoiceOutput(path)
        except Exception:
            time.sleep(.15)
            output=VoiceOutput(path)
        for stale in STATE.glob("duck-session-*.json"):
            try:
                owner=int(stale.stem.rsplit("-",1)[1])
                if not psutil.pid_exists(owner):restore_ledger(stale);stale.unlink(missing_ok=True)
            except Exception:pass
        save_ledger(ledger,rows)
        subprocess.Popen(helper_args("--guard",str(ledger),str(pid)),creationflags=subprocess.CREATE_NO_WINDOW)
        skip={pid,parent}
        duck_new(rows,snapshot(),skip,ledger)
        output.start()
        deadline=time.monotonic()+duration+1.5
        next_duck=time.monotonic()+.12
        while time.monotonic()<deadline and output.pump():
            now=time.monotonic()
            if now>=next_duck:
                duck_new(rows,snapshot(),skip,ledger,duration=.12)
                next_duck=time.monotonic()+.12
            time.sleep(.018)
    except Exception as exc:
        # Only technical diagnostics, never the chosen announcement or user data.
        try:(STATE/"voice-output-error.txt").write_text(f"{type(exc).__name__}: {exc}",encoding="utf-8")
        except OSError:pass
    finally:
        try:
            if output:output.close()
            if rows:
                try:fade_restore(rows,ledger=ledger)
                finally:restore_rows(rows)
            ledger.unlink(missing_ok=True)
        finally:
            k.ReleaseMutex(mutex);k.CloseHandle(mutex)

if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="--guard":
        path=Path(sys.argv[2]).resolve()
        if path.parent==STATE and path.name.startswith("duck-session-"):guard(path,int(sys.argv[3]))
    elif len(sys.argv)==3:play(sys.argv[1],int(sys.argv[2]))
