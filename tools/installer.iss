; MalCrypt - Inno Setup script (installer edition for Windows).
; Built in CI from the PyInstaller onedir bundle:
;   ISCC /DAppVersion=1.1.6 tools\installer.iss

#ifndef AppVersion
#define AppVersion "1.1.6"
#endif

[Setup]
AppId={{8E5F1A2C-3D64-4B7A-9C1E-0F26B84D5A37}}
AppName=MalCrypt
AppVersion={#AppVersion}
AppPublisher=RVMXL
AppPublisherURL=https://github.com/RVMXL/malcrypt
DefaultDirName={autopf}\MalCrypt
DefaultGroupName=MalCrypt
DisableProgramGroupPage=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\icons\malcrypt.ico
UninstallDisplayIcon={app}\malcrypt.exe
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=malcrypt-{#AppVersion}-win64-installer
Compression=lzma2
SolidCompression=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\malcrypt\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\MalCrypt"; Filename: "{app}\malcrypt.exe"
Name: "{autodesktop}\MalCrypt"; Filename: "{app}\malcrypt.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\malcrypt.exe"; Description: "{cm:LaunchProgram,MalCrypt}"; Flags: nowait postinstall skipifsilent
