# Saraswati

A lightweight, cross-platform **local web e-book reader** powered by Python (FastAPI) and your browser.  
Designed for fast, mouse-free reading across **Windows**, **macOS**, **Linux**, and **Chromebook (Crostini)**—including huge scanned PDFs, Tibetan/CJK EPUBs, and Google Drive libraries.

---

## Features

- **5 E-Book Formats:** `TXT`, `PDF`, `EPUB`, `AZW3` (DRM-free), and `DjVu`
- **Zero-Scroll Pagination (EPUB, AZW3 & TXT):** Automatically splits chapters and text into screen-sized pages that adapt when you resize the window or change font size—no mouse or vertical scrolling required
- **Fast Large Imaged PDF Support (500+ MB):** Opens PDFs directly without copying the file, caps rendered resolution, streams compact JPEG pages, and keeps at most **1** open PDF in RAM
- **Google Drive & Local Folder Browser:** Browse Google Drive on Chromebook, Windows, and macOS one folder at a time without freezing or flooding your Library
- **Single Human-Readable `bookmarks.ini`:** Saves file paths, reading positions (page, screen-page, and exact `.txt` line number), and custom bookmarks on disk with zero RAM cache bloat
- **Themes & Multi-Script Typography:** Light, Sepia, and Dark themes with built-in font stacks for Tibetan, Traditional/Simplified Chinese, Japanese, and Latin scripts
- **Privacy First:** Runs 100% locally on `127.0.0.1:3188`—your books never leave your machine

---

## Requirements

- **Python 3.10+** (tested on Python 3.12 – 3.14)
- A modern web browser (Chrome, Edge, Safari, or Firefox)
- **Optional (only for `.djvu` files):** DjVuLibre CLI utilities (`ddjvu`, `djvused`)

---

## Cross-Platform Installation

### 1. Clone the repository
```bash
git clone https://github.com/TakegawaTakeshi/Saraswati.git
cd Saraswati
```

---

### Windows (10 / 11)

1. **Install Python dependencies** in PowerShell or Command Prompt:
   ```bat
   pip install -r requirements.txt
   ```
