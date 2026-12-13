@echo off
setlocal
cd /d "%~dp0"

echo [1/4] Installing Python packages...
py -m pip install --upgrade pip
if errorlevel 1 goto :error
py -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :error

echo [2/4] Preparing FFmpeg...
if not exist "tools" mkdir tools
if not exist "tools\ffmpeg\bin\ffmpeg.exe" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
      "$ErrorActionPreference='Stop'; $r=Invoke-RestMethod 'https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/latest'; $a=$r.assets | Where-Object {$_.name -match 'win64-gpl.zip$'} | Select-Object -First 1; if(-not $a){throw 'Could not find FFmpeg Windows build.'}; Invoke-WebRequest $a.browser_download_url -OutFile 'tools\ffmpeg.zip'; Expand-Archive -Force 'tools\ffmpeg.zip' 'tools\ffmpeg-unpack'; $f=Get-ChildItem 'tools\ffmpeg-unpack' -Filter ffmpeg.exe -Recurse | Select-Object -First 1; if(-not $f){throw 'ffmpeg.exe not found in archive.'}; New-Item -ItemType Directory -Force 'tools\ffmpeg\bin' | Out-Null; Copy-Item $f.FullName 'tools\ffmpeg\bin\ffmpeg.exe'; $p=Get-ChildItem 'tools\ffmpeg-unpack' -Filter ffprobe.exe -Recurse | Select-Object -First 1; if($p){Copy-Item $p.FullName 'tools\ffmpeg\bin\ffprobe.exe'}; Remove-Item 'tools\ffmpeg-unpack' -Recurse -Force; Remove-Item 'tools\ffmpeg.zip' -Force"
    if errorlevel 1 goto :error
)

echo [3/4] Building Windows executable...
py -m PyInstaller --noconfirm --clean --onefile --windowed --name "Playlist MP3 Studio" --icon icon.ico ^
  --collect-all yt_dlp ^
  --add-binary "tools\ffmpeg\bin\ffmpeg.exe;." ^
  --add-binary "tools\ffmpeg\bin\ffprobe.exe;." ^
  app.py
if errorlevel 1 goto :error

echo [4/4] Build complete.
echo Your EXE is in: dist\Playlist MP3 Studio.exe
pause
exit /b 0

:error
echo.
echo Build failed. Check the error above.
pause
exit /b 1
