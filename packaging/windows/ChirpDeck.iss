; ChirpDeck per-user Windows installer.
; Built by packaging/windows/build.ps1. Defaults to LocalAppData so Setup
; does not need administrator rights.

#ifndef MyAppVersion
  #define MyAppVersion "0.10.1"
#endif
#ifndef StagingDir
  #define StagingDir "staging"
#endif
#ifndef OutputDir
  #define OutputDir "dist"
#endif

#define MyAppName "ChirpDeck"
#define MyAppPublisher "GateShark"
#define MyAppURL "https://github.com/GateShark/ChirpDeck"
#define MyAppExeName "python\pythonw.exe"
#define CH340Url "https://www.wch-ic.com/downloads/CH341SER_EXE.html"

[Setup]
AppId={{8F3C1A72-6B4E-4D91-9C2A-7E5B0D4F8A11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={localappdata}\Programs\ChirpDeck
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=ChirpDeck-Setup-{#MyAppVersion}
SetupIconFile=..\..\assets\chirpdeck.ico
UninstallDisplayIcon={app}\assets\chirpdeck.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
DirExistsWarning=no
AllowNoIcons=yes
LicenseFile=..\..\LICENSE
InfoAfterFile=finish-notes.txt

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: checkedonce
Name: "startmenuicon"; Description: "Create a &Start Menu shortcut"; GroupDescription: "Shortcuts:"; Flags: checkedonce
Name: "ch340driver"; Description: "Open the CH340 USB-serial driver download page after setup (optional, needs internet)"; GroupDescription: "Programming cable:"; Flags: unchecked

[Files]
Source: "{#StagingDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autodesktop}\ChirpDeck"; Filename: "{app}\{#MyAppExeName}"; Parameters: """{app}\launch.py"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\chirpdeck.ico"; Tasks: desktopicon; Comment: "ChirpDeck radio programmer"
Name: "{group}\ChirpDeck"; Filename: "{app}\{#MyAppExeName}"; Parameters: """{app}\launch.py"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\chirpdeck.ico"; Tasks: startmenuicon; Comment: "ChirpDeck radio programmer"
Name: "{group}\Uninstall ChirpDeck"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Parameters: """{app}\launch.py"""; Description: "Launch ChirpDeck"; Flags: nowait postinstall skipifsilent
Filename: "{#CH340Url}"; Description: "Open the CH340 driver download page"; Flags: postinstall shellexec skipifsilent unchecked; Tasks: ch340driver

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
function InitializeUninstall(): Boolean;
begin
  Result := True;
end;
