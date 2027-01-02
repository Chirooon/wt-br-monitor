"""Render short PCM WAV clips into a dedicated Windows audio session."""
from ctypes import HRESULT, POINTER, c_ubyte, c_uint32, memmove, byref
from comtypes import COMMETHOD, GUID, IUnknown, CLSCTX_ALL
from pycaw.pycaw import AudioUtilities
from pycaw.api.audioclient import IAudioClient, ISimpleAudioVolume
from pycaw.api.audioclient.depend import WAVEFORMATEX
from pycaw.api.audiopolicy import IAudioSessionControl, IAudioSessionControl2
import wave, time

SESSION_GUID=GUID("{71C715A1-7C8D-4F86-9D31-255B576D38A2}")
SESSION_TAG=str(SESSION_GUID).casefold()

class IAudioRenderClient(IUnknown):
    _iid_=GUID("{F294ACFC-3146-4483-A7BF-ADDCA7C260E2}")
    _methods_=(
        COMMETHOD([], HRESULT, "GetBuffer",
                  (["in"],c_uint32,"frames"),(["out"],POINTER(POINTER(c_ubyte)),"data")),
        COMMETHOD([], HRESULT, "ReleaseBuffer",
                  (["in"],c_uint32,"frames"),(["in"],c_uint32,"flags")),
    )

class VoiceOutput:
    def __init__(self,path):
        with wave.open(str(path),"rb") as f:
            self.channels=f.getnchannels()
            self.rate=f.getframerate()
            self.width=f.getsampwidth()
            self.frames=f.getnframes()
            self.data=f.readframes(self.frames)
        if self.width!=2 or self.channels not in (1,2):
            raise ValueError("Expected 16-bit mono or stereo voice WAV")
        self.block=self.width*self.channels
        self.pos=0
        self.device=AudioUtilities.GetSpeakers()
        if self.device is None:raise RuntimeError("No default playback device")
        device=self.device._dev
        self.client=device.Activate(IAudioClient._iid_,CLSCTX_ALL,None).QueryInterface(IAudioClient)
        fmt=WAVEFORMATEX(1,self.channels,self.rate,self.rate*self.block,self.block,self.width*8,0)
        # Shared mode, automatic PCM conversion, high-quality resampling, no persisted attenuation.
        self.client.Initialize(0,0x88080000,5_000_000,0,byref(fmt),byref(SESSION_GUID))
        self.buffer_frames=self.client.GetBufferSize()
        self.render=self.client.GetService(IAudioRenderClient._iid_).QueryInterface(IAudioRenderClient)
        self.volume=self.client.GetService(ISimpleAudioVolume._iid_).QueryInterface(ISimpleAudioVolume)
        self.control=self.client.GetService(IAudioSessionControl._iid_).QueryInterface(IAudioSessionControl2)
        self.control.SetDisplayName("WT BR Monitor Voice",None)
        try:self.control.SetDuckingPreferences(1)
        except Exception:pass
        # The dedicated session is never used for system sounds or other Python programs.
        self.volume.SetMasterVolume(1.0,None)
        self.volume.SetMute(0,None)
        self.started=False

    def fill(self):
        n=min(self.frames-self.pos,self.buffer_frames-self.client.GetCurrentPadding())
        if n>0:
            dst=self.render.GetBuffer(n)
            start=self.pos*self.block
            memmove(dst,self.data[start:start+n*self.block],n*self.block)
            self.render.ReleaseBuffer(n,0)
            self.pos+=n

    def start(self):
        self.fill()
        self.client.Start()
        self.started=True

    def pump(self):
        self.fill()
        return self.pos<self.frames or self.client.GetCurrentPadding()>0

    def close(self):
        if self.started:
            try:self.client.Stop()
            except Exception:pass
            self.started=False
        self.control=self.volume=self.render=self.client=None