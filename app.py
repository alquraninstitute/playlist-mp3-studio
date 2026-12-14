"""Playlist MP3 Studio — save an authorized playlist as MP3 audio or MP4 video.

Use only for videos you own or have explicit permission to download and
convert. This app does not bypass DRM, private-video controls, or any other
access restriction.
"""

import os
import sqlite3
import sys
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar,
    QPushButton, QRadioButton, QTableWidget, QTableWidgetItem, QTextEdit,
    QVBoxLayout, QWidget,
)

from modes import (
    AUDIO_QUALITIES, COMPLETION_POSTPROCESSOR, MODE_AUDIO, MODE_VIDEO,
    VIDEO_QUALITIES, build_ydl_options,
)

APP_NAME = "Playlist MP3 Studio"
APP_VERSION = "1.1.0"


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

            bundle_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
            options = build_ydl_options(
                self.mode, self.folder, self.quality, bundle_dir)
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


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.resize(820, 790)
        self.worker = None
        self.info_worker = None
        self.total_items = 0
        self.mode = MODE_AUDIO
        self.folder_custom = False
        self.output_folder = self.default_folder(MODE_AUDIO)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(12)

        title = QLabel("Playlist MP3 Studio")
        title.setObjectName("title")
        subtitle = QLabel(
            "MEEM ONLINE ACADEMY  •  Learn • Create • Innovate\n"
            "Save an authorized playlist as separate, numbered MP3 audio "
            "files or MP4 video files.")
        subtitle.setObjectName("subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        mode_group = QGroupBox("Step 1 — What do you want to save?")
        mode_layout = QHBoxLayout(mode_group)
        self.audio_mode_button = QRadioButton(
            "AUDIO\nSeparate MP3 file for every video")
        self.video_mode_button = QRadioButton(
            "VIDEO\nSeparate MP4 file for every video")
        for button in (self.audio_mode_button, self.video_mode_button):
            button.setObjectName("modeCard")
        self.audio_mode_button.setChecked(True)
        self.mode_buttons = QButtonGroup(self)
        self.mode_buttons.addButton(self.audio_mode_button)
        self.mode_buttons.addButton(self.video_mode_button)
        self.audio_mode_button.toggled.connect(
            lambda checked: checked and self.set_mode(MODE_AUDIO))
        self.video_mode_button.toggled.connect(
            lambda checked: checked and self.set_mode(MODE_VIDEO))
        mode_layout.addWidget(self.audio_mode_button, 1)
        mode_layout.addWidget(self.video_mode_button, 1)
        layout.addWidget(mode_group)

        url_group = QGroupBox("Step 2 — YouTube playlist")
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
        self.table.setColumnWidth(1, 480)
        self.table.setColumnWidth(2, 70)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.table, 1)

        folder_group = QGroupBox("Step 3 — Save location")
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
        self.quality_label = QLabel("MP3 quality:")
        options.addWidget(self.quality_label)
        self.audio_quality = QComboBox()
        self.audio_quality.addItems([f"{q} kbps" for q in AUDIO_QUALITIES])
        self.audio_quality.setCurrentText("192 kbps")
        options.addWidget(self.audio_quality)
        self.video_quality = QComboBox()
        self.video_quality.addItems(list(VIDEO_QUALITIES))
        self.video_quality.setCurrentText("720p")
        self.video_quality.setVisible(False)
        options.addWidget(self.video_quality)
        options.addStretch()
        layout.addLayout(options)

        self.authorized = QCheckBox(
            "I own these videos or have permission to download them.")
        layout.addWidget(self.authorized)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)
        self.status_label = QLabel("Ready")
        layout.addWidget(self.status_label)

        buttons = QHBoxLayout()
        self.start_button = QPushButton("Start audio conversion")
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

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Activity details will appear here.")
        self.log.setMaximumHeight(90)
        layout.addWidget(self.log)

        note = QLabel(
            "Note: Use this app only for content you own or are authorized to "
            "download. It does not bypass DRM, private-video controls, or other "
            "access restrictions. Follow YouTube's Terms of Service and copyright law.")
        note.setObjectName("note")
        note.setWordWrap(True)
        layout.addWidget(note)
        footer = QLabel("A Product by MEEM ONLINE ACADEMY")
        footer.setObjectName("footer")
        layout.addWidget(footer)

        self.setStyleSheet("""
            QMainWindow, QWidget { background: #FBFAF6; color: #092B4D; font-family: Segoe UI; font-size: 10pt; }
            QLabel#title { font-size: 25pt; font-weight: 700; color: #092B4D; }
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
            QRadioButton#modeCard { background: white; border: 2px solid #E8B84E; border-radius: 10px; padding: 12px; font-weight: 700; color: #174875; }
            QRadioButton#modeCard:checked { background: #123E69; color: white; border-color: #123E69; }
            QRadioButton#modeCard::indicator { width: 18px; height: 18px; }
        """)

    # ---------- mode ----------
    @staticmethod
    def default_folder(mode):
        base = "Music" if mode == MODE_AUDIO else "Videos"
        return str(Path.home() / base / "Playlist MP3 Studio")

    def set_mode(self, mode):
        self.mode = mode
        is_audio = mode == MODE_AUDIO
        self.quality_label.setText(
            "MP3 quality:" if is_audio else "Video quality:")
        self.audio_quality.setVisible(is_audio)
        self.video_quality.setVisible(not is_audio)
        self.start_button.setText(
            "Start audio conversion" if is_audio else "Start video download")
        if not self.folder_custom:
            self.output_folder = self.default_folder(mode)
            self.folder_label.setText(self.output_folder)
        self.status_label.setText(
            "Audio mode: every video becomes a separate MP3 file."
            if is_audio else
            "Video mode: every video becomes a separate MP4 file.")

    # ---------- helpers ----------
    def valid_url(self):
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, APP_NAME, "Please paste a playlist URL.")
            return None
        if not (url.startswith("https://") or url.startswith("http://")):
            QMessageBox.warning(self, APP_NAME, "Please enter a valid http or https URL.")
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
        QMessageBox.critical(self, APP_NAME, "Could not read playlist:\n" + message)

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
        quality = (self.audio_quality.currentText().split()[0]
                   if self.mode == MODE_AUDIO
                   else self.video_quality.currentText())
        self.progress_bar.setValue(0)
        self.log.append(
            f"Starting playlist processing ({self.mode} mode, {quality})...")
        self.start_button.setEnabled(False)
        self.audio_mode_button.setEnabled(False)
        self.video_mode_button.setEnabled(False)
        self.audio_quality.setEnabled(False)
        self.video_quality.setEnabled(False)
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
        self.audio_mode_button.setEnabled(True)
        self.video_mode_button.setEnabled(True)
        self.audio_quality.setEnabled(True)
        self.video_quality.setEnabled(True)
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

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(3000)
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
