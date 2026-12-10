; Script do Inno Setup para gerar um instalador Windows (Setup.exe) do
; Inclinometro Avibras Aeroco a partir do executavel ja empacotado pelo
; PyInstaller (windows\build_exe.bat).
;
; Requer o Inno Setup instalado (https://jrsoftware.org/isinfo.php) e que
; "dist\Inclinometro2Eixos\Inclinometro2Eixos.exe" ja exista (rode
; build_exe.bat antes).
; Gerar com: windows\build_installer.bat

; ATENCAO AO AppId: e' ele que o Windows usa para decidir se uma instalacao
; e' um app novo ou um UPGRADE de outro ja instalado. Este GUID e' diferente
; do da versao 1 (so inclinacao), e e' isso que permite ter as duas
; instaladas ao mesmo tempo, cada uma com sua entrada em "Adicionar ou
; remover programas". Nome, pasta e atalhos tambem sao proprios pelo mesmo
; motivo. Nunca reaproveitar o GUID da outra versao.
;
; Manter em sincronia com python-app\app_version.py (mesmos nome e versao).

; Modelo (ver APP_MODEL em python-app\app_version.py): sem nada, gera o
; instalador do app de 2 eixos; com  ISCC /DModelo=inclinacao Inclinometro.iss
; (build_installer_inclinacao.bat), o do app SO DE INCLINACAO - nome, pasta,
; executavel e AppId proprios, para os dois poderem ficar instalados juntos.
#ifndef Modelo
  #define Modelo "2eixos"
#endif

#if Modelo == "inclinacao"
  #define MyAppName "Inclinometro Inclinacao (Avibras Aeroco)"
  #define MyAppExeName "InclinometroInclinacao.exe"
  #define MyAppDir "InclinometroInclinacao"
  #define MyAppSetupName "Inclinometro-Inclinacao-Setup-"
#else
  #define MyAppName "Inclinometro 2 Eixos (Avibras Aeroco)"
  #define MyAppExeName "Inclinometro2Eixos.exe"
  #define MyAppDir "Inclinometro2Eixos"
  #define MyAppSetupName "Inclinometro-2Eixos-Setup-"
#endif
#define MyAppVersion "2.5.0"
#define MyAppPublisher "Avibras Aeroco"

[Setup]
#if Modelo == "inclinacao"
; GUID do app SO DE INCLINACAO da 2.5.0+: diferente do de 2 eixos e do da
; versao 1 antiga (branch v1-inclinacao).
AppId={{AF80014B-95E1-41EB-A316-38627BF73EC5}
#else
AppId={{3F7A2C5D-8E14-4D6B-A2F9-5C7B1E0A9D34}
#endif
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppDir}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=installer_output
OutputBaseFilename={#MyAppSetupName}{#MyAppVersion}
Compression=lzma
SolidCompression=yes
SetupIconFile=..\assets\logo.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na Area de Trabalho"; GroupDescription: "Atalhos adicionais:"

[Files]
Source: "..\dist\{#MyAppDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Desinstalar {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir {#MyAppName} agora"; Flags: nowait postinstall skipifsilent
