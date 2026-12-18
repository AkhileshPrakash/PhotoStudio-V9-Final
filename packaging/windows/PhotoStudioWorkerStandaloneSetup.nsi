; PhotoStudio V9 RC3 (Acceptance Preview) — Windows Standalone Worker NSIS Installer
!include "MUI2.nsh"

Name "PhotoStudio V9 Worker (RC3 Acceptance Preview)"
OutFile "${OUT_FILE}"
InstallDir "$PROGRAMFILES64\PhotoStudio-V9-RC3-Worker"
InstallDirRegKey HKLM "Software\PhotoStudioV9RC3Worker" "InstallDir"
RequestExecutionLevel admin

!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\PhotoStudioWorker.exe"
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "English"

Section "PhotoStudio V9 Standalone Worker" SecMain
    SetOutPath "$INSTDIR"
    File /r "${SRC_DIR}\*.*"

    WriteRegStr HKLM "Software\PhotoStudioV9RC3Worker" "InstallDir" "$INSTDIR"
    WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\PhotoStudioV9RC3Worker" "DisplayName" "PhotoStudio V9 Worker (RC3 Acceptance Preview)"
    WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\PhotoStudioV9RC3Worker" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\PhotoStudioV9RC3Worker" "DisplayVersion" "9.0.0-rc3"
    WriteUninstaller "$INSTDIR\Uninstall.exe"

    CreateDirectory "$SMPROGRAMS\PhotoStudio V9 RC3"
    CreateShortcut "$SMPROGRAMS\PhotoStudio V9 RC3\PhotoStudio Worker.lnk" "$INSTDIR\PhotoStudioWorker.exe"
    CreateShortcut "$SMPROGRAMS\PhotoStudio V9 RC3\Uninstall PhotoStudio Worker.lnk" "$INSTDIR\Uninstall.exe"
    CreateShortcut "$DESKTOP\PhotoStudio V9 Worker (RC3).lnk" "$INSTDIR\PhotoStudioWorker.exe"
SectionEnd

Section "Uninstall"
    Delete "$DESKTOP\PhotoStudio V9 Worker (RC3).lnk"
    Delete "$SMPROGRAMS\PhotoStudio V9 RC3\PhotoStudio Worker.lnk"
    Delete "$SMPROGRAMS\PhotoStudio V9 RC3\Uninstall PhotoStudio Worker.lnk"
    RMDir "$SMPROGRAMS\PhotoStudio V9 RC3"
    RMDir /r "$INSTDIR"
    DeleteRegKey HKLM "Software\PhotoStudioV9RC3Worker"
    DeleteRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\PhotoStudioV9RC3Worker"
SectionEnd