2. *(Optional, for `.djvu` files)* Download and install [DjVuLibre for Windows](https://djvu.sourceforge.net/). Saraswati automatically checks `C:\Program Files\DjVuLibre` and `PATH`.
3. *(Optional, for Google Drive)* Install **Google Drive for Desktop**—Saraswati automatically detects `<Drive>:\My Drive` in the **Folders** tab.
4. **Launch Saraswati:**
   - Double-click **`saraswati.bat`**, or run:
     ```bat
     saraswati.bat start --open
     ```
   - Other commands:
     ```bat
     saraswati.bat status
     saraswati.bat restart
     saraswati.bat stop
     saraswati.bat logs
     ```

---

### macOS (Apple Silicon & Intel)

1. **Install Python dependencies:**
   ```bash
   pip3 install -r requirements.txt
   ```
2. *(Optional, for `.djvu` files)* Install DjVuLibre via Homebrew:
   ```bash
   brew install djvulibre
   ```
3. *(Optional, for Google Drive)* Install **Google Drive for Desktop**—Saraswati automatically detects `~/Library/CloudStorage/GoogleDrive-*` (and iCloud Drive) in the **Folders** tab.
4. **Launch Saraswati:**
   ```bash
   chmod +x saraswati.sh
   ./saraswati.sh start --open
   ```

---

### Linux (Debian / Ubuntu / Fedora / Arch)

1. **Install DjVu CLI tools (optional, for `.djvu`):**
   - Debian / Ubuntu:
     ```bash
     sudo apt update && sudo apt install -y djvulibre-bin
     ```
   - Fedora:
     ```bash
     sudo dnf install -y djvulibre
     ```
   - Arch Linux:
     ```bash
     sudo pacman -S djvulibre
     ```
2. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
3. **Launch Saraswati:**
   ```bash
   chmod +x saraswati.sh
   ./saraswati.sh start --open
   ```

---

### Chromebook (ChromeOS + Linux / Crostini)

1. **Share Google Drive with Linux:**
   - Open the ChromeOS **Files** app → **Google Drive** → right-click **My Drive** (or your Books folder) → **Share with Linux**.
   - Your Drive is now accessible at `/mnt/chromeos/GoogleDrive/MyDrive`.
2. **Install dependencies** in the Chromebook Terminal:
   ```bash
   sudo apt update && sudo apt install -y djvulibre-bin
   pip install -r requirements.txt
   ```
3. **Launch Saraswati:**
   ```bash
   chmod +x saraswati.sh
   ./saraswati.sh start
   ```
4. Open **`http://localhost:3188`** in Chrome.
5. *(Recommended)* Pin as a native-style Chrome window:
   - Click **⋮ (Chrome Menu) → Cast, save, and share → Create shortcut…**
   - Name it **`Saraswati`**, check **Open as window**, and pin it to your Shelf.

---

## How to Use Saraswati

Open **`http://localhost:3188`** in your browser once the server is running.

### 1. Opening Books (Three Ways)
- **Folders tab (recommended for Google Drive & large PDFs):** Browse your drives, Google Drive, Downloads, or Books folder one level at a time and click any supported book to open it in place without copying.
- **📂 Open File button:** Opens your OS file picker to choose any `.txt`, `.pdf`, `.epub`, `.azw3`, or `.djvu` file (including USB drives or unshared folders).
- **Drag & Drop:** Drag any supported book file directly onto the reading area.

> **Tip for 500+ MB scanned PDFs on Chromebook:** Open them from the **Folders** tab (not **Open File**), and in ChromeOS **Files** right-click the PDF in Google Drive and turn on **Available offline** once so it opens in under a second.

### 2. Reading & Keyboard Navigation
Saraswati is built for comfortable reading with or without a mouse:

| Key / Control | Action |
| :--- | :--- |
| `→`, `Space`, `PageDown`, or **Next ▶** | Next page (auto-advances to next chapter/section in EPUB & TXT) |
| `←`, `Shift+Space`, `PageUp`, or **◀ Prev** | Previous page (lands on the last page of the previous chapter/section) |
| Page number box | Type a page/chapter number and press `Enter` to jump directly |
| **`+` / `−`** | Adjust font size (EPUB/TXT — auto re-paginates cleanly) or zoom (PDF/DjVu) |
| **Light / Sepia / Dark** | Switch reading theme (saved in browser) |
| **`☰`** | Toggle the sidebar for distraction-free reading |

### 3. Library & Removing Reading Logs
- The **Library** tab shows books you have opened (most recent first) along with local books in `uploads/`, `Downloads`, and `Books`.
- Browsing folders in the **Folders** tab does **not** clutter your Library—only books you actually open are recorded.
- Click **`✕`** next to any book in **Library** to remove it and clear its saved position:
  - Original files in **Google Drive**, **Downloads**, and **Books** are **never** deleted.
  - Uploaded copies in `uploads/` (**Opened Files**) are deleted to free disk space.

### 4. Bookmarks & `bookmarks.ini`
- While reading, click **`🔖 Bookmark`** in the toolbar, optionally enter a short note, and press `Enter`.
- Open the **Bookmarks** tab to view bookmarks across **All Books** or **Current Book Only**. Clicking any bookmark opens that book and jumps directly to the exact saved page, screen-page, or `.txt` line.
- All reading positions and bookmarks are stored in a single plain-text file **`bookmarks.ini`** in the Saraswati directory:

```ini
[book:2edc34c2522f5193]
title = ExampleBook
filename = ExampleBook.txt
ext = txt
source = Google Drive
kind = local
path = /mnt/chromeos/GoogleDrive/MyDrive/Readings/ExampleBook.txt
mode = text
page = 4
subpage = 2
line = 151
last_opened = 2026-12-25 08:10:00

[bookmark:a1b2c3d4e5f6]
book_id = 2edc34c2522f5193
title = ExampleBook
path = /mnt/chromeos/GoogleDrive/MyDrive/Readings/ExampleBook.txt
source = Google Drive
ext = txt
mode = text
page = 4
subpage = 2
line = 151
label = Key passage
created_at = 2026-12-25 08:12:00
```

### 5. Table of Contents
Open the **Contents** tab in the sidebar to jump directly to any chapter or section in EPUB, AZW3, PDF, and DjVu books.

---

## Launcher Options & Auto-Start on Boot

### Cross-Platform CLI (`saraswati.py`)
```bash
python saraswati.py start [--port 3188] [--open]   # Start in background
python saraswati.py stop                           # Stop background server
python saraswati.py restart [--port 3188]          # Restart background server
python saraswati.py status                         # Check if running
python saraswati.py logs                           # Show recent server logs
python saraswati.py run [--port 3188] [--open]     # Run in foreground
```

### Auto-Start on Boot

#### Linux / Chromebook (`systemd --user`)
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

#### macOS (`launchd`)
Save `~/Library/LaunchAgents/com.saraswati.reader.plist` (replace `/Users/YOU/Saraswati` and `/usr/local/bin/python3` with your paths):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.saraswati.reader</string>
  <key>WorkingDirectory</key><string>/Users/YOU/Saraswati</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/local/bin/python3</string>
    <string>-m</string>
    <string>uvicorn</string>
    <string>server:app</string>
    <string>--host</string><string>127.0.0.1</string>
    <string>--port</string><string>3188</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
</dict>
</plist>
```

Then enable it:
```bash
launchctl load -w ~/Library/LaunchAgents/com.saraswati.reader.plist
```

#### Windows (Startup Folder)
1. Press `Win + R`, type `shell:startup`, and press `Enter`.
2. Right-click inside the Startup folder → **New → Shortcut**.
3. Target: `C:\path\to\Saraswati\saraswati.bat start`

---

## Optional: Direct Google Drive API v3 Integration

If you prefer connecting directly to Google Drive via API instead of ChromeOS/Desktop folder mounts:

1. Install Google Drive dependencies:
   ```bash
   pip install -r requirements-gdrive.txt
   ```
2. In [Google Cloud Console](https://console.cloud.google.com/), enable **Google Drive API**, create an **OAuth Client ID (Desktop app)**, and save the downloaded JSON as `credentials.json` inside `Saraswati/`.
3. Authorize once:
   ```bash
   python gdrive.py
   ```
   *(Do not commit `credentials.json` or `token.json`—both are already listed in `.gitignore`.)*

---

## Project Structure

```text
Saraswati/
├── server.py               # FastAPI server, format engines, bookmarks.ini manager
├── static/
│   └── index.html          # Browser reader UI (zero-scroll pagination, themes, bookmarks)
├── saraswati.py            # Cross-platform Python launcher
├── saraswati.sh            # Linux / macOS / Chromebook wrapper
├── saraswati.bat           # Windows launcher
├── gdrive.py               # Optional Google Drive API v3 client
├── requirements.txt        # Core Python dependencies
├── requirements-gdrive.txt # Optional Google Drive API dependencies
├── .gitignore              # Excludes bookmarks.ini, uploads/, cache/, logs, secrets
└── LICENSE                 # MIT License
```

---

## Troubleshooting

- **DjVu fails to open:** Install DjVuLibre (`sudo apt install djvulibre-bin` on Debian/Ubuntu, `brew install djvulibre` on macOS, or DjVuLibre for Windows).
- **AZW3 fails to open:** Only DRM-free `.azw3` files are supported.
- **Port `3188` already in use:** Run `python saraswati.py stop` (or `systemctl --user stop saraswati.service`), or launch on another port with `--port 8000`.
- **Browser shows an old UI after an update:** Hard-refresh with `Ctrl+Shift+R` (`Cmd+Shift+R` on macOS).

---

## License

MIT — see [LICENSE](LICENSE).
