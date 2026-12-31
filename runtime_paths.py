from pathlib import Path
import os,sys
ROOT=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent))
STATE=Path(os.environ["LOCALAPPDATA"])/"WT BR Monitor App"
STATE.mkdir(parents=True,exist_ok=True)
def helper_args(*args):
    if getattr(sys,"frozen",False):return [sys.executable,*args]
    return [sys.executable,str(ROOT/"launcher.py"),*args]
