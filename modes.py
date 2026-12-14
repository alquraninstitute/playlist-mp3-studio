"""Audio / Video mode definitions for Playlist MP3 Studio.

Pure logic only (no Qt, no yt-dlp import) so it can be unit-tested anywhere.
Use only for videos you own or have explicit permission to download.
"""

import os

MODE_AUDIO = "audio"
MODE_VIDEO = "video"
MODES = (MODE_AUDIO, MODE_VIDEO)

AUDIO_QUALITIES = ["128", "192", "320"]  # kbps

# Video quality label -> yt-dlp format selector.
# Prefer MP4 video + M4A audio so the merged file is a clean MP4;
# fall back to any best video+audio, then to a single combined file.
VIDEO_QUALITIES = {
    "Best": "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b",
    "1080p": "bv*[ext=mp4][height<=1080]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b",
    "720p": "bv*[ext=mp4][height<=720]+ba[ext=m4a]/bv*[height<=720]+ba/b[height<=720]/b",
    "480p": "bv*[ext=mp4][height<=480]+ba[ext=m4a]/bv*[height<=480]+ba/b[height<=480]/b",
    "360p": "bv*[ext=mp4][height<=360]+ba[ext=m4a]/bv*[height<=360]+ba/b[height<=360]/b",
}

# Postprocessor whose "finished" hook means one playlist entry is complete.
COMPLETION_POSTPROCESSOR = {
    MODE_AUDIO: "FFmpegExtractAudio",
    MODE_VIDEO: "FFmpegMetadata",
}


def build_ydl_options(mode, folder, quality, bundle_dir):
    """Return yt-dlp options for one mode (hooks are added by the caller)."""
    if mode not in MODES:
        raise ValueError(f"Unknown mode: {mode!r} (expected 'audio' or 'video')")

    options = {
        "ffmpeg_location": str(bundle_dir),
        "outtmpl": os.path.join(
            folder, "%(playlist_index)03d - %(title).180B.%(ext)s"),
        "noplaylist": False,
        "ignoreerrors": True,
        "windowsfilenames": True,
        "trim_file_name": 180,
        "quiet": True,
        "no_warnings": True,
        "continuedl": True,
        "retries": 5,
        "fragment_retries": 5,
    }

    if mode == MODE_AUDIO:
        if str(quality) not in AUDIO_QUALITIES:
            raise ValueError(f"Unknown MP3 quality: {quality!r}")
        options["format"] = "bestaudio/best"
        options["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": str(quality),
        }]
    else:
        if quality not in VIDEO_QUALITIES:
            raise ValueError(f"Unknown video quality: {quality!r}")
        options["format"] = VIDEO_QUALITIES[quality]
        options["merge_output_format"] = "mp4"
        # Runs once per finished entry (after any merge), so the app can
        # count completed videos and mark them Done.
        options["postprocessors"] = [{"key": "FFmpegMetadata"}]

    return options
