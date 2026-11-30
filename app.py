import sys
from pathlib import Path

import rawpy
from PIL import Image
from PySide6.QtCore import QObject, QThread, Signal, Qt
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFileDialog, QListWidget, QProgressBar, QMessageBox,
    QFrame, QSpinBox, QFormLayout
)

# Common RAW extensions handled by LibRaw/rawpy. The file picker also allows
# selecting any file, so unusual extensions can still be tested.
SUPPORTED = {
    ".3fr", ".ari", ".arw", ".bay", ".cap", ".cr2", ".cr3", ".crw",
    ".dcs", ".dcr", ".dng", ".drf", ".eip", ".erf", ".fff", ".gpr",
    ".iiq", ".k25", ".kdc", ".mdc", ".mef", ".mos", ".mrw", ".nef",
    ".nrw", ".obm", ".orf", ".pef", ".ptx", ".pxn", ".raf", ".raw",
    ".rwl", ".rw2", ".rwz", ".sr2", ".srf", ".srw", ".sti", ".x3f"
}


class ConverterWorker(QObject):
    progress = Signal(int, int, str)
    finished = Signal(list, list)

    def __init__(self, files, quality, max_width, max_height):
        super().__init__()
        self.files = files
        self.quality = quality
        self.max_width = max_width
        self.max_height = max_height

    def run(self):
        successes, failures = [], []
        total = len(self.files)

        for index, raw_path in enumerate(self.files, 1):
            try:
                raw_path = Path(raw_path)
                out_dir = raw_path.parent / "Converted"
                out_dir.mkdir(exist_ok=True)
                out_path = out_dir / (raw_path.stem + ".jpg")

                # Never overwrite an existing JPEG.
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

                # Resize proportionally to fit inside the chosen dimensions.
                # A value of 0 means no limit on that dimension.
                if self.max_width or self.max_height:
                    width_limit = self.max_width or image.width
                    height_limit = self.max_height or image.height
                    image.thumbnail(
                        (width_limit, height_limit),
                        Image.Resampling.LANCZOS
                    )

                image.save(
                    out_path,
                    format="JPEG",
                    quality=self.quality,
                    subsampling=0,
                    optimize=True,
                    progressive=True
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
        self.setMinimumSize(660, 650)
        self.files = []
        self.thread = None
        self.worker = None

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(34, 28, 34, 26)
        layout.setSpacing(13)

        title = QLabel("RAW Converter")
        title.setObjectName("title")
        subtitle = QLabel("Convert camera RAW photographs into high-quality JPEGs.")
        subtitle.setObjectName("muted")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        self.drop = QFrame()
        self.drop.setObjectName("drop")
        drop_layout = QVBoxLayout(self.drop)
        drop_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_label = QLabel("Drop RAW photographs here")
        drop_label.setObjectName("dropTitle")
        hint = QLabel("Canon · Sony · Nikon · Fujifilm · Panasonic · Olympus · and more")
        hint.setObjectName("muted")
        self.browse = QPushButton("Browse files")
        self.browse.clicked.connect(self.browse_files)
        drop_layout.addWidget(drop_label, alignment=Qt.AlignmentFlag.AlignCenter)
        drop_layout.addWidget(hint, alignment=Qt.AlignmentFlag.AlignCenter)
        drop_layout.addWidget(self.browse, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.drop)

        self.list = QListWidget()
        self.list.setMinimumHeight(125)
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

        settings_title = QLabel("Output settings")
        settings_title.setObjectName("section")
        layout.addWidget(settings_title)

        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)

        self.quality = QSpinBox()
        self.quality.setRange(60, 100)
        self.quality.setValue(100)
        self.quality.setSuffix(" / 100")
        form.addRow("JPEG quality", self.quality)

        dimensions = QHBoxLayout()
        self.width_box = QSpinBox()
        self.width_box.setRange(0, 50000)
        self.width_box.setSpecialValueText("Original")
        self.width_box.setValue(0)
        self.width_box.setSuffix(" px")
        self.height_box = QSpinBox()
        self.height_box.setRange(0, 50000)
        self.height_box.setSpecialValueText("Original")
        self.height_box.setValue(0)
        self.height_box.setSuffix(" px")
        dimensions.addWidget(QLabel("Width"))
        dimensions.addWidget(self.width_box)
        dimensions.addSpacing(12)
        dimensions.addWidget(QLabel("Height"))
        dimensions.addWidget(self.height_box)
        form.addRow("Maximum dimensions", dimensions)
        layout.addLayout(form)

        note = QLabel(
            "Dimensions preserve the original aspect ratio. Set both to Original "
            "to keep full resolution. JPEGs are saved in a Converted folder beside "
            "each source file; originals are never changed."
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.progress = QProgressBar()
        self.progress.setValue(0)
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
            QLabel#section { font-size: 12pt; font-weight: 600; margin-top: 3px; }
            QLabel#muted { color: #777772; font-size: 9pt; }
            QFrame#drop { background: #ffffff; border: 1px dashed #c9c9c2; border-radius: 12px; min-height: 135px; }
            QLabel#dropTitle { font-size: 13pt; font-weight: 600; }
            QListWidget { background: #ffffff; border: 1px solid #e2e2dc; border-radius: 9px; padding: 7px; }
            QSpinBox { background: white; border: 1px solid #d8d8d1; border-radius: 6px; padding: 5px; min-width: 90px; }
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
            # Accept any file extension: LibRaw can recognise some RAW variants
            # whose extensions are not in our common-format list.
            if p.is_file():
                if str(p) not in self.files:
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
            self, "Select camera RAW photographs", "",
            "Common RAW files (*.3fr *.ari *.arw *.bay *.cap *.cr2 *.cr3 *.crw "
            "*.dcs *.dcr *.dng *.drf *.eip *.erf *.fff *.gpr *.iiq *.k25 *.kdc "
            "*.mdc *.mef *.mos *.mrw *.nef *.nrw *.orf *.pef *.ptx *.pxn *.raf "
            "*.raw *.rwl *.rw2 *.rwz *.sr2 *.srf *.srw *.sti *.x3f);;All files (*.*)"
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
        self.worker = ConverterWorker(
            list(self.files),
            self.quality.value(),
            self.width_box.value(),
            self.height_box.value()
        )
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
            message += "\n\nSaved in Converted folder(s)."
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
