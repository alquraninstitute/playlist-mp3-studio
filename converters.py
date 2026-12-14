"""Local file converters for MEEM Converter (FFmpeg command building).

Pure logic only (no Qt) so it can be unit-tested anywhere. The app runs the
commands returned here with the bundled FFmpeg. Use only files you own or
have permission to convert.
"""

import os

# Converter kinds
EXTRACT_AUDIO = "extract_audio"    # single audio/video file -> audio
VIDEO_TO_VIDEO = "video_to_video"  # video file -> video file
AUDIO_TO_AUDIO = "audio_to_audio"  # audio file -> audio file
KINDS = (EXTRACT_AUDIO, VIDEO_TO_VIDEO, AUDIO_TO_AUDIO)

AUDIO_FORMATS = ("MP3", "WAV", "M4A", "OGG", "FLAC", "AAC")
EXTRACT_FORMATS = ("MP3", "WAV", "M4A", "OGG", "FLAC")
VIDEO_FORMATS = ("MP4", "MKV", "WEBM", "MOV", "AVI")

BITRATES = ("128", "192", "256", "320")  # kbps
RESOLUTIONS = ("Original", "1080p", "720p", "480p", "360p")

AUDIO_EXTENSIONS = {
    ".mp3", ".wav", ".m4a", ".ogg", ".oga", ".flac", ".aac", ".wma",
    ".opus", ".aiff", ".aif", ".amr", ".mka",
}
VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".webm", ".mov", ".avi", ".wmv", ".flv", ".m4v",
    ".mpg", ".mpeg", ".3gp", ".ts", ".mts", ".vob",
}

# format -> (extension, audio codec, uses bitrate)
_AUDIO_CODECS = {
    "MP3": (".mp3", "libmp3lame", True),
    "WAV": (".wav", "pcm_s16le", False),
    "M4A": (".m4a", "aac", True),
    "OGG": (".ogg", "libvorbis", True),
    "FLAC": (".flac", "flac", False),
    "AAC": (".aac", "aac", True),
}

# format -> (extension, video codec args, audio codec, audio bitrate)
_VIDEO_CODECS = {
    "MP4": (".mp4", ["-c:v", "libx264", "-preset", "medium", "-crf", "20"],
            "aac", "192k"),
    "MKV": (".mkv", ["-c:v", "libx264", "-preset", "medium", "-crf", "20"],
            "aac", "192k"),
    "WEBM": (".webm", ["-c:v", "libvpx-vp9", "-crf", "30", "-b:v", "0"],
             "libopus", "160k"),
    "MOV": (".mov", ["-c:v", "libx264", "-preset", "medium", "-crf", "20"],
            "aac", "192k"),
    "AVI": (".avi", ["-c:v", "mpeg4", "-q:v", "3"], "libmp3lame", "192k"),
}


def formats_for(kind):
    if kind == EXTRACT_AUDIO:
        return EXTRACT_FORMATS
    if kind == AUDIO_TO_AUDIO:
        return AUDIO_FORMATS
    if kind == VIDEO_TO_VIDEO:
        return VIDEO_FORMATS
    raise ValueError(f"Unknown converter: {kind!r}")


def accepted_extensions(kind):
    if kind == EXTRACT_AUDIO:
        return AUDIO_EXTENSIONS | VIDEO_EXTENSIONS
    if kind == AUDIO_TO_AUDIO:
        return AUDIO_EXTENSIONS
    if kind == VIDEO_TO_VIDEO:
        return VIDEO_EXTENSIONS
    raise ValueError(f"Unknown converter: {kind!r}")


def validate_source(kind, source):
    """Raise ValueError with a clear message if the source cannot be used."""
    if kind not in KINDS:
        raise ValueError(f"Unknown converter: {kind!r}")
    if not source or not str(source).strip():
        raise ValueError("Please choose a file first.")
    ext = os.path.splitext(str(source))[1].lower()
    if ext not in accepted_extensions(kind):
        if kind == AUDIO_TO_AUDIO:
            raise ValueError(
                "This converter needs an audio file "
                "(MP3, WAV, M4A, OGG, FLAC, AAC...).")
        if kind == VIDEO_TO_VIDEO:
            raise ValueError(
                "This converter needs a video file "
                "(MP4, MKV, WEBM, MOV, AVI...).")
        raise ValueError("Please choose an audio or video file.")
    return str(source)


def output_extension(kind, fmt):
    fmt = str(fmt).upper()
    if fmt not in formats_for(kind):
        raise ValueError(f"Unknown format {fmt!r} for {kind}")
    if kind == VIDEO_TO_VIDEO:
        return _VIDEO_CODECS[fmt][0]
    return _AUDIO_CODECS[fmt][0]


def default_output_path(kind, source, folder, fmt):
    """Output path in folder; never overwrites an existing file."""
    ext = output_extension(kind, fmt)
    stem = os.path.splitext(os.path.basename(str(source)))[0]
    candidate = os.path.join(folder, stem + ext)
    if os.path.abspath(candidate) == os.path.abspath(str(source)):
        candidate = os.path.join(folder, stem + " (converted)" + ext)
    counter = 1
    while os.path.exists(candidate):
        candidate = os.path.join(folder, f"{stem} ({counter}){ext}")
        counter += 1
    return candidate


def _audio_args(fmt, bitrate):
    fmt = str(fmt).upper()
    _, codec, uses_bitrate = _AUDIO_CODECS[fmt]
    args = ["-vn", "-map", "0:a:0", "-c:a", codec]
    if uses_bitrate:
        if str(bitrate) not in BITRATES:
            raise ValueError(f"Unknown bitrate: {bitrate!r}")
        args += ["-b:a", f"{bitrate}k"]
    return args


def _video_args(fmt, resolution):
    fmt = str(fmt).upper()
    _, video_args, audio_codec, audio_bitrate = _VIDEO_CODECS[fmt]
    if resolution not in RESOLUTIONS:
        raise ValueError(f"Unknown resolution: {resolution!r}")
    args = ["-map", "0:v:0", "-map", "0:a?"]
    if resolution != "Original":
        height = resolution.rstrip("p")
        # Downscale only: never enlarge a smaller video.
        args += ["-vf", f"scale=-2:min({height}\\,ih)"]
    args += video_args
    args += ["-c:a", audio_codec, "-b:a", audio_bitrate]
    if fmt in ("MP4", "MOV"):
        args += ["-movflags", "+faststart"]
    return args


def build_ffmpeg_command(kind, source, output, fmt, quality,
                         ffmpeg="ffmpeg"):
    """Return the full FFmpeg argument list for one conversion.

    quality is a bitrate in kbps for audio converters and a resolution
    label for the video converter.
    """
    validate_source(kind, source)
    fmt = str(fmt).upper()
    if fmt not in formats_for(kind):
        raise ValueError(f"Unknown format {fmt!r} for {kind}")
    if not output:
        raise ValueError("No output file given.")

    command = [str(ffmpeg), "-hide_banner", "-nostdin", "-y",
               "-i", str(source)]
    if kind == VIDEO_TO_VIDEO:
        command += _video_args(fmt, quality)
    else:
        command += _audio_args(fmt, quality)
    command.append(str(output))
    return command
