; Inno Setup 6.7+. Сборка: tools/build-installer.ps1.
#ifndef AppVersion
  #error AppVersion must be supplied from src/backend/app/VERSION
#endif
#define ProjectRoot "..\.."
#ifndef LoaderArchitecture
  #define LoaderArchitecture "x86"
#endif
#ifndef InstallerCompression
  #define InstallerCompression "lzma2/fast"
#endif
#ifndef InstallerSolid
  #define InstallerSolid "yes"
#endif

[Setup]
#ifdef IsolatedTest
AppId=FormaIsolatedInstallerTest
Uninstallable=no
CreateUninstallRegKey=no
#else
AppId={{71EF02CB-12A1-43AD-900E-994CED7B2C6E}
Uninstallable=yes
#endif
AppName=Forma
AppVersion={#AppVersion}
AppPublisher=Forma
AppVerName=Forma {#AppVersion}
DefaultDirName={localappdata}\Programs\Forma
DefaultGroupName=Forma
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
#ifdef BenchmarkBuild
OutputDir={#ProjectRoot}\storage\installer-benchmarks
OutputBaseFilename=Forma-Bench-{#BenchmarkBuild}-x64
#else
#ifdef IsolatedTest
OutputDir={#ProjectRoot}\storage\installer-tests
OutputBaseFilename=Forma-Test-Setup-{#AppVersion}-x64
#else
OutputDir={#ProjectRoot}\..\Установщик
OutputBaseFilename=Forma-Setup-{#AppVersion}-x64
#endif
#endif
SetupIconFile={#ProjectRoot}\src\frontend\assets\forma.ico
UninstallDisplayIcon={app}\Forma.exe
UninstallDisplayName=Forma — конвертер файлов
UseSetupLdr={#LoaderArchitecture}
Compression={#InstallerCompression}
SolidCompression={#InstallerSolid}
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
SetupLogging=yes
VersionInfoVersion={#AppVersion}.0

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Types]
Name: "compact"; Description: "Базовая — изображения, PDF, таблицы и архивы"
Name: "full"; Description: "Полная — все возможности"
Name: "custom"; Description: "Выборочная установка"; Flags: iscustom

[Components]
Name: "core"; Description: "Основное приложение — изображения, PDF, таблицы и архивы"; Types: compact full custom; Flags: fixed
Name: "media"; Description: "Аудио и видео — FFmpeg"; Types: full
Name: "markup"; Description: "Документы и разметка — Pandoc"; Types: full
Name: "ocr"; Description: "OCR — распознавание текста"; Types: full
Name: "books"; Description: "Электронные книги — Calibre"; Types: full

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Ярлыки:"; Flags: checkedonce

[Files]
; First, uncompressed and independently seekable; no application stream is decoded for WebView2.
Source: "{#ProjectRoot}\storage\installer-assets\MicrosoftEdgeWebView2RuntimeInstallerX64.exe"; Flags: dontcopy nocompression solidbreak
; Every component starts its own solid stream, so unselected engines are skipped directly.
#include ProjectRoot + "\storage\build\installer\files.iss"

#ifndef IsolatedTest
[Icons]
Name: "{group}\Forma"; Filename: "{app}\Forma.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Forma"; Filename: "{app}\Forma.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Forma.exe"; Description: "Запустить Forma"; Flags: nowait postinstall skipifsilent

#endif

[Code]
const
  WebViewKey = 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function HasRuntimeAt(Root: Integer): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(Root, WebViewKey, 'pv', Version) and
    (Version <> '') and (Version <> '0.0.0.0');
end;

function HasWebView2: Boolean;
begin
  Result := HasRuntimeAt(HKLM32) or HasRuntimeAt(HKCU32) or
    HasRuntimeAt(HKLM64) or HasRuntimeAt(HKCU64);
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo,
  MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo + NewLine + NewLine + MemoTasksInfo + NewLine + NewLine;
  if HasWebView2 then
    Result := Result + 'Microsoft Edge WebView2 уже установлен.'
  else
    Result := Result + 'Для работы Forma будет установлен Microsoft Edge WebView2.' + NewLine +
      'WebView2 включён в этот установщик. Интернет не требуется.';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if HasWebView2 then begin
    Log('WebView2 found; installation skipped.');
    Exit;
  end;
  WizardForm.StatusLabel.Caption := 'Устанавливаем Microsoft Edge WebView2…';
  #ifdef IsolatedTest
  Result := 'Isolated installer tests require an already installed WebView2 runtime.';
  Exit;
#endif
  Log('FORMA_STAGE: webview_extract_begin');
  ExtractTemporaryFile('MicrosoftEdgeWebView2RuntimeInstallerX64.exe');
  Log('FORMA_STAGE: webview_extract_end');
  if not Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebView2RuntimeInstallerX64.exe'),
    '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, Code) then begin
    Result := 'Не удалось запустить установку WebView2. Проверьте права доступа и повторите установку Forma.';
    Exit;
  end;
  Log(Format('WebView2 installer exit code: %d', [Code]));
  if not HasWebView2 then
    Result := 'WebView2 пока недоступен. Перезапустите Windows и повторите установку. ' +
      'Подробности сохранены в журнале установки.';
end;

// Пользовательские данные и сохранённые результаты не входят в удаление.

procedure InitializeWizard;
begin
  Log('FORMA_STAGE: wizard_initialized');
  WizardForm.SelectComponentsLabel.Caption :=
    'Все компоненты уже внутри установщика. Выберите нужные возможности — интернет не требуется.';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then Log('FORMA_STAGE: install_begin');
  if CurStep = ssPostInstall then Log('FORMA_STAGE: install_end');
end;
