; Inno Setup script for Spoolman for Windows.
; Don't compile this directly: run build\build.ps1, which prepares the files in out\stage
; and then calls the Inno Setup compiler with the right version numbers.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef InstallerRevision
  #define InstallerRevision "0"
#endif
#ifndef StageDir
  #define StageDir "..\out\stage"
#endif
#ifndef OutputDir
  #define OutputDir "..\out"
#endif
; Change this to your own GitHub repository.
#define ProjectUrl "https://github.com/JoeDIYLab/spoolman-windows"
#define PowerShell "{sys}\WindowsPowerShell\v1.0\powershell.exe"
#define PSArgs "-NoProfile -ExecutionPolicy Bypass"

[Setup]
; AppId identifies the app for upgrades and uninstall. Never change it.
AppId={{6C1F7A0E-3B54-4E8A-9A57-5D2E1B9C7F31}
AppName=Spoolman
AppVersion={#AppVersion}
AppVerName=Spoolman {#AppVersion}
AppPublisher=Spoolman for Windows
AppPublisherURL={#ProjectUrl}
AppSupportURL={#ProjectUrl}/blob/main/docs/troubleshooting.md
AppUpdatesURL={#ProjectUrl}/releases
VersionInfoVersion={#AppVersion}.{#InstallerRevision}
DefaultDirName={autopf}\Spoolman
DefaultGroupName=Spoolman
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=SpoolmanSetup-{#AppVersion}
SetupIconFile={#StageDir}\spoolman.ico
UninstallDisplayIcon={app}\spoolman.ico
UninstallDisplayName=Spoolman
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupLogging=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut to open Spoolman"; GroupDescription: "Shortcuts:"

[InstallDelete]
; Program files are replaced completely on every upgrade. Your data lives in
; C:\ProgramData\Spoolman and is never touched here.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\server"
Type: filesandordirs; Name: "{app}\wheels"

[Files]
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\Open Spoolman"; Filename: "{#PowerShell}"; Parameters: "{#PSArgs} -WindowStyle Hidden -File ""{app}\tools\SpoolmanManager.ps1"" -Action Open"; IconFilename: "{app}\spoolman.ico"; Comment: "Open Spoolman in your web browser"
Name: "{group}\Spoolman Manager"; Filename: "{#PowerShell}"; Parameters: "{#PSArgs} -File ""{app}\tools\SpoolmanManager.ps1"""; IconFilename: "{app}\spoolman.ico"; Comment: "Start, stop, back up and configure Spoolman"
Name: "{group}\Spoolman address for printers"; Filename: "{#PowerShell}"; Parameters: "{#PSArgs} -WindowStyle Hidden -File ""{app}\tools\SpoolmanManager.ps1"" -Action Address"; IconFilename: "{app}\spoolman.ico"; Comment: "Show the address to enter on your 3D printers"
Name: "{group}\Test Spoolman (simulated printers)"; Filename: "{app}\tools\Test-Spoolman.bat"; WorkingDir: "{app}\tools"; IconFilename: "{app}\spoolman.ico"; Comment: "Simulate 3D printers using filament and check that Spoolman records it correctly"
Name: "{group}\Test Bambu Lab bridge (simulated printers)"; Filename: "{app}\tools\Test-Bambu.bat"; WorkingDir: "{app}\tools"; IconFilename: "{app}\spoolman.ico"; Comment: "Simulate Bambu Lab printers and check that their filament use is recorded"
Name: "{group}\Spoolman help";Filename: "{#ProjectUrl}#readme"
Name: "{group}\Uninstall Spoolman"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Spoolman"; Filename: "{#PowerShell}"; Parameters: "{#PSArgs} -WindowStyle Hidden -File ""{app}\tools\SpoolmanManager.ps1"" -Action Open"; IconFilename: "{app}\spoolman.ico"; Comment: "Open Spoolman in your web browser"; Tasks: desktopicon

[Run]
Filename: "{#PowerShell}"; Parameters: "{#PSArgs} -WindowStyle Hidden -File ""{app}\tools\SpoolmanManager.ps1"" -Action Open"; Description: "Open Spoolman in my web browser"; Flags: postinstall nowait skipifsilent runhidden runasoriginaluser
Filename: "{#PowerShell}"; Parameters: "{#PSArgs} -WindowStyle Hidden -File ""{app}\tools\SpoolmanManager.ps1"" -Action Address"; Description: "Show the address to enter on my 3D printers"; Flags: postinstall nowait skipifsilent runhidden runasoriginaluser

[UninstallRun]
Filename: "{#PowerShell}"; Parameters: "{#PSArgs} -File ""{app}\tools\Unconfigure.ps1"" -InstallDir ""{app}"""; Flags: runhidden waituntilterminated; RunOnceId: "RemoveSpoolmanService"

[UninstallDelete]
; Python creates files at run time (packages, caches) that the uninstaller doesn't know about.
Type: filesandordirs; Name: "{app}"

[Code]
var
  PortPage: TInputQueryWizardPage;
  ConfigureResult: Integer;

function SettingsFile(): String;
begin
  Result := ExpandConstant('{commonappdata}\Spoolman\spoolman.env');
end;

{ The port from an earlier installation, so upgrades keep it. }
function ExistingPort(): String;
var
  Lines: TArrayOfString;
  I: Integer;
  S: String;
begin
  Result := '7912';
  if LoadStringsFromFile(SettingsFile(), Lines) then
    for I := 0 to GetArrayLength(Lines) - 1 do
    begin
      S := Trim(Lines[I]);
      if Pos('SPOOLMAN_PORT=', S) = 1 then
        Result := Trim(Copy(S, Length('SPOOLMAN_PORT=') + 1, MaxInt));
    end;
end;

function ChosenPort(): String;
begin
  Result := Trim(PortPage.Values[0]);
end;

procedure InitializeWizard();
begin
  PortPage := CreateInputQueryPage(wpSelectDir,
    'Network port',
    'Which network port should Spoolman use?',
    'Your 3D printers and web browsers connect to Spoolman using an address like ' +
    'http://192.168.1.50:7912 - the number at the end is the port.' + #13#10#13#10 +
    'Keep the default (7912) unless you know another program already uses it.');
  PortPage.Add('Port (1024 - 65535):', False);
  PortPage.Values[0] := ExpandConstant('{param:PORT|' + ExistingPort() + '}');
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Port: Integer;
begin
  Result := True;
  if CurPageID = PortPage.ID then
  begin
    Port := StrToIntDef(ChosenPort(), 0);
    if (Port < 1024) or (Port > 65535) then
    begin
      MsgBox('Please enter a number between 1024 and 65535. If unsure, use 7912.', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

{ Stop a running Spoolman before files are replaced during an upgrade. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  Result := '';
  if FileExists(ExpandConstant('{app}\service\SpoolmanService.exe')) then
    Exec(ExpandConstant('{app}\service\SpoolmanService.exe'), 'stop', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    WizardForm.StatusLabel.Caption := 'Setting up Spoolman and starting it for the first time. This can take a minute or two...';
    WizardForm.ProgressGauge.Style := npbstMarquee;
    try
      if not Exec(ExpandConstant('{#PowerShell}'),
        ExpandConstant('{#PSArgs} -File "{app}\tools\Configure.ps1" -InstallDir "{app}" -Port ') + ChosenPort(),
        '', SW_HIDE, ewWaitUntilTerminated, ConfigureResult) then
        ConfigureResult := 1;
    finally
      WizardForm.ProgressGauge.Style := npbstNormal;
    end;

    if ConfigureResult = 1 then
      SuppressibleMsgBox('Spoolman''s files were installed, but setting it up failed.' + #13#10#13#10 +
        'Details are in:' + #13#10 + ExpandConstant('{commonappdata}\Spoolman\logs\install.log') + #13#10#13#10 +
        'You can try again later with Start menu > Spoolman > Spoolman Manager > Repair Spoolman.',
        mbError, MB_OK, IDOK)
    else if ConfigureResult = 2 then
      SuppressibleMsgBox('Spoolman is installed but has not finished starting yet. ' +
        'Give it a minute, then open it from the Start menu.' + #13#10#13#10 +
        'If it still does not open, see the logs in ' + ExpandConstant('{commonappdata}\Spoolman\logs'),
        mbInformation, MB_OK, IDOK);
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and (ConfigureResult = 1) then
    WizardForm.FinishedLabel.Caption :=
      'Spoolman''s files were installed, but setup did not finish. ' +
      'Open Start menu > Spoolman > Spoolman Manager and choose "Repair Spoolman", ' +
      'or see the troubleshooting guide: {#ProjectUrl}/blob/main/docs/troubleshooting.md'
  else if CurPageID = wpFinished then
    WizardForm.FinishedLabel.Caption :=
      'Spoolman is installed and runs automatically in the background whenever this PC is on - ' +
      'you do not need to keep any window open.' + #13#10#13#10 +
      'Open it on this PC:  http://localhost:' + ChosenPort() + #13#10#13#10 +
      'Find everything in the Start menu under "Spoolman". The "Spoolman Manager" shortcut lets you ' +
      'start, stop, back up and change settings.';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{commonappdata}\Spoolman');
    if DirExists(DataDir) and not UninstallSilent() then
      if MsgBox('Do you also want to DELETE your Spoolman database, backups and settings?' + #13#10#13#10 +
        DataDir + #13#10#13#10 +
        'Choose No to keep them (recommended if you plan to reinstall).',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
