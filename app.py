"""MEEM Converter — Multimedia Converter by MEEM ONLINE ACADEMY.

Converters:
  1. Playlist to MP3    — authorized playlist, one MP3 per video
  2. Playlist to Video  — authorized playlist, one MP4 per video
  3. Audio/Video to Audio — extract audio from a single file
  4. Video to Video     — convert a video file to another format
  5. Audio to Audio     — convert an audio file to another format

Use only content you own or have explicit permission to download and
convert. This app does not bypass DRM, private-video controls, or any
other access restriction.
"""

import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QTableWidget, QTableWidgetItem, QTabWidget, QTextEdit, QVBoxLayout,
    QWidget,
)

from converters import (
    AUDIO_TO_AUDIO, BITRATES, EXTRACT_AUDIO, RESOLUTIONS, VIDEO_TO_VIDEO,
    build_ffmpeg_command, default_output_path, formats_for, validate_source,
)
from modes import (
    AUDIO_QUALITIES, COMPLETION_POSTPROCESSOR, MODE_AUDIO, MODE_VIDEO,
    VIDEO_QUALITIES, build_ydl_options,
)

APP_NAME = "MEEM Converter"
APP_VERSION = "2.0.0"


def bundle_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def find_tool(name: str) -> str:
    """Bundled FFmpeg first, then the system PATH."""
    exe = name + (".exe" if sys.platform.startswith("win") else "")
    bundled = bundle_dir() / exe
    if bundled.exists():
        return str(bundled)
    return shutil.which(name) or str(bundled)


def history_db_path() -> Path:
    base = Path.home() / ".playlist-mp3-studio"
    base.mkdir(parents=True, exist_ok=True)
    return base / "history.db"


def record_history(url: str, folder: str, quality: str, result: str,
                   mode: str = MODE_AUDIO) -> None:
    try:
        with sqlite3.connect(history_db_path()) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS history "
                "(id INTEGER PRIMARY KEY, when_ TEXT, url TEXT, folder TEXT, "
                "quality TEXT, result TEXT, mode TEXT)"
            )
            try:  # older databases have no mode column yet
                conn.execute("ALTER TABLE history ADD COLUMN mode TEXT")
            except sqlite3.OperationalError:
                pass
            conn.execute(
                "INSERT INTO history (when_, url, folder, quality, result, mode) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (datetime.now().isoformat(timespec="seconds"), url, folder,
                 quality, result, mode),
            )
    except Exception:
        pass  # history is optional; never block conversion


# --------------------------------------------------------------------------
# Playlist workers (yt-dlp)
# --------------------------------------------------------------------------

class InfoWorker(QThread):
    """Reads playlist information without downloading."""
    info_ready = Signal(str, list)   # playlist title, [(index, title, duration)]
    failed = Signal(str)

    def __init__(self, url):
        super().__init__()
        self.url = url

    def run(self):
        try:
            import yt_dlp
            options = {
                "quiet": True, "no_warnings": True,
                "extract_flat": "in_playlist", "skip_download": True,
                "ignoreerrors": True,
            }
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(self.url, download=False)
            entries = []
            if info and info.get("entries"):
                for i, entry in enumerate(info["entries"], start=1):
                    if not entry:
                        entries.append((i, "(unavailable)", ""))
                        continue
                    dur = entry.get("duration")
                    dur_text = ""
                    if dur:
                        dur = int(dur)
                        dur_text = f"{dur // 60}:{dur % 60:02d}"
                    entries.append((i, entry.get("title") or "(untitled)", dur_text))
                title = info.get("title") or "Playlist"
            elif info:
                entries.append((1, info.get("title") or "(untitled)", ""))
                title = info.get("title") or "Video"
            else:
                raise RuntimeError("Could not read this playlist.")
            self.info_ready.emit(title, entries)
        except Exception as exc:
            self.failed.emit(str(exc))


