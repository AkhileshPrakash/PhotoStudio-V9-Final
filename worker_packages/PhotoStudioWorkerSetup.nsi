!include "MUI2.nsh"
Name "PhotoStudio Worker v7.0.0"
OutFile "PhotoStudioWorkerSetup.exe"
InstallDir "$LOCALAPPDATA\PhotoStudioWorker"
RequestExecutionLevel user
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_LANGUAGE "English"

Section "Install"
  SetOutPath "$INSTDIR"
  File "_nsis_stage\worker.py"
  File "_nsis_stage\diagnostic.py"
  File "_nsis_stage\worker_ed25519_public.pem"
  File "_nsis_stage\PhotoStudioWorker_Bootstrap.bat"
  File "_nsis_stage\LaunchWorker.bat"
  SetOutPath "$INSTDIR\models"
  File "_nsis_stage\\models\\face_detection_yunet_2023mar.onnx"
  File "_nsis_stage\\models\\face_recognition_sface_2021dec.onnx"
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateDirectory "$SMPROGRAMS\PhotoStudio Worker"
  CreateShortCut "$SMPROGRAMS\PhotoStudio Worker\PhotoStudio Worker.lnk" "$INSTDIR\LaunchWorker.bat"
  CreateShortCut "$SMPROGRAMS\PhotoStudio Worker\Repair Dependencies.lnk" "$INSTDIR\PhotoStudioWorker_Bootstrap.bat"
  CreateShortCut "$SMPROGRAMS\PhotoStudio Worker\Uninstall.lnk" "$INSTDIR\Uninstall.exe"
  CreateShortCut "$DESKTOP\PhotoStudio Worker.lnk" "$INSTDIR\LaunchWorker.bat"
  Exec '"$INSTDIR\PhotoStudioWorker_Bootstrap.bat"'
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\PhotoStudio Worker.lnk"
  RMDir /r "$SMPROGRAMS\PhotoStudio Worker"
  RMDir /r "$INSTDIR"
SectionEnd
