#define MyAppName "AI Clip Factory"
#define MyAppVersion "1.2.0"
#define MyAppExeName "AI Clip Factory.exe"

[Setup]
AppId={{E24B79B4-4F80-4D67-8C55-8FDF0A12C1A7}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={localappdata}\Programs\AI Clip Factory
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist-installer
OutputBaseFilename=AI-Clip-Factory-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
DiskSpanning=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные значки:"; Flags: unchecked

[Files]
Source: "dist\AI Clip Factory\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "docs\THIRD_PARTY_NOTICES.md"; DestDir: "{app}\licenses"; Flags: ignoreversion

[Icons]
Name: "{group}\AI Clip Factory"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\AI Clip Factory"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Запустить AI Clip Factory"; Flags: postinstall nowait skipifsilent
