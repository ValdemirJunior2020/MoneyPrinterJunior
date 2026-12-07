@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if errorlevel 1 exit /b 1
title MoneyPrinterJunior - Start
set "APP_URL=http://127.0.0.1:5186"

if not exist logs mkdir logs >nul 2>&1
set "LOG=%CD%\logs\start.log"
>"%LOG%" echo MoneyPrinterJunior start log - %date% %time%

cls
echo ============================================================
echo              MONEYPRINTERJUNIOR - START
echo ============================================================
echo.
echo If startup fails, this window will stay open.
echo Detailed log: "%LOG%"
echo.

call :find_docker
if errorlevel 1 goto :failed

call :ensure_ollama
if errorlevel 1 goto :failed

call :ensure_model
if errorlevel 1 goto :failed

call :ensure_docker
if errorlevel 1 goto :failed

call :prepare_env
if errorlevel 1 goto :failed

if /i "%~1"=="--amd" goto :start_amd

echo Starting MoneyPrinterJunior and Chatterbox...
"%DOCKER%" compose up -d --build --wait --wait-timeout 240 frontend
if errorlevel 1 (
    set "FAILMSG=Docker Compose could not start the application."
    goto :failed_with_docker_logs
)

powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $health=Invoke-RestMethod '%APP_URL%/api/health' -TimeoutSec 10; if ($health.backend -ne 'ok' -or $health.ollama -ne 'ok' -or $health.chatterbox -ne 'ok') { $health | ConvertTo-Json -Compress; exit 1 }"
if errorlevel 1 (
    set "FAILMSG=The app could not reach its backend, Ollama, or Chatterbox. Check the status above."
    goto :failed_with_docker_logs
)

echo Opening MoneyPrinterJunior at %APP_URL%
start "" "%APP_URL%"
echo.

set "VOICE_FAILED="
call :start_voice kokoro Kokoro
call :start_voice voicestudio VoiceStudio
if defined VOICE_FAILED (
    echo.
    echo MoneyPrinterJunior is open. See the voice-service error above.
    pause
    exit /b 1
)

echo.
echo MoneyPrinterJunior, Kokoro, and VoiceStudio containers are running.
timeout /t 3 /nobreak >nul
exit /b 0

:start_amd
call :find_voicestudio
if errorlevel 1 goto :failed

echo Stopping the Docker VoiceStudio service if present...
"%DOCKER%" compose stop voicestudio
if errorlevel 1 (
    set "FAILMSG=Could not stop the Docker VoiceStudio service on port 3900."
    goto :failed
)

powershell -NoProfile -Command ^
    "$ErrorActionPreference='Stop'; $env:OMNIVOICE_GGUF_BACKEND='vulkan'; $entry=[regex]::Match([IO.File]::ReadAllText((Resolve-Path '.env').Path),'(?m)^[ \t]*VOICESTUDIO_API_KEY[ \t]*=([^\r\n]*)'); $env:OMNIVOICE_API_KEY=$entry.Groups[1].Value.Trim().Trim([char]34).Trim([char]39); Start-Process -FilePath $env:MPJ_VOICESTUDIO_EXE"
if errorlevel 1 (
    set "FAILMSG=Could not open native VoiceStudio. Check your Windows installation."
    goto :failed
)

echo Starting MoneyPrinterJunior for native AMD narration...
"%DOCKER%" compose -f docker-compose.yml -f docker-compose.amd.yml up -d --build --wait --wait-timeout 240 backend frontend
if errorlevel 1 (
    set "FAILMSG=Docker Compose could not start the application in AMD mode."
    goto :failed_with_docker_logs
)

echo In VoiceStudio, install OmniVoice GGUF and verify the compute device shows Vulkan and your Radeon.
echo In MoneyPrinterJunior, select VoiceStudio as the narration engine.
start "" "%APP_URL%"
timeout /t 3 /nobreak >nul
exit /b 0

:find_voicestudio
set "MPJ_VOICESTUDIO_EXE="
if defined VOICESTUDIO_EXE (
    if not exist "%VOICESTUDIO_EXE%" (
        set "FAILMSG=The file in VOICESTUDIO_EXE does not exist. Correct the path and try again."
        exit /b 1
    )
    set "MPJ_VOICESTUDIO_EXE=%VOICESTUDIO_EXE%"
    exit /b 0
)

for /f "delims=" %%I in ('where voicestudio 2^>nul') do (
    set "MPJ_VOICESTUDIO_EXE=%%I"
    exit /b 0
)

for %%I in (
    "%LOCALAPPDATA%\Programs\VoiceStudio\VoiceStudio.exe"
    "%ProgramFiles%\VoiceStudio\VoiceStudio.exe"
    "%ProgramFiles(x86)%\VoiceStudio\VoiceStudio.exe"
) do (
    if exist "%%~I" (
        set "MPJ_VOICESTUDIO_EXE=%%~I"
        exit /b 0
    )
)

for /f "delims=" %%I in ('powershell -NoProfile -Command "$roots=@('HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'); foreach($app in (Get-ItemProperty -Path $roots -ErrorAction SilentlyContinue)) { if ($app.DisplayName -match '^VoiceStudio(?:\s|$)' -and $app.InstallLocation) { $exe=Join-Path $app.InstallLocation 'VoiceStudio.exe'; if (Test-Path -LiteralPath $exe -PathType Leaf) { $exe; break } } }"') do (
    set "MPJ_VOICESTUDIO_EXE=%%I"
    exit /b 0
)

echo Install Windows x64 from https://voicestudio.sh/download
set "FAILMSG=The Windows VoiceStudio executable could not be located. If already installed, set VOICESTUDIO_EXE to its full path."
exit /b 1

