; Inno Setup script – Talmtijd Windows installer (one-click Setup.exe)
#define AppVersion "1.1.0"

[Setup]
AppId={{6E0F2C55-7A1B-4E1F-9B5B-7A11A7E0E7A1}
AppName=Talmtijd
AppVersion={#AppVersion}
AppPublisher=Atletiek Events vzw
DefaultDirName={autopf}\Talmtijd
DefaultGroupName=Talmtijd
OutputBaseFilename=Talmtijd-Setup
SourceDir=..\..
OutputDir=deploy\desktop\Output
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
WizardStyle=modern

[Languages]
Name: "dutch"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "Talmtijd automatisch starten bij aanmelden / start at login"; GroupDescription: "Opstarten:"
Name: "firewall"; Description: "Windows Firewall openen voor Talmtijd (TCP 8001, UDP 41234)"; GroupDescription: "Netwerk:"

[Files]
Source: "dist\Talmtijd\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Talmtijd"; Filename: "{app}\Talmtijd.exe"
Name: "{group}\Talmtijd (rol opnieuw kiezen)"; Filename: "{app}\Talmtijd.exe"; Parameters: "--reset-role"
Name: "{group}\Talmtijd verwijderen"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Talmtijd"; Filename: "{app}\Talmtijd.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Talmtijd"; ValueData: """{app}\Talmtijd.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""Talmtijd TCP"" dir=in action=allow protocol=TCP localport=8001"; Flags: runhidden; Tasks: firewall
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""Talmtijd UDP"" dir=in action=allow protocol=UDP localport=41234"; Flags: runhidden; Tasks: firewall
Filename: "{app}\Talmtijd.exe"; Description: "Talmtijd starten"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""Talmtijd TCP"""; Flags: runhidden; RunOnceId: "fwtcp"
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""Talmtijd UDP"""; Flags: runhidden; RunOnceId: "fwudp"
