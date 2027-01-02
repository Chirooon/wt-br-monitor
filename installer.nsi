Unicode true
Name "WT BR Monitor"
OutFile "dist\WT-BR-Monitor-1.1.1-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\WT BR Monitor"
RequestExecutionLevel user
Icon "app.ico"
UninstallIcon "app.ico"
VIProductVersion "1.1.1.0"
VIAddVersionKey "ProductName" "WT BR Monitor"
VIAddVersionKey "FileDescription" "WT BR Monitor Setup"
VIAddVersionKey "FileVersion" "1.1.1"
VIAddVersionKey "LegalCopyright" "WT BR Monitor contributors"
!include "MUI2.nsh"
!include "nsDialogs.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
Var VoiceProfile
Var VoiceControl
Var VoiceRadio
Var VoiceSecret
Var VoiceBritish
Var VoiceASMR
Var PreviewButton
Var VoiceDialog
Var PreviewFile
!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
Page custom VoicePage VoiceLeave
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\WTBRMonitor.exe"
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\WT BR Monitor"
  StrCpy $VoiceProfile "control"
  ${GetParameters} $0
  ${GetOptions} $0 "/VOICE=" $1
  ${If} $1 == "asmr"
  ${OrIf} $1 == "copilot"
  ${OrIf} $1 == "secret"
  ${OrIf} $1 == "british"
  ${OrIf} $1 == "control"
    StrCpy $VoiceProfile $1
  ${EndIf}
  System::Call 'kernel32::OpenMutexW(i 0x100000, i 0, w "Local\WTBRMonitorPublic-v1")p.r0'
  ${If} $0 != 0
    System::Call 'kernel32::CloseHandle(p r0)'
    MessageBox MB_OK|MB_ICONEXCLAMATION "Please quit WT BR Monitor from the tray before installing."
    Abort
  ${EndIf}
FunctionEnd

Function VoicePage
  !insertmacro MUI_HEADER_TEXT "Choose your voice" "Hear a sample. Existing choices are kept on updates."
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File /oname=control.wav "voice-kokoro\control\up07.wav"
  File /oname=copilot.wav "voice-kokoro\copilot\up07.wav"
  File /oname=secret.wav "voice-kokoro\secret\up07.wav"
  File /oname=british.wav "voice-kokoro\british\up07.wav"
  File /oname=asmr.wav "voice-kokoro\asmr-personal\up07.wav"
  nsDialogs::Create 1018
  Pop $VoiceDialog
  ${If} $VoiceDialog == error
    Abort
  ${EndIf}
  ${NSD_CreateFirstRadioButton} 0 0u 100% 14u "Mission Control - clear, professional female"
  Pop $VoiceControl
  ${NSD_CreateRadioButton} 0 22u 100% 14u "Radio Copilot - military radio style"
  Pop $VoiceRadio
  ${NSD_CreateRadioButton} 0 44u 100% 14u "Secret Service - firm, deep male"
  Pop $VoiceSecret
  ${NSD_CreateRadioButton} 0 66u 100% 14u "British Briefing - calm British male"
  Pop $VoiceBritish
  ${NSD_CreateRadioButton} 0 88u 100% 14u "Mommy ASMR - soft, reassuring female"
  Pop $VoiceASMR
  ${If} $VoiceProfile == "copilot"
    ${NSD_Check} $VoiceRadio
  ${ElseIf} $VoiceProfile == "secret"
    ${NSD_Check} $VoiceSecret
  ${ElseIf} $VoiceProfile == "british"
    ${NSD_Check} $VoiceBritish
  ${ElseIf} $VoiceProfile == "asmr"
    ${NSD_Check} $VoiceASMR
  ${Else}
    ${NSD_Check} $VoiceControl
  ${EndIf}
  ${NSD_CreateButton} 0 116u 112u 20u "Preview selected voice"
  Pop $PreviewButton
  ${NSD_OnClick} $PreviewButton VoicePreview
  ${NSD_CreateLabel} 0 143u 100% 20u "Voice previews are played locally. No Internet connection needed."
  Pop $0
  GetFunctionAddress $0 VoiceBack
  nsDialogs::OnBack $0
  nsDialogs::Show
FunctionEnd

Function ReadVoice
  StrCpy $VoiceProfile "control"
  ${NSD_GetState} $VoiceRadio $0
  ${If} $0 == ${BST_CHECKED}
    StrCpy $VoiceProfile "copilot"
  ${EndIf}
  ${NSD_GetState} $VoiceSecret $0
  ${If} $0 == ${BST_CHECKED}
    StrCpy $VoiceProfile "secret"
  ${EndIf}
  ${NSD_GetState} $VoiceBritish $0
  ${If} $0 == ${BST_CHECKED}
    StrCpy $VoiceProfile "british"
  ${EndIf}
  ${NSD_GetState} $VoiceASMR $0
  ${If} $0 == ${BST_CHECKED}
    StrCpy $VoiceProfile "asmr"
  ${EndIf}
FunctionEnd

Function VoicePreview
  Pop $0
  Call ReadVoice
  StrCpy $PreviewFile "$PLUGINSDIR\$VoiceProfile.wav"
  System::Call 'winmm::PlaySoundW(w "$PreviewFile", p 0, i 0x20003)i.r0'
  ${If} $0 == 0
    MessageBox MB_OK|MB_ICONEXCLAMATION "Could not play the local voice preview."
  ${EndIf}
FunctionEnd

Function VoiceBack
  Call ReadVoice
  System::Call 'winmm::PlaySoundW(p 0, p 0, i 0)i.r0'
FunctionEnd

Function VoiceLeave
  Call VoiceBack
FunctionEnd


Function un.onInit
  ${If} $INSTDIR != "$LOCALAPPDATA\Programs\WT BR Monitor"
    MessageBox MB_OK|MB_ICONEXCLAMATION "Uninstaller is not in the expected app folder."
    Abort
  ${EndIf}
  System::Call 'kernel32::OpenMutexW(i 0x100000, i 0, w "Local\WTBRMonitorPublic-v1")p.r0'
  ${If} $0 != 0
    System::Call 'kernel32::CloseHandle(p r0)'
    MessageBox MB_OK|MB_ICONEXCLAMATION "Please quit WT BR Monitor from the tray before uninstalling."
    Abort
  ${EndIf}
FunctionEnd
Section "Install"
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  File /r "dist\WTBRMonitor\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateDirectory "$LOCALAPPDATA\WT BR Monitor App"
  IfFileExists "$LOCALAPPDATA\WT BR Monitor App\voice-settings.json" keep_settings
  FileOpen $0 "$LOCALAPPDATA\WT BR Monitor App\voice-settings.json" w
  FileWrite $0 '{$\"profile$\":$\"$VoiceProfile$\",$\"engine$\":$\"natural$\",$\"display$\":$\"second$\"}'
  FileClose $0
  keep_settings:
  CreateDirectory "$SMPROGRAMS\WT BR Monitor"
  CreateShortcut "$SMPROGRAMS\WT BR Monitor\WT BR Monitor.lnk" "$INSTDIR\WTBRMonitor.exe"
  CreateShortcut "$SMPROGRAMS\WT BR Monitor\Uninstall.lnk" "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WTBRMonitor" "DisplayName" "WT BR Monitor"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WTBRMonitor" "DisplayVersion" "1.1.1"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WTBRMonitor" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WTBRMonitor" "DisplayIcon" "$INSTDIR\WTBRMonitor.exe"
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WTBRMonitor" "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WTBRMonitor" "NoRepair" 1
SectionEnd
Section "Uninstall"
  SetShellVarContext current
  Delete "$SMPROGRAMS\WT BR Monitor\WT BR Monitor.lnk"
  Delete "$SMPROGRAMS\WT BR Monitor\Uninstall.lnk"
  RMDir "$SMPROGRAMS\WT BR Monitor"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\WTBRMonitor"
  Delete "$INSTDIR\WTBRMonitor.exe"
  Delete "$INSTDIR\README.md"
  Delete "$INSTDIR\THIRD-PARTY-NOTICES.md"
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\THIRD-PARTY-LICENSES"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
