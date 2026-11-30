# RAW Converter

A minimal Windows desktop application for batch-converting Canon CR2 and Sony ARW RAW files into high-quality JPEGs.

## Features
- Drag-and-drop or multi-file selection
- Batch conversion
- JPEG quality 100, 4:4:4 chroma (no chroma subsampling)
- Original pixel dimensions retained
- Camera white balance, sRGB output
- Originals are never modified
- Writes into a `Converted` folder beside each source file

## Run from source (Windows)
1. Install Python 3.11 (64-bit).
2. Open Command Prompt in this folder.
3. Run `py -m pip install -r requirements.txt`
4. Run `py app.py`

## Build a Windows executable
Run `py -m pip install -r requirements.txt pyinstaller`, then:
`py -m PyInstaller --noconfirm --clean --windowed --name RAW-Converter --collect-all rawpy --collect-all PySide6 app.py`

The executable will be in `dist/RAW-Converter/RAW-Converter.exe`.

## Notes on image quality
JPEG is inherently lossy. This app uses quality 100 and disables chroma subsampling, but it cannot make JPEG mathematically lossless. The RAW development stage uses camera white balance and sRGB output. Rendering can differ from Canon Digital Photo Professional or Sony Imaging Edge because those manufacturers use proprietary rendering pipelines. Embedded camera picture styles and all EXIF metadata are not guaranteed to be retained in this initial version.
