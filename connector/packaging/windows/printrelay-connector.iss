; PrintRelay Connector — Windows installer (Inno Setup 6/7)
; Build:  iscc /DAppVersion=2.0.0 /DSourceDir=..\..\dist\PrintRelayConnector printrelay-connector.iss
;
; Per-user install (no admin rights needed), starts with Windows from the tray.
; Silent install for IT / RMM:
;   PrintRelay-Connector-Setup.exe /VERYSILENT /SETUPCODE=PR1:xxxxxxxx

#define AppName "PrintRelay Connector"
#define AppExe "PrintRelayConnector.exe"
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\PrintRelayConnector"
#endif

[Setup]
AppId={{8C1F0E2A-5B7D-4F7E-9A51-3D2C7B1E9F04}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=PrintRelay
DefaultDirName={localappdata}\Programs\PrintRelay Connector
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=PrintRelay-Connector-Setup
SetupIconFile=..\printrelay.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\printrelay.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\printrelay.ico"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#AppName}"; ValueData: """{app}\{#AppExe}"" --minimized"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExe}"; Parameters: "setup ""{code:GetSetupCode}"""; Flags: runhidden waituntilterminated; Check: HasSetupCode; StatusMsg: "Connecting to PrintRelay..."
Filename: "{app}\{#AppExe}"; Parameters: "{code:StartArgs}"; Description: "Open {#AppName} now"; Flags: nowait postinstall

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/IM {#AppExe} /F"; Flags: runhidden; RunOnceId: "StopConnector"

[Code]
var
  CodePage: TInputQueryWizardPage;

procedure InitializeWizard;
begin
  CodePage := CreateInputQueryPage(wpWelcome,
    'Connect to PrintRelay',
    'Paste the setup code for this location',
    'Find it in PrintRelay → Settings → Locations (add the location, or use "New setup code"). ' +
    'You can leave this blank and enter it later from the tray icon.');
  CodePage.Add('Setup code:', False);
  CodePage.Values[0] := ExpandConstant('{param:SETUPCODE|}');
end;

function GetSetupCode(Param: String): String;
begin
  Result := Trim(CodePage.Values[0]);
end;

function StartArgs(Param: String): String;
begin
  { Silent (IT) installs start quietly in the tray; interactive installs open the window }
  if WizardSilent then Result := '--minimized' else Result := '';
end;

function HasSetupCode: Boolean;
begin
  Result := GetSetupCode('') <> '';
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = CodePage.ID) and HasSetupCode and (Pos('PR1:', GetSetupCode('')) <> 1) then
  begin
    MsgBox('That doesn''t look like a PrintRelay setup code — it should start with PR1:', mbError, MB_OK);
    Result := False;
  end;
end;
