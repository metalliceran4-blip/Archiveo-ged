; Installateur Windows d'Archiveo - Inno Setup 6 (gratuit) - genere par creer_installateur.bat
#ifndef MyVersion
  #define MyVersion "13.10"
#endif

[Setup]
AppId={{B7E3A1C2-5D4F-4E8A-9C21-7A6F0D3B8E15}
AppName=Archiveo
AppVersion={#MyVersion}
AppVerName=Archiveo {#MyVersion}
AppPublisher=Archiveo
DefaultDirName={localappdata}\Programs\Archiveo
DefaultGroupName=Archiveo
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=installateur
OutputBaseFilename=Archiveo_Setup_{#MyVersion}
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\Archiveo.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; GroupDescription: "Raccourcis :"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{autoprograms}\Archivéo.lnk"
Type: files; Name: "{autodesktop}\Archivéo.lnk"

[Dirs]
Name: "{app}\Data"

[Files]
Source: "Archiveo_Application\*"; DestDir: "{app}"; Excludes: "Data\*,Archiveo.log"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Archiveo"; Filename: "{app}\Archiveo.exe"
Name: "{autodesktop}\Archiveo"; Filename: "{app}\Archiveo.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Archiveo.exe"; Description: "Lancer Archiveo"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    if MsgBox('Conserver vos documents, votre base et vos réglages (dossier Data) ?' + #13#10 + #13#10 +
              'Oui : ils restent sur le disque.' + #13#10 + 'Non : tout est supprimé définitivement.',
              mbConfirmation, MB_YESNO) = IDNO then
      DelTree(ExpandConstant('{app}\Data'), True, True, True);
  end;
end;
