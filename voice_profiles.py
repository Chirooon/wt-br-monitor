"""Persisted, strictly allowlisted voice choice for the BR monitor."""
from pathlib import Path
import json,os
from runtime_paths import STATE
SETTINGS=STATE/"voice-settings.json"
PROFILES={
    "asmr":("Mommy ASMR","Soft, reassuring and slow. Random nickname first."),
    "copilot":("Radio Copilot","Short military-style game callouts with walkie-talkie audio."),
    "secret":("Secret Service","Deep, firm voice addressing Mister President."),
    "control":("Mission Control","Clear female flight-computer briefing."),
    "british":("British Briefing","Dry, calm British gentleman-style callouts."),
}
ENGINES={"natural":"Natural (Kokoro)"}
DISPLAYS={"second":"Second monitor","main":"In-game overlay","off":"Hidden (voice only)"}
def _load():
    try:return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:return {}
def load_profile():
    p=_load().get("profile","control")
    return p if p in PROFILES else "control"
def load_engine():
    e=_load().get("engine","natural")
    return e if e in ENGINES else "natural"
def load_display():
    d=_load().get("display","second")
    return d if d in DISPLAYS else "second"
def _save():
    return {"profile":load_profile(),"engine":load_engine(),"display":load_display()}
def _write(values):
    p=SETTINGS.with_suffix(".tmp")
    p.write_text(json.dumps(values,indent=2),encoding="utf-8");os.replace(p,SETTINGS)
def save_profile(profile):
    if profile not in PROFILES:raise ValueError("Invalid voice profile")
    data=_save();data["profile"]=profile;_write(data)
def save_engine(engine):
    if engine not in ENGINES:raise ValueError("Invalid speech engine")
    data=_save();data["engine"]=engine;_write(data)

def save_display(display):
    if display not in DISPLAYS:raise ValueError("Invalid result display")
    data=_save();data["display"]=display;_write(data)