class DownloadWorker(QThread):
    progress = Signal(int)          # current file percent
    overall = Signal(int, int)      # finished count, total count
    item_status = Signal(int, str)  # playlist index, status text
    status = Signal(str)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, url, folder, quality, total_hint=0, mode=MODE_AUDIO):
        super().__init__()
        self.url = url
        self.folder = folder
        self.quality = quality
        self.mode = mode
        self.total_hint = total_hint
        self.cancel_requested = False
        self._pause_event = threading.Event()
        self._pause_event.set()  # set = running, clear = paused
        self.done_count = 0

    def cancel(self):
        self.cancel_requested = True
        self._pause_event.set()  # wake up so cancellation can proceed

    def pause(self):
        self._pause_event.clear()

    def resume(self):
        self._pause_event.set()

    @property
    def paused(self):
        return not self._pause_event.is_set()

    def run(self):
        try:
            import yt_dlp

            os.makedirs(self.folder, exist_ok=True)

            def wait_if_paused():
                while not self._pause_event.wait(timeout=0.25):
                    if self.cancel_requested:
                        raise RuntimeError("Download cancelled by user.")
                if self.cancel_requested:
                    raise RuntimeError("Download cancelled by user.")

            def progress_hook(data):
                wait_if_paused()
                state = data.get("status")
                info = data.get("info_dict") or {}
                index = info.get("playlist_index") or 0
                if state == "downloading":
                    total = data.get("total_bytes") or data.get("total_bytes_estimate")
                    done = data.get("downloaded_bytes", 0)
                    if total:
                        self.progress.emit(max(0, min(99, int(done * 100 / total))))
                    if index:
                        self.item_status.emit(index, "Downloading")
                    self.status.emit(f"Downloading: {info.get('title', '')}")
                elif state == "finished":
                    self.progress.emit(100)
                    if index:
                        self.item_status.emit(index, "Converting")
                    self.status.emit(
                        "Converting audio to MP3..." if self.mode == MODE_AUDIO
                        else "Finishing video file (MP4)...")

            def postprocessor_hook(data):
                if (data.get("status") == "finished"
                        and data.get("postprocessor")
                        == COMPLETION_POSTPROCESSOR[self.mode]):
                    info = data.get("info_dict") or {}
                    index = info.get("playlist_index") or 0
                    self.done_count += 1
                    if index:
                        self.item_status.emit(index, "Done ✓")
                    total = self.total_hint or info.get("n_entries") or 0
                    self.overall.emit(self.done_count, int(total))

            options = build_ydl_options(
                self.mode, self.folder, self.quality, bundle_dir())
            options["progress_hooks"] = [progress_hook]
            options["postprocessor_hooks"] = [postprocessor_hook]
            self.status.emit("Reading playlist...")
            with yt_dlp.YoutubeDL(options) as ydl:
                ydl.download([self.url])
            if self.cancel_requested:
                record_history(self.url, self.folder, self.quality,
                               "cancelled", mode=self.mode)
                self.finished_ok.emit("Download cancelled.")
            else:
                record_history(self.url, self.folder, self.quality,
                               f"finished ({self.done_count} files)",
                               mode=self.mode)
                self.progress.emit(100)
                kind = "MP3" if self.mode == MODE_AUDIO else "MP4 video"
                self.finished_ok.emit(
                    f"Finished. {self.done_count} {kind} file(s) saved in:"
                    f"\n{self.folder}")
        except Exception as exc:
            record_history(self.url, self.folder, self.quality,
                           f"error: {exc}", mode=self.mode)
            self.failed.emit(str(exc))


# --------------------------------------------------------------------------
# Local file conversion worker (FFmpeg)
# --------------------------------------------------------------------------

_TIME_RE = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")


