# MEEM Converter — Multimedia Converter

**MEEM ONLINE ACADEMY** • Learn • Create • Innovate

A Windows desktop application with five converters, each on its own tag
at the top of the window. Select a tag and that converter appears below:

1. **Playlist → MP3** — an authorized playlist, one numbered MP3 per video
   (128 / 192 / 320 kbps)
2. **Playlist → Video** — an authorized playlist, one numbered MP4 per video
   (Best / 1080p / 720p / 480p / 360p)
3. **Audio/Video → Audio** — take the sound out of one audio or video file
   (MP3 / WAV / M4A / OGG / FLAC, bitrate choice)
4. **Video → Video** — convert one video file to MP4 / MKV / WEBM / MOV / AVI
   (Original / 1080p / 720p / 480p / 360p)
5. **Audio → Audio** — convert one audio file to
   MP3 / WAV / M4A / OGG / FLAC / AAC (bitrate choice)

## استعمال کا طریقہ (How to use)

1. اوپر والے ٹیگوں میں سے اپنا کنورٹر منتخب کریں — نیچے وہی کنورٹر آ جائے گا۔
2. **پلے لسٹ والے کنورٹر:** پلے لسٹ کا لنک لگائیں، **Show playlist** دبائیں،
   فولڈر اور کوالٹی منتخب کریں، اجازت والا خانہ ٹک کریں اور **Start** دبائیں۔
   ہر فائل نمبر کے ساتھ بنے گی: `001 - Title.mp3` یا `001 - Title.mp4`۔
   Pause / Resume اور Cancel بھی موجود ہیں۔
3. **فائل والے کنورٹر:** فائل کو کھینچ کر خانے میں چھوڑیں یا **Choose file**
   سے منتخب کریں، فارمیٹ اور کوالٹی چنیں، فولڈر منتخب کریں اور
   **Start conversion** دبائیں۔ اصل فائل ویسے ہی رہے گی، نئی فائل الگ بنے گی۔

## Features
- Five converters on clear tags: Playlist → MP3, Playlist → Video,
  Audio/Video → Audio, Video → Video, Audio → Audio
- Drag-and-drop file selection, output folder choice, progress, Cancel
- Playlist list with per-video status, Pause / Resume, numbered filenames
- Local history database (converter and quality recorded)
- English interface, MEEM ONLINE ACADEMY branding (navy / gold / cream)

## Important
Use only content you own or have explicit permission to download and
convert. Follow YouTube's Terms of Service and applicable copyright law.
This app does not bypass DRM, private-video controls, or other access
restrictions. Some content may not be downloadable.

## Version 2.0.0 (14 December 2026)
- Renamed to **MEEM Converter**; inside header is **Multimedia Converter**
  with a tag for each converter.
- New converters: Audio/Video → Audio, Video → Video, Audio → Audio
  (FFmpeg, drag-and-drop, format + quality choices).
- MEEM ONLINE ACADEMY branding in header and footer.

## Version 1.2.0 (14 December 2026)
- Renamed from "Playlist MP3 Studio" to "Playlist Converter".

## Version 1.1.0 (14 December 2026)
- Separate **Audio** and **Video** playlist modes with quality choices.

## Version 1.0.0
- "Show playlist" list, per-video status, Pause / Resume and Cancel,
  numbered MP3 files, local history.

## Build the Windows EXE

You need Windows 10/11 and Python 3.10 or newer.

1. Install Python from https://www.python.org/downloads/ and enable **Add Python to PATH**.
2. Extract this project folder.
3. Double-click `build_windows.bat`.
4. When it finishes, find the app at `dist\MEEM Converter.exe`.

The build script downloads a Windows FFmpeg release from the official BtbN
GitHub release repository and bundles the FFmpeg executables into the app.
Internet access is required for the first build.

## Run from source / tests
```bat
py -m pip install -r requirements.txt
py test_modes.py
py test_converters.py
py app.py
```

## Build the EXE without a Windows PC (GitHub Actions)
Push this folder to a GitHub repository, open the **Actions** tab, run
**Build Windows EXE**, then download the `MEEM-Converter-Windows`
artifact — it contains `MEEM Converter.exe`. The workflow also publishes
the EXE on the repository's Releases page.

## Troubleshooting
- If a playlist entry is unavailable, it may be skipped.
- If YouTube changes its delivery format, update yt-dlp by rebuilding with
  the latest package.
- If a file does not convert, it may be damaged or in an unsupported format.
- If Windows SmartScreen warns about an unsigned app, verify that you built
  it yourself from this source.

A Product by MEEM ONLINE ACADEMY
