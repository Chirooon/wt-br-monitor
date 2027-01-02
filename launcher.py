import sys,ctypes,json,os,contextlib,io,wave
from pathlib import Path
from runtime_paths import ROOT,STATE
def run():
    if len(sys.argv)==4 and sys.argv[1]=="--speech":
        from duck_voice import play
        play(sys.argv[2],int(sys.argv[3]));return 0
    if len(sys.argv)==4 and sys.argv[1]=="--guard":
        from duck_voice import guard
        p=Path(sys.argv[2]).resolve()
        if p.parent==STATE and p.name.startswith("duck-session-"):guard(p,int(sys.argv[3]))
        return 0
    if len(sys.argv)==3 and sys.argv[1]=="--verify-package":
        report=Path(sys.argv[2]);result={}
        try:
            import br_monitor as b
            from duck_voice import select_voice,KEYS
            from voice_profiles import PROFILES
            from PySide6.QtWidgets import QApplication
            os.environ["QT_QPA_PLATFORM"]="offscreen"
            app=QApplication([])
            with contextlib.redirect_stdout(io.StringIO()):b.selftest()
            cat=b.Catalog();assert len(cat.by_id)>1000
            assert cat.possible_ratings("A-IOA")==cat.possible_ratings("A-10A")
            assert cat.possible_ratings("Spitfire LF...")
            from range_solver import solve
            ev=[(0,frozenset((37,)),frozenset((0,1)),"fixed"),(0,frozenset((40,)),frozenset((0,1)),"fixed")]
            assert solve({38},ev)==([(38,40)],"normal")
            for profile in PROFILES:
                for key in KEYS:
                    _,p=select_voice(key,profile=profile,engine="natural")
                    assert p is not None, (profile,key)
                    with wave.open(str(p),"rb") as f:assert .25<f.getnframes()/f.getframerate()<6.5
            from voice_output import VoiceOutput,SESSION_TAG
            _,p=select_voice("up07",profile="control",engine="natural")
            with wave.open(str(p),"rb") as f:assert f.getsampwidth()==2
            voice=VoiceOutput(p)
            try:
                assert SESSION_TAG in voice.control.GetSessionIdentifier().casefold()
                assert abs(voice.volume.GetMasterVolume()-1.)<.001 and not voice.volume.GetMute()
            finally:voice.close()
            o=b.OCR();o.warm();o.close()
            bar=b.ScanOverlay();result_overlay=b.ResultOverlay()
            result={"ok":True,"catalog":len(cat.by_id),"voice_profiles":len(PROFILES),"ocr":"ready","qt":"ready","voice_output":"isolated"}
        except BaseException as e:result={"ok":False,"error":repr(e)}
        report.write_text(json.dumps(result),encoding="utf-8")
        return 0 if result["ok"] else 1
    k=ctypes.windll.kernel32;k.CreateMutexW.restype=ctypes.c_void_p
    k.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]
    handle=k.CreateMutexW(None,False,"Local\\WTBRMonitorPublic-v1")
    if k.GetLastError()==183:
        ctypes.windll.user32.MessageBoxW(None,"WT BR Monitor is already running. Double-click its tray icon to open settings.","WT BR Monitor",64)
        return 0
    import br_monitor
    return br_monitor.main()
if __name__=="__main__":sys.exit(run())