:prepare_env
if not exist ".env" (
    copy /y ".env.example" ".env" >nul
    if errorlevel 1 (
        set "FAILMSG=Could not create .env from .env.example."
        exit /b 1
    )
)
powershell -NoProfile -Command ^
    "$ErrorActionPreference='Stop'; $path=(Resolve-Path -LiteralPath '.env').Path; $text=[IO.File]::ReadAllText($path); $entry=[regex]::Match($text,'(?m)^[ \t]*VOICESTUDIO_API_KEY[ \t]*=([^\r\n]*)'); $value=$entry.Groups[1].Value.Trim().Trim([char]34).Trim([char]39); if ($value -and -not $value.StartsWith('#')) { exit 0 }; $line='VOICESTUDIO_API_KEY='+[guid]::NewGuid().ToString('N'); if ($entry.Success) { $text=$text.Remove($entry.Index,$entry.Length).Insert($entry.Index,$line) } else { $text=$text.TrimEnd()+[Environment]::NewLine+$line+[Environment]::NewLine }; [IO.File]::WriteAllText($path,$text)"
if errorlevel 1 (
    set "FAILMSG=Could not prepare the VoiceStudio key in .env."
    exit /b 1
)
exit /b 0

:start_voice
echo Starting %~2...
"%DOCKER%" compose up -d --wait --wait-timeout 120 %~1
if errorlevel 1 (
    echo WARNING: %~2 could not start. Chatterbox remains available.
    >>"%LOG%" echo %~2 could not start.
    "%DOCKER%" compose logs --tail 30 %~1 >>"%LOG%" 2>&1
    set "VOICE_FAILED=1"
)
exit /b 0

:find_docker
set "DOCKER=docker"
where docker >nul 2>&1
if errorlevel 1 (
    if exist "%ProgramFiles%\Docker\Docker\resources\bin\docker.exe" (
        set "DOCKER=%ProgramFiles%\Docker\Docker\resources\bin\docker.exe"
    ) else (
        set "FAILMSG=Docker CLI was not found. Install Docker Desktop first."
        exit /b 1
    )
)
"%DOCKER%" --version >nul 2>&1
if errorlevel 1 (
    set "FAILMSG=Docker CLI was found but could not run."
    exit /b 1
)
exit /b 0

:ensure_ollama
set "OLLAMA=ollama"
where ollama >nul 2>&1
if errorlevel 1 (
    if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
        set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
    ) else (
        set "FAILMSG=Ollama was not found. Install Ollama for Windows first."
        exit /b 1
    )
)

"%OLLAMA%" list >nul 2>&1
if errorlevel 1 (
    echo Ollama is installed but not responding. Starting it...
    start "" /min "%OLLAMA%" serve
    for /l %%i in (1,1,30) do (
        "%OLLAMA%" list >nul 2>&1 && (
            echo Ollama is ready.
            exit /b 0
        )
        timeout /t 2 /nobreak >nul
    )
    set "FAILMSG=Ollama did not become ready."
    exit /b 1
)
echo Ollama is ready.
exit /b 0

:ensure_model
"%OLLAMA%" list | findstr /i /c:"qwen3:8b" >nul
if errorlevel 1 (
    echo qwen3:8b is missing. Pulling it now...
    "%OLLAMA%" pull qwen3:8b
    if errorlevel 1 (
        set "FAILMSG=Could not pull qwen3:8b."
        exit /b 1
    )
)
echo qwen3:8b is ready.
"%OLLAMA%" list | findstr /i /c:"qwen3-vl:2b-instruct " >nul
if errorlevel 1 (
    echo Downloading the Ollama visual review model. This is a one-time 1.9 GB download...
    "%OLLAMA%" pull qwen3-vl:2b-instruct
    if errorlevel 1 (
        set "FAILMSG=Could not pull qwen3-vl:2b-instruct. Update Ollama and retry."
        exit /b 1
    )
)
echo qwen3-vl:2b-instruct is ready.
exit /b 0

:ensure_docker
"%DOCKER%" info >nul 2>&1
if not errorlevel 1 (
    echo Docker Desktop is ready.
    exit /b 0
)

set "DOCKER_DESKTOP=%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
if not exist "%DOCKER_DESKTOP%" (
    set "FAILMSG=Docker Desktop executable was not found."
    exit /b 1
)

echo Docker Desktop is not running. Starting it...
start "" "%DOCKER_DESKTOP%"
echo Waiting for Docker Desktop...
for /l %%i in (1,1,90) do (
    "%DOCKER%" info >nul 2>&1 && (
        echo Docker Desktop is ready.
        exit /b 0
    )
    timeout /t 2 /nobreak >nul
)
set "FAILMSG=Docker Desktop did not become ready. Open Docker Desktop manually and check for an engine error."
exit /b 1

:failed_with_docker_logs
echo.>>"%LOG%"
echo ===== docker compose ps =====>>"%LOG%"
"%DOCKER%" compose ps >>"%LOG%" 2>&1
echo.>>"%LOG%"
echo ===== recent docker compose logs =====>>"%LOG%"
"%DOCKER%" compose logs --tail 120 >>"%LOG%" 2>&1

echo.
echo ---------------- RECENT LOG OUTPUT ----------------
powershell -NoProfile -Command "if (Test-Path '%LOG%') { Get-Content -Path '%LOG%' -Tail 40 }"
echo ---------------------------------------------------
goto :failed

:failed
echo.
echo ============================================================
echo STARTUP FAILED
echo %FAILMSG%
echo.
echo The window is staying open so you can read the error.
echo Log file: "%LOG%"
echo ============================================================
echo.
pause
exit /b 1