def probe_duration(source: str) -> float:
    try:
        result = subprocess.run(
            [find_tool("ffprobe"), "-v", "error", "-show_entries",
             "format=duration", "-of", "csv=p=0", source],
            capture_output=True, text=True, timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return float(result.stdout.strip())
    except Exception:
        return 0.0


class ConvertWorker(QThread):
    progress = Signal(int)
    status = Signal(str)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, kind, source, output, fmt, quality):
        super().__init__()
        self.kind = kind
        self.source = source
        self.output = output
        self.fmt = fmt
        self.quality = quality
        self.process = None
        self.cancel_requested = False

    def cancel(self):
        self.cancel_requested = True
        if self.process and self.process.poll() is None:
            self.process.terminate()

    def run(self):
        label = f"{self.kind}:{self.fmt} {self.quality}"
        try:
            os.makedirs(os.path.dirname(self.output) or ".", exist_ok=True)
            command = build_ffmpeg_command(
                self.kind, self.source, self.output, self.fmt, self.quality,
                ffmpeg=find_tool("ffmpeg"))
            duration = probe_duration(self.source)
            self.status.emit(
                f"Converting {os.path.basename(self.source)} to {self.fmt}...")
            self.process = subprocess.Popen(
                command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                text=True, errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            tail = []
            for line in self.process.stderr:
                tail.append(line.rstrip())
                del tail[:-12]
                match = _TIME_RE.search(line)
                if match and duration > 0:
                    done = (int(match.group(1)) * 3600
                            + int(match.group(2)) * 60
                            + float(match.group(3)))
                    self.progress.emit(
                        max(0, min(99, int(done * 100 / duration))))
            code = self.process.wait()
            if self.cancel_requested:
                self._remove_partial()
                record_history(self.source, os.path.dirname(self.output),
                               label, "cancelled", mode=self.kind)
                self.finished_ok.emit("Conversion cancelled.")
            elif code == 0 and os.path.exists(self.output):
                record_history(self.source, os.path.dirname(self.output),
                               label, "finished (1 file)", mode=self.kind)
                self.progress.emit(100)
                self.finished_ok.emit(
                    f"Finished. Converted file saved:\n{self.output}")
            else:
                self._remove_partial()
                detail = "\n".join(tail[-4:]) or f"FFmpeg exit code {code}"
                record_history(self.source, os.path.dirname(self.output),
                               label, f"error: {detail}", mode=self.kind)
                self.failed.emit(
                    "Conversion failed. The file may be damaged or in an "
                    "unsupported format.\n" + detail)
        except Exception as exc:
            record_history(self.source, os.path.dirname(self.output),
                           label, f"error: {exc}", mode=self.kind)
            self.failed.emit(str(exc))

    def _remove_partial(self):
        try:
            if os.path.exists(self.output):
                os.remove(self.output)
        except OSError:
            pass


# --------------------------------------------------------------------------
# Converter pages
# --------------------------------------------------------------------------

class PlaylistPage(QWidget):
    """Playlist to MP3 (audio) or Playlist to Video (MP4)."""

    def __init__(self, mode, log):
        super().__init__()
        self.mode = mode
        self.log = log
        self.worker = None
        self.info_worker = None
        self.total_items = 0
        self.folder_custom = False
        base = "Music" if mode == MODE_AUDIO else "Videos"
        self.output_folder = str(Path.home() / base / APP_NAME)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 10, 4, 4)
        layout.setSpacing(10)

        intro = QLabel(
            "Every video in the playlist becomes a separate, numbered MP3 file."
            if mode == MODE_AUDIO else
            "Every video in the playlist becomes a separate, numbered MP4 file.")
        intro.setObjectName("subtitle")
        layout.addWidget(intro)

        url_group = QGroupBox("Step 1 — YouTube playlist")
        url_layout = QHBoxLayout(url_group)
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Paste a playlist URL here")
        self.info_button = QPushButton("Show playlist")
        self.info_button.clicked.connect(self.fetch_info)
        url_layout.addWidget(self.url_input, 1)
        url_layout.addWidget(self.info_button)
        layout.addWidget(url_group)

        self.playlist_label = QLabel("")
        self.playlist_label.setObjectName("subtitle")
        layout.addWidget(self.playlist_label)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["#", "Title", "Length", "Status"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 44)
        self.table.setColumnWidth(1, 440)
        self.table.setColumnWidth(2, 70)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.table, 1)

        folder_group = QGroupBox("Step 2 — Save location")
        folder_layout = QHBoxLayout(folder_group)
        self.folder_label = QLabel(self.output_folder)
        self.folder_label.setWordWrap(True)
        browse = QPushButton("Choose folder")
        browse.clicked.connect(self.choose_folder)
        open_btn = QPushButton("Open folder")
        open_btn.clicked.connect(self.open_folder)
        folder_layout.addWidget(self.folder_label, 1)
        folder_layout.addWidget(browse)
        folder_layout.addWidget(open_btn)
        layout.addWidget(folder_group)

        options = QHBoxLayout()
        options.addWidget(QLabel(
            "MP3 quality:" if mode == MODE_AUDIO else "Video quality:"))
        self.quality = QComboBox()
        if mode == MODE_AUDIO:
            self.quality.addItems([f"{q} kbps" for q in AUDIO_QUALITIES])
            self.quality.setCurrentText("192 kbps")
        else:
            self.quality.addItems(list(VIDEO_QUALITIES))
            self.quality.setCurrentText("720p")
        options.addWidget(self.quality)
        options.addStretch()
        layout.addLayout(options)

        self.authorized = QCheckBox(
            "I own these videos or have permission to download them.")
        layout.addWidget(self.authorized)

        self.progress_bar = QProgressBar()
        layout.addWidget(self.progress_bar)
        self.status_label = QLabel("Ready")
        layout.addWidget(self.status_label)

        buttons = QHBoxLayout()
        self.start_button = QPushButton(
            "Start Playlist to MP3" if mode == MODE_AUDIO
            else "Start Playlist to Video")
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(self.start_download)
        self.pause_button = QPushButton("Pause")
        self.pause_button.setEnabled(False)
        self.pause_button.clicked.connect(self.toggle_pause)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_download)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.pause_button)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)

    # ---------- helpers ----------
    def valid_url(self):
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, APP_NAME, "Please paste a playlist URL.")
            return None
        if not (url.startswith("https://") or url.startswith("http://")):
            QMessageBox.warning(self, APP_NAME,
                                "Please enter a valid http or https URL.")
            return None
        return url

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Choose output folder", self.output_folder)
        if folder:
            self.output_folder = folder
            self.folder_custom = True
            self.folder_label.setText(folder)

    def open_folder(self):
        Path(self.output_folder).mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.output_folder))

    # ---------- playlist info ----------
    def fetch_info(self):
        url = self.valid_url()
        if not url:
            return
        self.info_button.setEnabled(False)
        self.status_label.setText("Reading playlist...")
        self.info_worker = InfoWorker(url)
        self.info_worker.info_ready.connect(self.on_info)
        self.info_worker.failed.connect(self.on_info_failed)
        self.info_worker.start()

    def on_info(self, title, entries):
        self.info_button.setEnabled(True)
        self.total_items = len(entries)
        self.playlist_label.setText(f"{title} — {len(entries)} video(s)")
        self.table.setRowCount(len(entries))
        for row, (index, name, duration) in enumerate(entries):
            self.table.setItem(row, 0, QTableWidgetItem(str(index)))
            self.table.setItem(row, 1, QTableWidgetItem(name))
            self.table.setItem(row, 2, QTableWidgetItem(duration))
            self.table.setItem(row, 3, QTableWidgetItem("Waiting"))
        self.status_label.setText("Ready")
        self.log.append(f"Playlist loaded: {title} ({len(entries)} videos)")

    def on_info_failed(self, message):
        self.info_button.setEnabled(True)
        self.status_label.setText("Could not read playlist")
        QMessageBox.critical(self, APP_NAME,
                             "Could not read playlist:\n" + message)

    # ---------- conversion ----------
    def start_download(self):
        url = self.valid_url()
        if not url:
            return
        if not self.authorized.isChecked():
            QMessageBox.warning(
                self, APP_NAME,
                "Please confirm that you own the content or have permission "
                "to download it.")
            return
        quality = (self.quality.currentText().split()[0]
                   if self.mode == MODE_AUDIO
                   else self.quality.currentText())
        self.progress_bar.setValue(0)
        self.log.append(
            f"Starting playlist processing ({self.mode} mode, {quality})...")
        self.start_button.setEnabled(False)
        self.quality.setEnabled(False)
        self.pause_button.setEnabled(True)
        self.pause_button.setText("Pause")
        self.cancel_button.setEnabled(True)
        self.worker = DownloadWorker(url, self.output_folder, quality,
                                     total_hint=self.total_items,
                                     mode=self.mode)
        self.worker.progress.connect(self.progress_bar.setValue)
        self.worker.status.connect(self.status_label.setText)
        self.worker.item_status.connect(self.on_item_status)
        self.worker.overall.connect(self.on_overall)
        self.worker.finished_ok.connect(self.on_success)
        self.worker.failed.connect(self.on_failure)
        self.worker.start()

    def on_item_status(self, index, text):
        row = index - 1
        if 0 <= row < self.table.rowCount():
            self.table.setItem(row, 3, QTableWidgetItem(text))

    def on_overall(self, done, total):
        if total:
            self.status_label.setText(f"Completed {done} of {total}")

    def toggle_pause(self):
        if not self.worker or not self.worker.isRunning():
            return
        if self.worker.paused:
            self.worker.resume()
            self.pause_button.setText("Pause")
            self.status_label.setText("Resumed")
        else:
            self.worker.pause()
            self.pause_button.setText("Resume")
            self.status_label.setText("Paused")

    def cancel_download(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.status_label.setText("Cancelling...")

    def _reset_buttons(self):
        self.start_button.setEnabled(True)
        self.quality.setEnabled(True)
        self.pause_button.setEnabled(False)
        self.pause_button.setText("Pause")
        self.cancel_button.setEnabled(False)

    def on_success(self, message):
        self.log.append(message)
        self.status_label.setText("Finished")
        self._reset_buttons()
        QMessageBox.information(self, APP_NAME, message)

    def on_failure(self, message):
        self.log.append("Error: " + message)
        self.status_label.setText("An error occurred")
        self._reset_buttons()
        QMessageBox.critical(self, APP_NAME, "Download failed:\n" + message)


class DropLabel(QLabel):
    """File drop area: click is handled by the Choose button beside it."""
    file_dropped = Signal(str)

    def __init__(self, text):
        super().__init__(text)
        self.setObjectName("drop")
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.setMinimumHeight(86)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls:
            self.file_dropped.emit(urls[0].toLocalFile())
            event.acceptProposedAction()


_LOCAL_PAGES = {
    EXTRACT_AUDIO: (
        "Take the sound out of one audio or video file and save it as audio.",
        "Audio / Video files (*.mp3 *.wav *.m4a *.ogg *.flac *.aac *.opus "
        "*.wma *.mp4 *.mkv *.webm *.mov *.avi *.wmv *.m4v *.mpg *.mpeg "
        "*.3gp *.ts);;All files (*.*)",
        "Music",
    ),
    VIDEO_TO_VIDEO: (
        "Convert one video file into another video format.",
        "Video files (*.mp4 *.mkv *.webm *.mov *.avi *.wmv *.flv *.m4v "
        "*.mpg *.mpeg *.3gp *.ts *.mts *.vob);;All files (*.*)",
        "Videos",
    ),
    AUDIO_TO_AUDIO: (
        "Convert one audio file into another audio format.",
        "Audio files (*.mp3 *.wav *.m4a *.ogg *.flac *.aac *.opus *.wma "
        "*.aiff *.amr);;All files (*.*)",
        "Music",
    ),
}


class LocalFilePage(QWidget):
    """Single-file converters: extract audio, video-to-video, audio-to-audio."""

    def __init__(self, kind, log):
        super().__init__()
        self.kind = kind
        self.log = log
        self.worker = None
        self.source = ""
        intro_text, self.file_filter, base = _LOCAL_PAGES[kind]
        self.output_folder = str(Path.home() / base / APP_NAME)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 10, 4, 4)
        layout.setSpacing(10)

        intro = QLabel(intro_text)
        intro.setObjectName("subtitle")
        layout.addWidget(intro)

        file_group = QGroupBox("Step 1 — Choose your file")
        file_layout = QVBoxLayout(file_group)
        self.drop = DropLabel(
            "Drag and drop your file here\nor use the Choose file button below")
        self.drop.file_dropped.connect(self.set_source)
        file_layout.addWidget(self.drop)
        row = QHBoxLayout()
        self.file_label = QLabel("No file chosen")
        self.file_label.setWordWrap(True)
        choose = QPushButton("Choose file")
        choose.clicked.connect(self.choose_file)
        row.addWidget(self.file_label, 1)
        row.addWidget(choose)
        file_layout.addLayout(row)
        layout.addWidget(file_group)

        folder_group = QGroupBox("Step 2 — Save location")
        folder_layout = QHBoxLayout(folder_group)
        self.folder_label = QLabel(self.output_folder)
        self.folder_label.setWordWrap(True)
        browse = QPushButton("Choose folder")
        browse.clicked.connect(self.choose_folder)
        open_btn = QPushButton("Open folder")
        open_btn.clicked.connect(self.open_folder)
        folder_layout.addWidget(self.folder_label, 1)
        folder_layout.addWidget(browse)
        folder_layout.addWidget(open_btn)
        layout.addWidget(folder_group)

        options = QHBoxLayout()
        options.addWidget(QLabel("Convert to:"))
        self.format_box = QComboBox()
        self.format_box.addItems(list(formats_for(kind)))
        options.addWidget(self.format_box)
        self.quality_label = QLabel(
            "Resolution:" if kind == VIDEO_TO_VIDEO else "Quality:")
        options.addWidget(self.quality_label)
        self.quality_box = QComboBox()
        if kind == VIDEO_TO_VIDEO:
            self.quality_box.addItems(list(RESOLUTIONS))
            self.quality_box.setCurrentText("Original")
        else:
            self.quality_box.addItems([f"{b} kbps" for b in BITRATES])
            self.quality_box.setCurrentText("192 kbps")
        options.addWidget(self.quality_box)
        options.addStretch()
        layout.addLayout(options)
        self.format_box.currentTextChanged.connect(self._format_changed)
        self._format_changed(self.format_box.currentText())

        note = QLabel(
            "Note: Convert only files you own or have permission to use.")
        note.setObjectName("note")
        layout.addWidget(note)

        self.progress_bar = QProgressBar()
        layout.addWidget(self.progress_bar)
        self.status_label = QLabel("Ready")
        layout.addWidget(self.status_label)

        buttons = QHBoxLayout()
        self.start_button = QPushButton("Start conversion")
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(self.start_conversion)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_conversion)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)
        layout.addStretch()

    def _format_changed(self, fmt):
        # WAV and FLAC are lossless; bitrate does not apply.
        lossless = fmt in ("WAV", "FLAC")
        self.quality_box.setEnabled(not lossless)
        self.quality_label.setEnabled(not lossless)

    def choose_file(self):
        start = os.path.dirname(self.source) if self.source else str(Path.home())
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose file", start, self.file_filter)
        if path:
            self.set_source(path)

    def set_source(self, path):
        try:
            validate_source(self.kind, path)
        except ValueError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        if not os.path.isfile(path):
            QMessageBox.warning(self, APP_NAME, "That file does not exist.")
            return
        self.source = path
        size_mb = os.path.getsize(path) / (1024 * 1024)
        self.file_label.setText(f"{os.path.basename(path)}  ({size_mb:.1f} MB)")
        self.drop.setText(f"Selected:\n{os.path.basename(path)}")
        self.status_label.setText("Ready")

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Choose output folder", self.output_folder)
        if folder:
            self.output_folder = folder
            self.folder_label.setText(folder)

    def open_folder(self):
        Path(self.output_folder).mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.output_folder))

    def start_conversion(self):
        if not self.source:
            QMessageBox.warning(self, APP_NAME, "Please choose a file first.")
            return
        fmt = self.format_box.currentText()
        quality = (self.quality_box.currentText()
                   if self.kind == VIDEO_TO_VIDEO
                   else self.quality_box.currentText().split()[0])
        output = default_output_path(
            self.kind, self.source, self.output_folder, fmt)
        self.progress_bar.setValue(0)
        self.log.append(
            f"Converting {os.path.basename(self.source)} to {fmt} ({quality})...")
        self.start_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.worker = ConvertWorker(
            self.kind, self.source, output, fmt, quality)
        self.worker.progress.connect(self.progress_bar.setValue)
        self.worker.status.connect(self.status_label.setText)
        self.worker.finished_ok.connect(self.on_success)
        self.worker.failed.connect(self.on_failure)
        self.worker.start()

    def cancel_conversion(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.status_label.setText("Cancelling...")

    def _reset_buttons(self):
        self.start_button.setEnabled(True)
        self.cancel_button.setEnabled(False)

    def on_success(self, message):
        self.log.append(message)
        self.status_label.setText("Finished")
        self._reset_buttons()
        QMessageBox.information(self, APP_NAME, message)

    def on_failure(self, message):
        self.log.append("Error: " + message)
        self.status_label.setText("An error occurred")
        self._reset_buttons()
        QMessageBox.critical(self, APP_NAME, message)


# --------------------------------------------------------------------------
# Main window: MEEM Converter / Multimedia Converter with converter tags
# --------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.resize(880, 860)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(26, 20, 26, 18)
        layout.setSpacing(10)

        # MEEM ONLINE ACADEMY branding header
        brand = QLabel("MEEM ONLINE ACADEMY")
        brand.setObjectName("brand")
        layout.addWidget(brand)
        title = QLabel("Multimedia Converter")
        title.setObjectName("title")
        layout.addWidget(title)
        subtitle = QLabel(
            "Learn • Create • Innovate\n"
            "Choose a converter below — playlist, audio and video, "
            "all in one place.")
        subtitle.setObjectName("subtitle")
        layout.addWidget(subtitle)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Activity details will appear here.")
        self.log.setMaximumHeight(78)

        # Converter tags: select a tag, its converter appears below.
        self.tabs = QTabWidget()
        self.tabs.setObjectName("converterTabs")
        self.pages = [
            PlaylistPage(MODE_AUDIO, self.log),
            PlaylistPage(MODE_VIDEO, self.log),
            LocalFilePage(EXTRACT_AUDIO, self.log),
            LocalFilePage(VIDEO_TO_VIDEO, self.log),
            LocalFilePage(AUDIO_TO_AUDIO, self.log),
        ]
        for page, tag in zip(self.pages, [
                "Playlist → MP3",
                "Playlist → Video",
                "Audio/Video → Audio",
                "Video → Video",
                "Audio → Audio",
        ]):
            self.tabs.addTab(page, tag)
        layout.addWidget(self.tabs, 1)

        layout.addWidget(self.log)

        note = QLabel(
            "Note: Use this app only for content you own or are authorized to "
            "download and convert. It does not bypass DRM, private-video "
            "controls, or other access restrictions. Follow YouTube's Terms "
            "of Service and copyright law.")
        note.setObjectName("note")
        note.setWordWrap(True)
        layout.addWidget(note)
        footer = QLabel("A Product by MEEM ONLINE ACADEMY")
        footer.setObjectName("footer")
        layout.addWidget(footer)

        self.setStyleSheet("""
            QMainWindow, QWidget { background: #FBFAF6; color: #092B4D; font-family: Segoe UI; font-size: 10pt; }
            QLabel#brand { font-size: 12pt; font-weight: 800; color: #B8860B; letter-spacing: 2px; }
            QLabel#title { font-size: 26pt; font-weight: 700; color: #092B4D; }
            QLabel#subtitle { color: #174875; font-size: 10.5pt; }
            QGroupBox { border: 1px solid #E8B84E; border-radius: 10px; margin-top: 9px; padding: 12px; font-weight: 600; }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; }
            QLineEdit, QTextEdit, QComboBox, QTableWidget { background: white; border: 1px solid #E8B84E; border-radius: 7px; padding: 6px; }
            QPushButton { background: #F7D889; border: 0; border-radius: 8px; padding: 10px 16px; font-weight: 600; }
            QPushButton#primary { background: #123E69; color: white; }
            QPushButton:disabled { color: #8a94a3; background: #eee9dc; }
            QProgressBar { background: #eee9dc; border: 0; border-radius: 6px; height: 14px; text-align: center; }
            QProgressBar::chunk { background: #E8B84E; border-radius: 6px; }
            QLabel#note { color: #174875; font-size: 9pt; }
            QLabel#footer { color: #092B4D; font-weight: 700; qproperty-alignment: AlignCenter; }
            QLabel#drop { background: white; border: 2px dashed #E8B84E; border-radius: 10px; padding: 14px; color: #174875; font-weight: 600; }
            QTabWidget::pane { border: 1px solid #E8B84E; border-radius: 10px; background: #FBFAF6; top: -1px; }
            QTabBar::tab { background: white; color: #174875; border: 1px solid #E8B84E;
                           border-bottom: 0; border-top-left-radius: 10px;
                           border-top-right-radius: 10px; padding: 9px 14px;
                           margin-right: 4px; font-weight: 700; }
            QTabBar::tab:selected { background: #123E69; color: white; border-color: #123E69; }
            QTabBar::tab:hover:!selected { background: #F7D889; }
        """)

    def closeEvent(self, event):
        for page in self.pages:
            worker = getattr(page, "worker", None)
            if worker and worker.isRunning():
                worker.cancel()
                worker.wait(3000)
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
