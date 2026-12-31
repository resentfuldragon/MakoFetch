; MakoFetch installer for Windows 10/11 x64 (Inno Setup 6).
; Build: iscc /DAppVersion=1.2.3 /DBundleDir=..\..\build\bundle /DOutputDir=..\..\dist makofetch.iss
; The bundle folder comes from packaging/build_bundle.py and already holds the Python
; runtime, yt-dlp, PyTubeFix, FFmpeg and Node.js, so nothing is downloaded at install time.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef BundleDir
  #define BundleDir "..\..\build\bundle"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif

[Setup]
; Keep AppId unchanged forever: Windows uses it to find the installed copy for upgrades.
AppId={{C34A3533-689C-4864-B220-63C471C98156}
AppName=MakoFetch
AppVersion={#AppVersion}
AppVerName=MakoFetch {#AppVersion}
AppPublisher=Liban Adam
AppPublisherURL=https://libanadam.com
AppSupportURL=https://libanadam.com
VersionInfoVersion={#AppVersion}
VersionInfoDescription=MakoFetch Setup
; Per-user install by default: no administrator prompt. Setup offers an all-users install.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\MakoFetch
DefaultGroupName=MakoFetch
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=MakoFetch-Setup-Windows-x64
SetupIconFile={#BundleDir}\makofetch.ico
UninstallDisplayIcon={app}\makofetch.ico
UninstallDisplayName=MakoFetch
LicenseFile={#BundleDir}\app\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
; ---------------------------------------------------------------------------
; CODE SIGNING (not enabled yet, there is no certificate).
; Once a certificate exists, sign both setup and uninstaller here, e.g.:
;   SignTool=signtool sign /fd sha256 /tr http://timestamp.digicert.com /td sha256 /f "$qcert.pfx$q" /p $qPASSWORD$q $f
;   SignedUninstaller=yes
; and pass /Ssigntool=... to iscc from the workflow (see .github/workflows/release.yml).
; ---------------------------------------------------------------------------

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Remove files of an older version (for example dependencies that were dropped).
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\app"

[Icons]
Name: "{autoprograms}\MakoFetch"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\makofetch.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\makofetch.ico"; Comment: "Save a public video as a single MP4"
Name: "{autoprograms}\MakoFetch Engine Update"; Filename: "{app}\runtime\python.exe"; Parameters: """{app}\app\makofetch.py"" --update --pause"; WorkingDir: "{app}\app"; IconFilename: "{app}\makofetch.ico"; Comment: "Update yt-dlp and PyTubeFix from PyPI"
Name: "{autodesktop}\MakoFetch"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\makofetch.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\makofetch.ico"; Comment: "Save a public video as a single MP4"; Tasks: desktopicon

[Run]
Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\makofetch.py"""; WorkingDir: "{app}\app"; Description: "{cm:LaunchProgram,MakoFetch}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; Stop a running MakoFetch from this folder so its files can be removed.
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -NonInteractive -Command ""Get-Process | Where-Object {{ $_.Path -and $_.Path.StartsWith('{app}\', [StringComparison]::OrdinalIgnoreCase) } | Stop-Process -Force -ErrorAction SilentlyContinue"""; Flags: runhidden waituntilterminated; RunOnceId: "StopMakoFetch"

[UninstallDelete]
; Updated engines, the log and the instance file. Downloaded videos are never removed.
Type: filesandordirs; Name: "{localappdata}\MakoFetch"
Type: filesandordirs; Name: "{app}"
