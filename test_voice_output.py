"""Audio isolation and ducking regression tests. No real app volumes are changed."""
import duck_voice as d
from voice_output import SESSION_TAG,VoiceOutput
from pathlib import Path
import tempfile,wave,time,sys

class Vol:
    def __init__(self,value=1.):self.value=value
    def GetMasterVolume(self):return self.value
    def GetMute(self):return False
    def SetMasterVolume(self,v,_):self.value=v
class S:
    def __init__(self,pid,i):
        self.ProcessId=pid;self.Identifier=i;self.InstanceIdentifier=i+str(pid)
        self.State=1;self.SimpleAudioVolume=Vol()
def mock_test():
    voice=S(5123,SESSION_TAG);game=S(4111,"game")
    rows=[]
    d.duck_new(rows,[voice,game],set(),duration=.02)
    assert abs(voice.SimpleAudioVolume.value-1.)<.001
    assert abs(game.SimpleAudioVolume.value-.1)<.001
    d.fade_restore(rows,[voice,game])
    assert abs(game.SimpleAudioVolume.value-1.)<.001
def device_test():
    # A silent audio stream tests the actual endpoint without playing a voice.
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/"silent.wav"
        with wave.open(str(path),"wb") as w:
            w.setparams((1,2,24000,0,"NONE","not compressed"))
            w.writeframes(bytes(24000*2))
        old=VoiceOutput(path)
        try:
            old.volume.SetMasterVolume(.03,None);old.volume.SetMute(1,None)
            new=VoiceOutput(path)
            try:
                assert SESSION_TAG in new.control.GetSessionIdentifier().casefold()
                assert abs(new.volume.GetMasterVolume()-1.)<.001 and not new.volume.GetMute()
                new.start();deadline=time.monotonic()+3
                while new.pump() and time.monotonic()<deadline:time.sleep(.02)
                assert new.pos==new.frames
            finally:new.close()
        finally:old.close()
if __name__=="__main__":
    mock_test()
    if "--device" in sys.argv:device_test()
    print("PASS: voice session excluded from ducking; other session restored"+("; dedicated output recovered from mute" if "--device" in sys.argv else ""))