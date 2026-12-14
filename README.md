# Playlist Converter

A Windows desktop application that saves an authorized playlist in two
separate modes: **Audio** (a separate MP3 file for every video) or
**Video** (a separate MP4 file for every video).

## استعمال کا طریقہ (How to use)

1. سب سے پہلے اوپر سے موڈ منتخب کریں:
   - **AUDIO** — ہر ویڈیو کی الگ MP3 فائل بنے گی (128 / 192 / 320 kbps)
   - **VIDEO** — ہر ویڈیو کی الگ MP4 فائل ڈاؤن لوڈ ہوگی (Best / 1080p / 720p / 480p / 360p)
2. پلے لسٹ کا لنک لگائیں اور **Show playlist** دبائیں — ساری ویڈیوز کی فہرست آ جائے گی۔
3. محفوظ کرنے کا فولڈر منتخب کریں (آڈیو کے لیے Music، ویڈیو کے لیے Videos خود آ جاتا ہے)۔
4. اجازت والا خانہ ٹک کریں — صرف اپنی یا اجازت والی ویڈیوز۔
5. **Start** دبائیں۔ ہر فائل نمبر کے ساتھ بنے گی: `001 - Title.mp3` یا `001 - Title.mp4`۔
   Pause / Resume اور Cancel بھی موجود ہیں۔

## Features
- Two clear modes: **Audio (MP3)** and **Video (MP4)**, chosen first
- Audio quality: 128 / 192 / 320 kbps
- Video quality: Best / 1080p / 720p / 480p / 360p (MP4)
- "Show playlist" list with per-video status: Waiting / Downloading / Converting / Done
- Pause / Resume, Cancel, progress, completed count, open output folder
- Numbered filenames, local history database (mode is recorded too)
- English interface, MEEM ONLINE ACADEMY branding

## Important
Use only videos you own or have explicit permission to download and convert. Follow YouTube's Terms of Service and applicable copyright law. This app does not bypass DRM, private-video controls, or other access restrictions. Some content may not be downloadable.

## Version 1.2.0 (14 December 2026)
- Renamed from "Playlist MP3 Studio" to **Playlist Converter** — because
  the playlist can now come out as audio or video, not MP3 only.
- EXE is now `Playlist Converter.exe`. Audio/Video modes unchanged.

## Version 1.1.0 (14 December 2026)
- New: separate **Audio** and **Video** options at the top of the window.
- Video mode downloads each playlist entry as its own MP4 file with a
  quality choice (Best / 1080p / 720p / 480p / 360p).
- Settings change with the mode (MP3 bitrate for audio, resolution for video).
- Default save folder follows the mode (Music for audio, Videos for video).
- History database now records which mode was used.

## Version 1.0.0
- "Show playlist" button, per-video status, Pause / Resume and Cancel,
  "Open folder" button, completed count, local history, numbered MP3 files.

## Build the Windows EXE

You need Windows 10/11 and Python 3.10 or newer.

1. Install Python from https://www.python.org/downloads/ and enable **Add Python to PATH**.
2. Extract this project folder.
3. Double-click `build_windows.bat`.
4. When it finishes, find the app at `dist\Playlist Converter.exe`.

The build script downloads a Windows FFmpeg release from the official BtbN GitHub release repository and bundles the FFmpeg executables into the app. Internet access is required for the first build.

## Run from source / tests
```bat
py -m pip install -r requirements.txt
py test_modes.py
py app.py
```

## Build the EXE without a Windows PC (GitHub Actions)
Push this folder to a GitHub repository, open the **Actions** tab, run
**Build Windows EXE**, then download the `Playlist-Converter-Windows`
artifact — it contains `Playlist Converter.exe`. The workflow also
publishes the EXE on the repository's Releases page.

## Troubleshooting
- If a playlist entry is unavailable, it may be skipped.
- If YouTube changes its delivery format, update yt-dlp by rebuilding with the latest package.
- If Windows SmartScreen warns about an unsigned app, verify that you built it yourself from this source.

A Product by MEEM ONLINE ACADEMY
