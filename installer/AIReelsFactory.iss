#define AppName "AI Reels Factory"
#define AppVersion "0.1.0"
#ifndef AppDist
  #define AppDist "..\build\nuitka\__main__.dist"
#endif
#ifndef OutputDir
  #define OutputDir "..\build\installer"
#endif

[Setup]
AppId={{8E7C82B1-56EA-4ACD-A9E0-2D85B5A3A51C}
AppName={#AppName}
AppVersion={#AppVersion}
ArchitecturesAllowed=x64
AppPublisher=AI Reels Factory
DefaultDirName={localappdata}\Programs\AI Reels Factory
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64
OutputDir={#OutputDir}
OutputBaseFilename=AI-Reels-Factory-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\AIReelsFactory.exe
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные задачи:"; Flags: unchecked

[Files]
Source: "{#AppDist}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\AIReelsFactory.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\AIReelsFactory.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AIReelsFactory.exe"; Description: "Запустить AI Reels Factory"; Flags: postinstall nowait skipifsilent
