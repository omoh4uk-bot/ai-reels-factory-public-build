#define MyAppName "AI Clip Factory"
#define MyAppVersion "1.2.2"
#define MyAppExeName "AI Clip Factory.exe"

[Setup]
AppId={{E24B79B4-4F80-4D67-8C55-8FDF0A12C1A7}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName=D:\AI Clip Factory
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableDirPage=no
PrivilegesRequired=lowest
OutputDir=dist-installer
OutputBaseFilename=AI-Clip-Factory-Update-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
Uninstallable=no

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
; Replace only the executable. Existing _internal runtime, models, and FFmpeg stay intact.
Source: "dist\AI Clip Factory\AI Clip Factory.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\AI Clip Factory"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\AI Clip Factory"; Filename: "{app}\{#MyAppExeName}"
