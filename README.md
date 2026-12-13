# Playlist MP3 Studio

A Windows desktop application that processes a playlist and saves each authorized video's audio as a separate MP3 file.

## Features
- Playlist URL input
- Separate MP3 output for each playlist entry
- 128 / 192 / 320 kbps quality options
- Choose output folder
- Progress display, status log, and cancel control
- English interface

## Important
Use only videos you own or have explicit permission to download and convert. Follow YouTube's Terms of Service and applicable copyright law. This app does not bypass DRM, private-video controls, or other access restrictions. Some content may not be downloadable.

## Build the Windows EXE

You need Windows 10/11 and Python 3.10 or newer.

1. Install Python from https://www.python.org/downloads/ and enable **Add Python to PATH**.
2. Extract this project folder.
3. Double-click `build_windows.bat`.
4. When it finishes, find the app at `dist\Playlist MP3 Studio.exe`.

The build script downloads a Windows FFmpeg release from the official BtbN GitHub release repository and bundles the FFmpeg executables into the app. Internet access is required for the first build.

## Run from source
```bat
py -m pip install -r requirements.txt
py -m pip install pyinstaller
py app.py
```

## Troubleshooting
- If a playlist entry is unavailable, it may be skipped.
- If YouTube changes its delivery format, update yt-dlp by rebuilding with the latest package.
- If Windows SmartScreen warns about an unsigned app, verify that you built it yourself from this source.

## Version 1.0.0 improvements
- "Show playlist" button: reads and lists every video (number, title, length, status) before converting.
- Per-video status: Waiting / Downloading / Converting / Done.
- Pause / Resume and Cancel controls.
- "Open folder" button for the output folder.
- Overall completed count and a small local history database (~/.playlist-mp3-studio/history.db).
- Numbered filenames: `001 - Title.mp3`, `002 - Title.mp3`, ...

## Build the EXE without a Windows PC (GitHub Actions)
Push this folder to a GitHub repository, open the **Actions** tab, run
**Build Windows EXE**, then download the `Playlist-MP3-Studio-Windows`
artifact — it contains `Playlist MP3 Studio.exe`.
