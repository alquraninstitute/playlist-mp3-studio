"""Unit tests for Audio/Video mode options. No network, no downloads.

Run:  python test_modes.py
"""

from modes import (
    AUDIO_QUALITIES, COMPLETION_POSTPROCESSOR, MODE_AUDIO, MODE_VIDEO,
    VIDEO_QUALITIES, build_ydl_options,
)

FOLDER = "C:\\Users\\Test\\Music\\Playlist MP3 Studio"
BUNDLE = "C:\\bundle"


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


# --- Audio mode: every bitrate -> MP3 extraction ---
for kbps in AUDIO_QUALITIES:
    opts = build_ydl_options(MODE_AUDIO, FOLDER, kbps, BUNDLE)
    check(opts["format"] == "bestaudio/best", f"audio {kbps}: bestaudio format")
    pp = opts["postprocessors"][0]
    check(pp["key"] == "FFmpegExtractAudio" and pp["preferredcodec"] == "mp3"
          and pp["preferredquality"] == kbps, f"audio {kbps}: MP3 postprocessor")
    check("merge_output_format" not in opts, f"audio {kbps}: no video merge")

# --- Video mode: every quality -> height-capped MP4 merge, no MP3 step ---
for label, selector in VIDEO_QUALITIES.items():
    opts = build_ydl_options(MODE_VIDEO, FOLDER, label, BUNDLE)
    check(opts["format"] == selector, f"video {label}: format selector")
    check(opts["merge_output_format"] == "mp4", f"video {label}: MP4 merge")
    keys = [pp["key"] for pp in opts["postprocessors"]]
    check("FFmpegExtractAudio" not in keys, f"video {label}: no MP3 extraction")
    if label != "Best":
        height = label.rstrip("p")
        check(f"height<={height}" in selector, f"video {label}: height cap")

# --- Shared behaviour in both modes ---
for mode, quality in ((MODE_AUDIO, "192"), (MODE_VIDEO, "720p")):
    opts = build_ydl_options(mode, FOLDER, quality, BUNDLE)
    check("%(playlist_index)03d" in opts["outtmpl"],
          f"{mode}: numbered filenames")
    check(opts["noplaylist"] is False, f"{mode}: whole playlist")
    check(opts["ffmpeg_location"] == BUNDLE, f"{mode}: bundled ffmpeg")

check(COMPLETION_POSTPROCESSOR[MODE_AUDIO] == "FFmpegExtractAudio",
      "audio completion hook")
check(COMPLETION_POSTPROCESSOR[MODE_VIDEO] == "FFmpegMetadata",
      "video completion hook")

# --- Bad input is rejected, never silently guessed ---
for mode, quality in (("audio", "999"), ("video", "4K"), ("photo", "720p")):
    try:
        build_ydl_options(mode, FOLDER, quality, BUNDLE)
    except ValueError:
        print(f"PASS: rejects {mode}/{quality}")
    else:
        raise AssertionError(f"should reject {mode}/{quality}")

print("\nALL TESTS PASSED")
