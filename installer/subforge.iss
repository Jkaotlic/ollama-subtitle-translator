#ifndef MyAppVersion
  #define MyAppVersion "2.0.0"
#endif

[Setup]
AppId={{8F3D1B2A-6C4E-4B9A-9D2F-5E7A1C3B8F20}
AppName=SubForge
AppVersion={#MyAppVersion}
AppPublisher=Jkaotlic
AppPublisherURL=https://github.com/Jkaotlic/ollama-subtitle-translator
AppSupportURL=https://github.com/Jkaotlic/ollama-subtitle-translator/issues
AppUpdatesURL=https://github.com/Jkaotlic/ollama-subtitle-translator/releases
DefaultDirName={localappdata}\Programs\SubForge
DefaultGroupName=SubForge
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=SubForge-Setup-v{#MyAppVersion}-win64
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\SubForge.exe

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
russian.AutoStartTask=Запускать SubForge автоматически при входе в Windows
english.AutoStartTask=Start SubForge automatically when signing in to Windows
russian.LaunchApp=Запустить SubForge и открыть в браузере
english.LaunchApp=Launch SubForge and open in browser

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "{cm:AutoStartTask}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\SubForge\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\SubForge"; Filename: "{app}\SubForge.exe"; Parameters: "--serve --open-browser"; WorkingDir: "{app}"
Name: "{group}\{cm:UninstallProgram,SubForge}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\SubForge"; Filename: "{app}\SubForge.exe"; Parameters: "--serve --open-browser"; WorkingDir: "{app}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "SubForge"; ValueData: """{app}\SubForge.exe"" --serve"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\SubForge.exe"; Parameters: "--serve --open-browser"; WorkingDir: "{app}"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent
