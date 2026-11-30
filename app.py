import sys
from pathlib import Path

import rawpy
from PIL import Image
from PySide6.QtCore import QObject, QThread, Signal, Qt
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFileDialog, QListWidget, QProgressBar, QMessageBox,
    QFrame
)

SUPPORTED = {".cr2", ".arw"}

class ConverterWorker(QObject):
    progress = Signal(int, int, str)
    finished = Signal(list, list)

    def __init__(self, files):
        super().__init__()
        self.files = files

    def run(self):
        successes, failures = [], []
        total = len(self.files)
        for index, raw_path in enumerate(self.files, 1):
            try:
                raw_path = Path(raw_path)
                out_dir = raw_path.parent / "Converted"
                out_dir.mkdir(exist_ok=True)
                out_path = out_dir / (raw_path.stem + ".jpg")
                # Avoid overwriting an existing JPEG.
                if out_path.exists():
                    n = 1
                    while (out_dir / f"{raw_path.stem}_{n}.jpg").exists():
                        n += 1
                    out_path = out_dir / f"{raw_path.stem}_{n}.jpg"

                with rawpy.imread(str(raw_path)) as raw:
                    rgb = raw.postprocess(
                        use_camera_wb=True,
                        no_auto_bright=True,
                        output_color=rawpy.ColorSpace.sRGB,
                        output_bps=8,
                        gamma=(2.222, 4.5),
                        user_flip=0
                    )
                image = Image.fromarray(rgb, mode="RGB")
                image.save(
                    out_path,
                    format="JPEG",
                    quality=100,
                    subsampling=0,
                    optimize=False,
                    progressive=False
                )
                successes.append(str(out_path))
            except Exception as exc:
                failures.append((str(raw_path), str(exc)))
            self.progress.emit(index, total, Path(raw_path).name)
        self.finished.emit(successes, failures)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RAW Converter")
        self.setMinimumSize(620, 560)
        self.files = []
        self.thread = None
        self.worker = None

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(34, 30, 34, 28)
        layout.setSpacing(16)

        title = QLabel("RAW Converter")
        title.setObjectName("title")
        subtitle = QLabel("Convert CR2 and ARW photographs to maximum-quality JPEG.")
        subtitle.setObjectName("muted")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        self.drop = QFrame()
        self.drop.setObjectName("drop")
        drop_layout = QVBoxLayout(self.drop)
        drop_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_label = QLabel("Drop RAW photographs here")
        drop_label.setObjectName("dropTitle")
        hint = QLabel("CR2  ·  ARW  ·  Batch selection supported")
        hint.setObjectName("muted")
        self.browse = QPushButton("Browse files")
        self.browse.clicked.connect(self.browse_files)
        drop_layout.addWidget(drop_label, alignment=Qt.AlignmentFlag.AlignCenter)
        drop_layout.addWidget(hint, alignment=Qt.AlignmentFlag.AlignCenter)
        drop_layout.addWidget(self.browse, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.drop)

        self.list = QListWidget()
        self.list.setMinimumHeight(150)
        layout.addWidget(self.list)

        row = QHBoxLayout()
        self.count = QLabel("0 files selected")
        self.count.setObjectName("muted")
        self.clear = QPushButton("Clear")
        self.clear.clicked.connect(self.clear_files)
        row.addWidget(self.count)
        row.addStretch()
        row.addWidget(self.clear)
        layout.addLayout(row)

        info = QLabel("Output: JPEG · Quality 100 · Original dimensions · sRGB")
        info.setObjectName("muted")
        layout.addWidget(info)
        note = QLabel("A Converted folder will be created beside each source file. Originals are never changed.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.progress.setTextVisible(True)
        layout.addWidget(self.progress)

        self.status = QLabel("Ready")
        self.status.setObjectName("muted")
        layout.addWidget(self.status)

        self.convert = QPushButton("Convert")
        self.convert.setObjectName("primary")
        self.convert.setMinimumHeight(46)
        self.convert.clicked.connect(self.start_conversion)
        layout.addWidget(self.convert)

        self.setAcceptDrops(True)
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #f7f7f5; color: #20201e; font-family: 'Segoe UI'; font-size: 10pt; }
            QLabel#title { font-size: 25pt; font-weight: 600; }
            QLabel#muted { color: #777772; font-size: 9pt; }
            QFrame#drop { background: #ffffff; border: 1px dashed #c9c9c2; border-radius: 12px; min-height: 150px; }
            QLabel#dropTitle { font-size: 13pt; font-weight: 600; }
            QListWidget { background: #ffffff; border: 1px solid #e2e2dc; border-radius: 9px; padding: 7px; }
            QPushButton { background: #ffffff; border: 1px solid #d8d8d1; border-radius: 8px; padding: 9px 15px; }
            QPushButton:hover { background: #eeeeea; }
            QPushButton#primary { background: #20201e; color: white; border: none; font-weight: 600; }
            QPushButton#primary:hover { background: #3b3b37; }
            QProgressBar { border: none; background: #e7e7e1; border-radius: 5px; height: 10px; text-align: center; }
            QProgressBar::chunk { background: #55554f; border-radius: 5px; }
        """)

    def add_files(self, paths):
        for item in paths:
            p = Path(item)
            if p.is_file() and p.suffix.lower() in SUPPORTED and str(p) not in self.files:
                self.files.append(str(p))
        self.refresh_list()

    def refresh_list(self):
        self.list.clear()
        for p in self.files:
            self.list.addItem(Path(p).name)
        self.count.setText(f"{len(self.files)} file{'s' if len(self.files) != 1 else ''} selected")
        self.convert.setEnabled(bool(self.files))

    def browse_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select RAW photographs", "",
            "RAW photographs (*.cr2 *.CR2 *.arw *.ARW)"
        )
        self.add_files(paths)

    def clear_files(self):
        self.files = []
        self.refresh_list()
        self.progress.setValue(0)
        self.status.setText("Ready")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.add_files([u.toLocalFile() for u in event.mimeData().urls()])

    def start_conversion(self):
        if not self.files:
            return
        self.convert.setEnabled(False)
        self.browse.setEnabled(False)
        self.clear.setEnabled(False)
        self.progress.setMaximum(len(self.files))
        self.progress.setValue(0)
        self.status.setText("Converting...")
        self.thread = QThread()
        self.worker = ConverterWorker(list(self.files))
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.finished.connect(self.on_finished)
        self.worker.finished.connect(self.thread.quit)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    def on_progress(self, current, total, name):
        self.progress.setValue(current)
        self.status.setText(f"Processing {current} of {total}: {name}")

    def on_finished(self, successes, failures):
        self.convert.setEnabled(True)
        self.browse.setEnabled(True)
        self.clear.setEnabled(True)
        self.status.setText(f"Finished: {len(successes)} converted, {len(failures)} failed")
        message = f"Successfully converted {len(successes)} photograph(s)."
        if successes:
            message += f"\n\nSaved in Converted folder(s)."
        if failures:
            message += "\n\nSome files could not be converted:\n"
            message += "\n".join(f"{Path(p).name}: {e}" for p, e in failures[:5])
            if len(failures) > 5:
                message += f"\n…and {len(failures)-5} more."
        QMessageBox.information(self, "Conversion complete", message)
        self.worker = None
        self.thread = None


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
