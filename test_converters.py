"""Unit tests for MEEM Converter local file converters.

No network. Command-building tests always run; if FFmpeg is available a
real conversion of tiny generated files is also tested.
Run:  python test_converters.py
"""

import os
import shutil
import subprocess
import tempfile

from converters import (
    AUDIO_FORMATS, AUDIO_TO_AUDIO, BITRATES, EXTRACT_AUDIO, EXTRACT_FORMATS,
    RESOLUTIONS, VIDEO_FORMATS, VIDEO_TO_VIDEO, build_ffmpeg_command,
    default_output_path, formats_for, output_extension, validate_source,
)

COUNT = 0


def check(condition, message):
    global COUNT
    if not condition:
        raise AssertionError(message)
    COUNT += 1
    print("PASS:", message)


# --- Every format of every converter builds a sane command ---
for kind, source in ((EXTRACT_AUDIO, "clip.mp4"),
                     (AUDIO_TO_AUDIO, "song.wav"),
                     (VIDEO_TO_VIDEO, "movie.mkv")):
    for fmt in formats_for(kind):
        quality = "720p" if kind == VIDEO_TO_VIDEO else "192"
        out = "out" + output_extension(kind, fmt)
        cmd = build_ffmpeg_command(kind, source, out, fmt, quality)
        check(cmd[0] == "ffmpeg" and "-i" in cmd and cmd[-1] == out,
              f"{kind} -> {fmt}: command shape")
        if kind == VIDEO_TO_VIDEO:
            check("0:v:0" in cmd and "scale=-2:min(720\\,ih)" in cmd,
                  f"{kind} -> {fmt}: video map + downscale")
        else:
            check("-vn" in cmd and "0:a:0" in cmd,
                  f"{kind} -> {fmt}: audio only")

# --- Bitrates ---
for bitrate in BITRATES:
    cmd = build_ffmpeg_command(AUDIO_TO_AUDIO, "a.wav", "a.mp3", "MP3", bitrate)
    check(f"{bitrate}k" in cmd, f"bitrate {bitrate}k applied")
for fmt in ("WAV", "FLAC"):  # lossless: no bitrate flag
    cmd = build_ffmpeg_command(AUDIO_TO_AUDIO, "a.mp3", "a" + output_extension(
        AUDIO_TO_AUDIO, fmt), fmt, "192")
    check("-b:a" not in cmd, f"{fmt}: lossless, no bitrate")

# --- Resolutions ---
for res in RESOLUTIONS:
    cmd = build_ffmpeg_command(VIDEO_TO_VIDEO, "v.mp4", "v.mkv", "MKV", res)
    if res == "Original":
        check("-vf" not in cmd, "Original: no scaling")
    else:
        check(f"scale=-2:min({res.rstrip('p')}\\,ih)" in cmd,
              f"{res}: downscale only")

# --- Format lists match the promised converters ---
check(EXTRACT_FORMATS == ("MP3", "WAV", "M4A", "OGG", "FLAC"),
      "extract formats")
check(AUDIO_FORMATS == ("MP3", "WAV", "M4A", "OGG", "FLAC", "AAC"),
      "audio formats")
check(VIDEO_FORMATS == ("MP4", "MKV", "WEBM", "MOV", "AVI"),
      "video formats")

# --- Source validation ---
check(validate_source(EXTRACT_AUDIO, "x.MP4") == "x.MP4",
      "extract accepts video")
check(validate_source(EXTRACT_AUDIO, "x.mp3") == "x.mp3",
      "extract accepts audio")
for kind, bad in ((AUDIO_TO_AUDIO, "movie.mp4"),
                  (VIDEO_TO_VIDEO, "song.mp3"),
                  (EXTRACT_AUDIO, "notes.txt"),
                  (AUDIO_TO_AUDIO, "")):
    try:
        validate_source(kind, bad)
    except ValueError:
        check(True, f"rejects {kind} source {bad!r}")
    else:
        raise AssertionError(f"should reject {kind} source {bad!r}")

# --- Bad format / quality rejected ---
for kind, source, fmt, quality in (
        (AUDIO_TO_AUDIO, "a.wav", "MP4", "192"),
        (VIDEO_TO_VIDEO, "v.mp4", "MP3", "720p"),
        (EXTRACT_AUDIO, "v.mp4", "AAC", "192"),
        (AUDIO_TO_AUDIO, "a.wav", "MP3", "999"),
        (VIDEO_TO_VIDEO, "v.mp4", "MP4", "4K"),
        ("photo", "a.wav", "MP3", "192")):
    try:
        build_ffmpeg_command(kind, source, "out.bin", fmt, quality)
    except ValueError:
        check(True, f"rejects {kind}/{fmt}/{quality}")
    else:
        raise AssertionError(f"should reject {kind}/{fmt}/{quality}")

# --- Output naming never overwrites ---
with tempfile.TemporaryDirectory() as tmp:
    src = os.path.join(tmp, "song.wav")
    open(src, "wb").close()
    out = default_output_path(AUDIO_TO_AUDIO, src, tmp, "MP3")
    check(out == os.path.join(tmp, "song.mp3"), "output name from source")
    open(out, "wb").close()
    out2 = default_output_path(AUDIO_TO_AUDIO, src, tmp, "MP3")
    check(out2 == os.path.join(tmp, "song (1).mp3"), "no overwrite: (1)")
    same = default_output_path(AUDIO_TO_AUDIO, out, tmp, "MP3")
    check(same.endswith("song (converted).mp3")
          or same.endswith("song (2).mp3"), "same-format keeps original safe")

# --- Real conversions with FFmpeg, when available ---
ffmpeg = shutil.which("ffmpeg")
if ffmpeg:
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "tone.wav")
        subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
             "-ar", "44100", wav], check=True)
        for fmt in AUDIO_FORMATS:
            out = os.path.join(tmp, "tone-out" + output_extension(
                AUDIO_TO_AUDIO, fmt))
            cmd = build_ffmpeg_command(
                AUDIO_TO_AUDIO, wav, out, fmt, "192", ffmpeg=ffmpeg)
            subprocess.run(cmd, check=True, capture_output=True)
            check(os.path.getsize(out) > 0, f"real audio -> {fmt}")

        mp4 = os.path.join(tmp, "clip.mp4")
        subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10:duration=1",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
             "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-c:a", "aac", mp4], check=True)
        for fmt in EXTRACT_FORMATS:
            out = os.path.join(tmp, "clip-out" + output_extension(
                EXTRACT_AUDIO, fmt))
            cmd = build_ffmpeg_command(
                EXTRACT_AUDIO, mp4, out, fmt, "192", ffmpeg=ffmpeg)
            subprocess.run(cmd, check=True, capture_output=True)
            check(os.path.getsize(out) > 0, f"real extract -> {fmt}")
        for fmt in VIDEO_FORMATS:
            out = os.path.join(tmp, "clip-out" + output_extension(
                VIDEO_TO_VIDEO, fmt))
            if os.path.exists(out):
                os.remove(out)
            cmd = build_ffmpeg_command(
                VIDEO_TO_VIDEO, mp4, out, fmt, "360p", ffmpeg=ffmpeg)
            subprocess.run(cmd, check=True, capture_output=True)
            check(os.path.getsize(out) > 0, f"real video -> {fmt}")
else:
    print("SKIP: ffmpeg not found, real conversion tests skipped")

print(f"\nALL TESTS PASSED ({COUNT} checks)")
