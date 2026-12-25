# Saraswati

A lightweight, cross-platform **local web e-book reader** built with Python (FastAPI) and a clean browser UI. Works on **Windows**, **macOS**, **Linux**, and **Chromebook (Crostini)**.

## Features
- **5 E-Book Formats:** `TXT`, `PDF`, `EPUB`, `AZW3` (DRM-free), and `DjVu`
- **Zero-Scroll Pagination for EPUB, AZW3 & TXT:** Automatically splits chapters/text to fit your screen with CSS multi-column pagination—ideal for mouse-free keyboard reading (`←` / `→` / `Space` / `PageUp` / `PageDown`)
- **Large Imaged PDF Support:** Opens PDFs directly without full copies, caps output dimensions, streams fast JPEG pages, and keeps at most 1 open PDF in RAM
- **Google Drive & Local Folder Browser:** Browse Google Drive on Chromebook (`/mnt/chromeos/GoogleDrive`), macOS (`~/Library/CloudStorage/GoogleDrive-*`), and Windows (Google Drive for Desktop drive letter), or use the **Open File** button / drag-and-drop
- **Single Human-Readable `bookmarks.ini`:** Saves file paths, reading positions (page, screen-page, and exact TXT line number), and custom bookmarks with zero RAM cache bloat
- **Themes & Typography:** Light, Sepia, and Dark themes with full Tibetan, CJK, and Latin font support

---

## Installation

Requires **Python 3.10+** (tested on Python 3.12–3.14).

### 1. Install Python dependencies
```bash
pip install -r requirements.txt
```

### 2. Install DjVu CLI tools (only needed for `.djvu` files)
- **Linux / Chromebook (Debian/Ubuntu):**
  ```bash
  sudo apt update && sudo apt install -y djvulibre-bin
  ```
- **macOS (Homebrew):**
  ```bash
  brew install djvulibre
  ```
- **Windows:**
  Download and install [DjVuLibre for Windows](https://djvu.sourceforge.net/) (Saraswati automatically searches `C:\Program Files\DjVuLibre` and `PATH`).

---

## Quick Start

### Windows
Double-click `saraswati.bat`, or run in PowerShell / Command Prompt:
```bat
saraswati.bat start --open
saraswati.bat status
saraswati.bat stop
```
Or run directly with Python:
```bat
python saraswati.py start --open
```

### macOS & Linux / Chromebook
```bash
chmod +x saraswati.sh
./saraswati.sh start --open
./saraswati.sh status
./saraswati.sh restart
./saraswati.sh stop
./saraswati.sh logs
```

Open **`http://localhost:3188`** in Chrome (or any modern browser).

---

## Auto-Start on Boot

### Linux / Chromebook (Crostini `systemd --user`)
```bash
mkdir -p ~/.config/systemd/user
cat <<EOF > ~/.config/systemd/user/saraswati.service
[Unit]
Description=Saraswati Local Web Book Reader
After=network.target

[Service]
Type=simple
WorkingDirectory=$HOME/Saraswati
Environment="PATH=$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"
ExecStart=$(command -v python3) -m uvicorn server:app --host 127.0.0.1 --port 3188
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now saraswati.service
loginctl enable-linger "$USER" 2>/dev/null || true
```

### macOS (`launchd`)
Create `~/Library/LaunchAgents/com.saraswati.reader.plist` pointing `ProgramArguments` to `python3 -m uvicorn server:app --host 127.0.0.1 --port 3188` with `WorkingDirectory` set to your `Saraswati` folder, then run:
```bash
launchctl load -w ~/Library/LaunchAgents/com.saraswati.reader.plist
```

### Windows (Startup Folder)
Press `Win + R`, run `shell:startup`, and create a shortcut to `saraswati.bat` with arguments `start`.

---

## Google Drive Access
- **Chromebook:** Right-click **Google Drive → My Drive** in the ChromeOS Files app → **Share with Linux**, then browse it via the **Folders** tab.
- **Windows / macOS:** Install **Google Drive for Desktop**; Saraswati detects it automatically in the **Folders** tab.
- **Optional Google Drive API v3:** Install `pip install -r requirements-gdrive.txt`, save your OAuth Desktop `credentials.json` in the project directory, and run `python gdrive.py` once to authorize.

---

## Keyboard Shortcuts
- `→` / `Space` / `PageDown` — Next page
- `←` / `Shift+Space` / `PageUp` — Previous page

---

## License
MIT
