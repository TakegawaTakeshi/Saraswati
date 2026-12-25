#!/usr/bin/env python3
"""Saraswati — Cross-Platform Local Web Book Reader (Windows, macOS, Linux & Chromebook).

Supports TXT, PDF, EPUB, AZW3, DjVu, local folders, and Google Drive.
"""

from __future__ import annotations

import configparser
import gc
import hashlib
import io
import mimetypes
import os
import posixpath
import re
import shutil
import string
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
import zipfile
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from typing import Any

import mobi
import pymupdf
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from PIL import Image
from pydantic import BaseModel

try:
    import gdrive
except ImportError:
    gdrive = None  # Optional Google Drive API helper

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
CACHE_DIR = BASE_DIR / "cache"
UPLOADS_DIR = BASE_DIR / "uploads"
BOOKMARKS_INI = BASE_DIR / "bookmarks.ini"
CACHE_DIR.mkdir(exist_ok=True)
UPLOADS_DIR.mkdir(exist_ok=True)

SUPPORTED_EXTS = {".txt", ".pdf", ".epub", ".azw3", ".djvu"}
TXT_MAX_CHARS = 8000
TXT_MAX_LINES = 150


def _detect_windows_drives() -> list[Path]:
    drives: list[Path] = []
    if not IS_WINDOWS:
        return drives
    for letter in string.ascii_uppercase:
        root = Path(f"{letter}:\\")
        try:
            if root.exists():
                drives.append(root)
        except OSError:
            continue
    return drives


def _build_platform_paths() -> tuple[
    list[tuple[str, Path, int]],
    list[Path],
    list[tuple[str, Path]],
]:
    home = Path.home()
    fast_roots: list[tuple[str, Path, int]] = [("Opened Files", UPLOADS_DIR, 2)]
    allowed_roots: list[Path] = [home.resolve()]
    shortcuts: list[tuple[str, Path]] = []

    if IS_WINDOWS:
        drives = _detect_windows_drives()
        allowed_roots.extend(d.resolve() for d in drives)

        # Google Drive for Desktop on Windows (virtual drive letter or home folder)
        for d in drives:
            my_drive = d / "My Drive"
            try:
                if my_drive.is_dir():
                    shortcuts.append((f"Google Drive ({d.drive})", my_drive))
            except OSError:
                pass
        if (home / "Google Drive").is_dir():
            shortcuts.append(("Google Drive", home / "Google Drive"))

        for label, p in [
            ("Downloads", home / "Downloads"),
            ("Documents", home / "Documents"),
            ("Books", home / "Books"),
            ("Desktop", home / "Desktop"),
            ("Opened Files", UPLOADS_DIR),
        ]:
            if p.is_dir():
                shortcuts.append((label, p))
        for d in drives:
            shortcuts.append((f"Drive ({d.drive})", d))

        if (home / "Books").is_dir():
            fast_roots.append(("Books", home / "Books", 3))
        if (home / "Downloads").is_dir():
            fast_roots.append(("Downloads", home / "Downloads", 2))

    elif IS_MACOS:
        volumes = Path("/Volumes")
        if volumes.exists():
            allowed_roots.append(volumes.resolve())

        # Google Drive for Desktop on macOS (~/Library/CloudStorage/GoogleDrive-*)
        cloud_dir = home / "Library" / "CloudStorage"
        if cloud_dir.is_dir():
            for child in sorted(cloud_dir.iterdir()):
                if child.is_dir() and child.name.startswith("GoogleDrive"):
                    my_drive = child / "My Drive"
                    target = my_drive if my_drive.is_dir() else child
                    shortcuts.append((f"Google Drive ({child.name})", target))
        if (volumes / "GoogleDrive" / "My Drive").is_dir():
            shortcuts.append(("Google Drive", volumes / "GoogleDrive" / "My Drive"))

        icloud = home / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
        if icloud.is_dir():
            shortcuts.append(("iCloud Drive", icloud))

        for label, p in [
            ("Downloads", home / "Downloads"),
            ("Documents", home / "Documents"),
            ("Books", home / "Books"),
            ("Desktop", home / "Desktop"),
            ("External Volumes", volumes),
            ("Opened Files", UPLOADS_DIR),
        ]:
            if p.is_dir():
                shortcuts.append((label, p))

        if (home / "Books").is_dir():
            fast_roots.append(("Books", home / "Books", 3))
        if (home / "Downloads").is_dir():
            fast_roots.append(("Downloads", home / "Downloads", 2))

    else:
        # Linux & Chromebook (Crostini)
        for extra in (Path("/mnt/chromeos"), Path("/mnt"), Path("/media")):
            if extra.exists():
                allowed_roots.append(extra.resolve())

        for label, p in [
            ("Google Drive (My Drive)", Path("/mnt/chromeos/GoogleDrive/MyDrive")),
            ("Google Drive (All)", Path("/mnt/chromeos/GoogleDrive")),
            ("ChromeOS Downloads", Path("/mnt/chromeos/MyFiles/Downloads")),
            ("ChromeOS My Files", Path("/mnt/chromeos/MyFiles")),
            ("Downloads", home / "Downloads"),
            ("Documents", home / "Documents"),
            ("Linux ~/books", home / "books"),
            ("Books", home / "Books"),
            ("Opened Files", UPLOADS_DIR),
        ]:
            if p.is_dir():
                shortcuts.append((label, p))

        for label, p, depth in [
            ("Linux ~/books", home / "books", 3),
            ("Books", home / "Books", 3),
            ("ChromeOS Downloads", Path("/mnt/chromeos/MyFiles/Downloads"), 2),
            ("Downloads", home / "Downloads", 2),
        ]:
            if p.is_dir():
                fast_roots.append((label, p, depth))

    # Deduplicate shortcuts while preserving order
    dedup_shortcuts: list[tuple[str, Path]] = []
    seen_paths: set[str] = set()
    for label, p in shortcuts:
        try:
            key = str(p.resolve())
        except OSError:
            continue
        if key not in seen_paths:
            seen_paths.add(key)
            dedup_shortcuts.append((label, p))

    return fast_roots, allowed_roots, dedup_shortcuts


FAST_LIBRARY_ROOTS, ALLOWED_BROWSE_ROOTS, BROWSE_SHORTCUTS = _build_platform_paths()

EXTRA_MIME_TYPES = {
    ".xhtml": "text/html; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
}

EPUB_THEMES = {
    "light": ("#ffffff", "#111827", "#2563eb"),
    "sepia": ("#f7f0e2", "#3b2f2f", "#9a5b13"),
    "dark": ("#1a1b1f", "#e5e7eb", "#60a5fa"),
}

app = FastAPI(title="Saraswati")

_ini_lock = threading.Lock()
_browse_lock = threading.Lock()
_convert_lock = threading.Lock()
_doc_cache_lock = threading.Lock()
_epub_cache_lock = threading.Lock()

CURRENT_BROWSE_FILES: dict[str, dict[str, Any]] = {}
MUPDF_CACHE: OrderedDict[str, tuple[pymupdf.Document, threading.Lock]] = OrderedDict()
EPUB_META_CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()


class ProgressPayload(BaseModel):
    page: int
    subpage: int = 0
    line: int | None = None


class OpenLocalPayload(BaseModel):
    path: str


class BookmarkPayload(BaseModel):
    book_id: str
    page: int
    subpage: int = 0
    line: int | None = None
    label: str = ""
    mode: str = "pages"


def _make_id(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _is_allowed_path(p: Path) -> bool:
    try:
        resolved = p.resolve()
    except OSError:
        return False
    return any(resolved == root or root in resolved.parents for root in ALLOWED_BROWSE_ROOTS)


def _source_label_for_path(p: Path) -> str:
    s = str(p.resolve())
    low = s.lower()
    if "googledrive" in low or "google drive" in low or "\\my drive" in low or "/my drive" in low:
        return "Google Drive"
    if "com~apple~clouddocs" in low:
        return "iCloud Drive"
    try:
        if UPLOADS_DIR.resolve() in p.resolve().parents:
            return "Opened Files"
    except OSError:
        pass
    return "Local Folder"


def _book_entry_from_path(path: Path, source: str) -> dict[str, Any]:
    full_path = path.resolve()
    return {
        "id": _make_id(f"local:{full_path}"),
        "title": full_path.stem,
        "filename": full_path.name,
        "ext": full_path.suffix.lower().lstrip("."),
        "source": source,
        "kind": "local",
        "path": str(full_path),
    }


def _find_djvu_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found

    candidates: list[Path] = []
    if IS_WINDOWS:
        exe = f"{name}.exe"
        for env_var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = os.environ.get(env_var)
            if base:
                candidates.append(Path(base) / "DjVuLibre" / exe)
    elif IS_MACOS:
        candidates.extend([Path("/opt/homebrew/bin") / name, Path("/usr/local/bin") / name])

    for c in candidates:
        if c.is_file():
            return str(c)

    if IS_WINDOWS:
        hint = "Install DjVuLibre for Windows (https://djvu.sourceforge.net/) and add it to PATH."
    elif IS_MACOS:
        hint = "Install with Homebrew: brew install djvulibre"
    else:
        hint = "Install on Linux: sudo apt install djvulibre-bin"
    raise RuntimeError(f"DjVu tool '{name}' not found. {hint}")


def _subprocess_kwargs() -> dict[str, Any]:
    kwargs: dict[str, Any] = {}
    if IS_WINDOWS:
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return kwargs


# --- Single INI store (bookmarks.ini) — zero memory cache ---

def _read_ini() -> configparser.ConfigParser:
    cp = configparser.ConfigParser(interpolation=None)
    if BOOKMARKS_INI.exists():
        try:
            cp.read(BOOKMARKS_INI, encoding="utf-8")
        except Exception:
            pass
    return cp


def _write_ini(cp: configparser.ConfigParser) -> None:
    tmp = BOOKMARKS_INI.with_suffix(".ini.part")
    with tmp.open("w", encoding="utf-8") as fh:
        cp.write(fh)
    tmp.replace(BOOKMARKS_INI)


def _book_section(book_id: str) -> str:
    return f"book:{book_id}"


def _bookmark_section(bm_id: str) -> str:
    return f"bookmark:{bm_id}"


def _get_hidden_ids(cp: configparser.ConfigParser) -> set[str]:
    if not cp.has_section("hidden"):
        return set()
    return set(cp["hidden"].keys())


def _unhide_in_cp(cp: configparser.ConfigParser, book_id: str) -> None:
    if cp.has_section("hidden") and cp.has_option("hidden", book_id):
        cp.remove_option("hidden", book_id)


def _save_book_state(
    book: dict[str, Any],
    mode: str | None = None,
    page_idx: int | None = None,
    subpage_idx: int | None = None,
    line_num: int | None = None,
) -> None:
    sec = _book_section(book["id"])
    with _ini_lock:
        cp = _read_ini()
        _unhide_in_cp(cp, book["id"])
        if not cp.has_section(sec):
            cp.add_section(sec)
        cp[sec]["title"] = book["title"]
        cp[sec]["filename"] = book["filename"]
        cp[sec]["ext"] = book["ext"]
        cp[sec]["source"] = book.get("source", "")
        cp[sec]["kind"] = book.get("kind", "local")
        if book.get("path"):
            cp[sec]["path"] = book["path"]
        if book.get("drive_id"):
            cp[sec]["drive_id"] = book["drive_id"]
        if mode:
            cp[sec]["mode"] = mode
        if page_idx is not None:
            cp[sec]["page"] = str(max(0, page_idx) + 1)
        elif "page" not in cp[sec]:
            cp[sec]["page"] = "1"
        if subpage_idx is not None:
            cp[sec]["subpage"] = str(max(0, subpage_idx) + 1)
        elif "subpage" not in cp[sec]:
            cp[sec]["subpage"] = "1"
        if line_num is not None:
            cp[sec]["line"] = str(max(0, line_num))
        elif "line" not in cp[sec]:
            cp[sec]["line"] = "1" if book["ext"] == "txt" else "0"
        cp[sec]["last_opened"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _write_ini(cp)


def _get_saved_location(book_id: str) -> tuple[int, int, int]:
    with _ini_lock:
        cp = _read_ini()
    sec = _book_section(book_id)
    if not cp.has_section(sec):
        return 0, 0, 0
    try:
        p = max(0, int(cp[sec].get("page", "1")) - 1)
    except ValueError:
        p = 0
    try:
        sp = max(0, int(cp[sec].get("subpage", "1")) - 1)
    except ValueError:
        sp = 0
    try:
        ln = max(0, int(cp[sec].get("line", "0")))
    except ValueError:
        ln = 0
    return p, sp, ln


def _entry_from_ini_section(book_id: str, sec_data: configparser.SectionProxy) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": book_id,
        "title": sec_data.get("title", ""),
        "filename": sec_data.get("filename", ""),
        "ext": sec_data.get("ext", ""),
        "source": sec_data.get("source", ""),
        "kind": sec_data.get("kind", "local"),
    }
    if sec_data.get("path"):
        entry["path"] = sec_data["path"]
    if sec_data.get("drive_id"):
        entry["drive_id"] = sec_data["drive_id"]
    return entry


def _close_cached_doc(path: Path) -> None:
    key = str(path.resolve())
    with _doc_cache_lock:
        item = MUPDF_CACHE.pop(key, None)
    if item:
        doc, lock = item
        with lock:
            try:
                doc.close()
            except Exception:
                pass
    if IS_WINDOWS:
        gc.collect()


def _walk_limited(root: Path, max_depth: int):
    root_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda _: None):
        depth = len(Path(dirpath).parts) - root_depth
        dirnames[:] = [] if depth >= max_depth else [d for d in dirnames if not d.startswith(".")]
        yield dirpath, filenames


def _lookup_book(book_id: str) -> dict[str, Any] | None:
    with _ini_lock:
        cp = _read_ini()
    sec = _book_section(book_id)
    if cp.has_section(sec):
        return _entry_from_ini_section(book_id, cp[sec])

    for sname in cp.sections():
        if sname.startswith("bookmark:") and cp[sname].get("book_id") == book_id:
            bpath = cp[sname].get("path", "")
            if bpath and Path(bpath).is_file():
                p = Path(bpath)
                return _book_entry_from_path(p, cp[sname].get("source") or _source_label_for_path(p))

    with _browse_lock:
        if book_id in CURRENT_BROWSE_FILES:
            return CURRENT_BROWSE_FILES[book_id]

    for source_name, root, max_depth in FAST_LIBRARY_ROOTS:
        if not root.exists():
            continue
        for dirpath, filenames in _walk_limited(root, max_depth):
            for fname in filenames:
                if fname.startswith(".") or Path(fname).suffix.lower() not in SUPPORTED_EXTS:
                    continue
                entry = _book_entry_from_path(Path(dirpath) / fname, source_name)
                if entry["id"] == book_id:
                    return entry

    if gdrive and gdrive.is_configured():
        try:
            for item in gdrive.list_drive_books(SUPPORTED_EXTS):
                if _make_id(f"gdrive:{item['id']}") == book_id:
                    fname = item["name"]
                    return {
                        "id": book_id,
                        "title": Path(fname).stem,
                        "filename": fname,
                        "ext": Path(fname).suffix.lower().lstrip("."),
                        "source": "Google Drive (API)",
                        "kind": "gdrive_api",
                        "drive_id": item["id"],
                    }
        except Exception:
            pass
    return None


def _get_book_or_404(book_id: str) -> dict[str, Any]:
    book = _lookup_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    return book


def scan_library() -> list[dict[str, Any]]:
    books: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    sort_dates: dict[str, str] = {}

    with _ini_lock:
        cp = _read_ini()
    hidden = _get_hidden_ids(cp)

    for sname in cp.sections():
        if not sname.startswith("book:"):
            continue
        book_id = sname[len("book:"):]
        if book_id in hidden:
            continue
        sec = cp[sname]
        if sec.get("kind", "local") == "local" and not Path(sec.get("path", "")).is_file():
            continue
        entry = _entry_from_ini_section(book_id, sec)
        try:
            entry["last_page"] = max(0, int(sec.get("page", "1")) - 1)
        except ValueError:
            entry["last_page"] = 0
        try:
            entry["last_subpage"] = max(0, int(sec.get("subpage", "1")) - 1)
        except ValueError:
            entry["last_subpage"] = 0
        try:
            entry["last_line"] = int(sec.get("line", "0"))
        except ValueError:
            entry["last_line"] = 0
        sort_dates[book_id] = sec.get("last_opened", "")
        seen_ids.add(book_id)
        books.append(entry)

    for source_name, root, max_depth in FAST_LIBRARY_ROOTS:
        if not root.exists():
            continue
        for dirpath, filenames in _walk_limited(root, max_depth):
            for fname in filenames:
                if fname.startswith(".") or Path(fname).suffix.lower() not in SUPPORTED_EXTS:
                    continue
                entry = _book_entry_from_path(Path(dirpath) / fname, source_name)
                if entry["id"] not in hidden and entry["id"] not in seen_ids:
                    entry["last_page"] = None
                    entry["last_subpage"] = None
                    entry["last_line"] = None
                    seen_ids.add(entry["id"])
                    books.append(entry)

    if gdrive and gdrive.is_configured():
        try:
            for item in gdrive.list_drive_books(SUPPORTED_EXTS):
                book_id = _make_id(f"gdrive:{item['id']}")
                if book_id in hidden or book_id in seen_ids:
                    continue
                fname = item["name"]
                entry = {
                    "id": book_id,
                    "title": Path(fname).stem,
                    "filename": fname,
                    "ext": Path(fname).suffix.lower().lstrip("."),
                    "source": "Google Drive (API)",
                    "kind": "gdrive_api",
                    "drive_id": item["id"],
                    "last_page": None,
                    "last_subpage": None,
                    "last_line": None,
                }
                seen_ids.add(book_id)
                books.append(entry)
        except Exception as exc:
            print(f"[gdrive] Warning: could not list Drive API files: {exc}")

    opened = [b for b in books if sort_dates.get(b["id"])]
    unopened = [b for b in books if not sort_dates.get(b["id"])]
    opened.sort(key=lambda b: sort_dates[b["id"]], reverse=True)
    unopened.sort(key=lambda b: b["title"].lower())
    return opened + unopened


def _ensure_local_path(book: dict[str, Any]) -> Path:
    if book["kind"] == "local":
        p = Path(book["path"])
        if not p.is_file():
            raise HTTPException(status_code=404, detail=f"File not found: {p.name}")
        return p

    if book["kind"] == "gdrive_api" and gdrive:
        ext = book["ext"]
        dest = CACHE_DIR / f"gdrive_{book['drive_id']}.{ext}"
        if not dest.exists():
            gdrive.download_file(book["drive_id"], dest)
        return dest

    raise HTTPException(status_code=500, detail="Unsupported book source")


def _resolve_azw3(src_path: Path) -> Path:
    stat = src_path.stat()
    key = _make_id(f"{src_path}:{stat.st_mtime_ns}:{stat.st_size}")
    target_dir = CACHE_DIR / f"azw3_{key}"
    entry_marker = target_dir / ".entry"

    if entry_marker.exists():
        cached = target_dir / entry_marker.read_text(encoding="utf-8").strip()
        if cached.is_file():
            return cached

    with _convert_lock:
        if entry_marker.exists():
            cached = target_dir / entry_marker.read_text(encoding="utf-8").strip()
            if cached.is_file():
                return cached

        tempdir, extracted = mobi.extract(str(src_path))
        temp_path = Path(tempdir)
        extracted_path = Path(extracted)
        try:
            if target_dir.exists():
                shutil.rmtree(target_dir)
            shutil.copytree(temp_path, target_dir)
            rel_entry = extracted_path.relative_to(temp_path)
            entry_marker.write_text(rel_entry.as_posix(), encoding="utf-8")
            return target_dir / rel_entry
        finally:
            shutil.rmtree(temp_path, ignore_errors=True)


def _get_mupdf_doc(path: Path) -> tuple[pymupdf.Document, threading.Lock]:
    key = str(path.resolve())
    with _doc_cache_lock:
        if key in MUPDF_CACHE:
            MUPDF_CACHE.move_to_end(key)
            return MUPDF_CACHE[key]

    doc = pymupdf.open(key)
    lock = threading.Lock()
    with _doc_cache_lock:
        MUPDF_CACHE[key] = (doc, lock)
        while len(MUPDF_CACHE) > 1:
            _, (old_doc, old_lock) = MUPDF_CACHE.popitem(last=False)
            with old_lock:
                try:
                    old_doc.close()
                except Exception:
                    pass
    return doc, lock


# --- Native EPUB parser ---

def _norm_zip_path(p: str) -> str:
    clean = urllib.parse.unquote(p).replace("\\", "/").lstrip("/")
    return posixpath.normpath(clean)


def _strip_ns(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _parse_epub(epub_path: Path) -> dict[str, Any]:
    stat = epub_path.stat()
    cache_key = f"{epub_path.resolve()}:{stat.st_mtime_ns}:{stat.st_size}"
    with _epub_cache_lock:
        if cache_key in EPUB_META_CACHE:
            EPUB_META_CACHE.move_to_end(cache_key)
            return EPUB_META_CACHE[cache_key]

    with zipfile.ZipFile(epub_path, "r") as zf:
        name_map: dict[str, str] = {}
        lower_map: dict[str, str] = {}
        for real_name in zf.namelist():
            norm = _norm_zip_path(real_name)
            name_map[norm] = real_name
            lower_map[norm.lower()] = real_name

        def read_entry(path: str) -> bytes:
            norm = _norm_zip_path(path)
            actual = name_map.get(norm) or lower_map.get(norm.lower())
            if not actual:
                raise KeyError(path)
            return zf.read(actual)

        container_xml = ET.fromstring(read_entry("META-INF/container.xml"))
        opf_path = ""
        for el in container_xml.iter():
            if _strip_ns(el.tag) == "rootfile" and el.attrib.get("full-path"):
                opf_path = _norm_zip_path(el.attrib["full-path"])
                break
        if not opf_path:
            raise ValueError("Missing rootfile in container.xml")

        opf_dir = posixpath.dirname(opf_path)
        opf_xml = ET.fromstring(read_entry(opf_path))

        manifest: dict[str, tuple[str, str, str]] = {}
        nav_path = ""
        ncx_path = ""
        for el in opf_xml.iter():
            if _strip_ns(el.tag) == "item":
                item_id = el.attrib.get("id", "")
                href = el.attrib.get("href", "")
                mtype = el.attrib.get("media-type", "")
                props = el.attrib.get("properties", "")
                if item_id and href:
                    full = _norm_zip_path(posixpath.join(opf_dir, href))
                    manifest[item_id] = (full, mtype, props)
                    if "nav" in props.split():
                        nav_path = full
                    if mtype == "application/x-dtbncx+xml":
                        ncx_path = full

        spine: list[str] = []
        spine_idx: dict[str, int] = {}
        for el in opf_xml.iter():
            if _strip_ns(el.tag) == "spine":
                toc_id = el.attrib.get("toc")
                if toc_id and toc_id in manifest and not ncx_path:
                    ncx_path = manifest[toc_id][0]
            elif _strip_ns(el.tag) == "itemref":
                idref = el.attrib.get("idref", "")
                if idref in manifest:
                    ch_path = manifest[idref][0]
                    if ch_path.lower() not in spine_idx:
                        spine_idx[ch_path.lower()] = len(spine)
                        spine.append(ch_path)

        toc: list[dict[str, Any]] = []
        if ncx_path:
            try:
                ncx_dir = posixpath.dirname(ncx_path)
                ncx_xml = ET.fromstring(read_entry(ncx_path))

                def walk_navpoints(node: ET.Element, level: int):
                    for child in node:
                        if _strip_ns(child.tag) == "navPoint":
                            title = ""
                            src = ""
                            for sub in child:
                                stag = _strip_ns(sub.tag)
                                if stag == "navLabel":
                                    title = "".join(sub.itertext()).strip()
                                elif stag == "content":
                                    src = sub.attrib.get("src", "")
                            if src:
                                base_src = src.split("#", 1)[0]
                                resolved = _norm_zip_path(posixpath.join(ncx_dir, base_src)).lower()
                                if resolved in spine_idx:
                                    toc.append({"level": level, "title": title or "Chapter", "page": spine_idx[resolved]})
                            walk_navpoints(child, level + 1)

                for el in ncx_xml.iter():
                    if _strip_ns(el.tag) == "navMap":
                        walk_navpoints(el, 1)
                        break
            except Exception:
                pass

        if not toc and nav_path:
            try:
                nav_dir = posixpath.dirname(nav_path)
                nav_xml = ET.fromstring(read_entry(nav_path))
                for a in nav_xml.iter():
                    if _strip_ns(a.tag) == "a" and a.attrib.get("href"):
                        href = a.attrib["href"].split("#", 1)[0]
                        resolved = _norm_zip_path(posixpath.join(nav_dir, href)).lower()
                        title = "".join(a.itertext()).strip()
                        if resolved in spine_idx and title:
                            toc.append({"level": 1, "title": title, "page": spine_idx[resolved]})
            except Exception:
                pass

    if not spine:
        raise ValueError("EPUB has no readable chapters")

    meta = {"spine": spine, "toc": toc, "name_map": name_map, "lower_map": lower_map}
    with _epub_cache_lock:
        EPUB_META_CACHE[cache_key] = meta
        while len(EPUB_META_CACHE) > 2:
            EPUB_META_CACHE.popitem(last=False)
    return meta


def _resolve_epub_path(book: dict[str, Any]) -> Path | None:
    ext = book["ext"]
    if ext == "epub":
        return _ensure_local_path(book)
    if ext == "azw3":
        src = _ensure_local_path(book)
        unpacked = _resolve_azw3(src)
        if unpacked.suffix.lower() == ".epub":
            return unpacked
    return None


def _read_text_chunks(path: Path) -> tuple[list[tuple[int, int, str]], int]:
    raw = path.read_bytes()
    text = None
    for enc in ("utf-8-sig", "utf-8", "shift_jis", "gb18030", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("utf-8", errors="replace")

    lines = text.splitlines() or [""]
    chunks: list[tuple[int, int, str]] = []
    buf: list[str] = []
    start_line = 1
    chars = 0

    for idx, line in enumerate(lines, start=1):
        line_len = len(line) + 1
        if buf and (chars + line_len > TXT_MAX_CHARS or len(buf) >= TXT_MAX_LINES):
            chunks.append((start_line, idx - 1, "\n".join(buf)))
            buf = [line]
            start_line = idx
            chars = line_len
        else:
            buf.append(line)
            chars += line_len

    if buf:
        chunks.append((start_line, len(lines), "\n".join(buf)))
    return chunks, len(lines)


def _djvu_page_count(path: Path) -> int:
    djvused = _find_djvu_tool("djvused")
    res = subprocess.run(
        [djvused, str(path), "-e", "n"],
        capture_output=True,
        text=True,
        check=True,
        **_subprocess_kwargs(),
    )
    return int(res.stdout.strip())


def _djvu_toc(path: Path) -> list[dict[str, Any]]:
    djvused = _find_djvu_tool("djvused")
    res = subprocess.run(
        [djvused, str(path), "-e", "print-outline"],
        capture_output=True,
        text=True,
        **_subprocess_kwargs(),
    )
    if res.returncode != 0 or not res.stdout.strip():
        return []
    toc: list[dict[str, Any]] = []
    for title, page_str in re.findall(r'\("([^"]+)"\s+"#(\d+)"', res.stdout):
        toc.append({"level": 1, "title": title, "page": max(0, int(page_str) - 1)})
    return toc


def _djvu_render_jpeg(path: Path, page_idx: int, scale: float) -> bytes:
    ddjvu = _find_djvu_tool("ddjvu")
    dpi = max(72, min(260, int(110 * scale)))
    proc = subprocess.run(
        [ddjvu, "-format=pnm", f"-page={page_idx + 1}", f"-scale={dpi}", str(path), "-"],
        capture_output=True,
        check=True,
        **_subprocess_kwargs(),
    )
    img = Image.open(io.BytesIO(proc.stdout)).convert("RGB")
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=88)
    return out.getvalue()


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


@app.get("/api/books")
def list_books():
    books = scan_library()
    public_books = [{k: v for k, v in b.items() if k not in ("path", "drive_id")} for b in books]
    return {"books": public_books, "gdrive_api_ready": bool(gdrive and gdrive.is_configured())}


@app.delete("/api/books/{book_id}")
def remove_book(book_id: str):
    book = _lookup_book(book_id)
    deleted_upload = False

    with _ini_lock:
        cp = _read_ini()
        sec = _book_section(book_id)
        if cp.has_section(sec):
            cp.remove_section(sec)

        if book and book.get("kind") == "local" and book.get("path"):
            p = Path(book["path"]).resolve()
            uploads_root = UPLOADS_DIR.resolve()
            if uploads_root in p.parents:
                _close_cached_doc(p)
                try:
                    p.unlink(missing_ok=True)
                    deleted_upload = True
                except PermissionError:
                    pass
                for sname in list(cp.sections()):
                    if sname.startswith("bookmark:") and cp[sname].get("book_id") == book_id:
                        cp.remove_section(sname)
            else:
                in_auto_root = any(
                    root.exists() and (p == root.resolve() or root.resolve() in p.parents)
                    for _, root, _ in FAST_LIBRARY_ROOTS
                )
                if in_auto_root:
                    if not cp.has_section("hidden"):
                        cp.add_section("hidden")
                    cp["hidden"][book_id] = "1"
        else:
            if not cp.has_section("hidden"):
                cp.add_section("hidden")
            cp["hidden"][book_id] = "1"

        _write_ini(cp)

    return {"ok": True, "deleted_upload": deleted_upload}


@app.get("/api/bookmarks")
def list_bookmarks():
    with _ini_lock:
        cp = _read_ini()

    items: list[dict[str, Any]] = []
    for sname in cp.sections():
        if not sname.startswith("bookmark:"):
            continue
        sec = cp[sname]
        try:
            page_idx = max(0, int(sec.get("page", "1")) - 1)
        except ValueError:
            page_idx = 0
        try:
            subpage_idx = max(0, int(sec.get("subpage", "1")) - 1)
        except ValueError:
            subpage_idx = 0
        try:
            line_num = int(sec.get("line", "0"))
        except ValueError:
            line_num = 0
        items.append(
            {
                "id": sname[len("bookmark:"):],
                "book_id": sec.get("book_id", ""),
                "book_title": sec.get("title", ""),
                "ext": sec.get("ext", ""),
                "mode": sec.get("mode", "pages"),
                "page": page_idx,
                "subpage": subpage_idx,
                "line": line_num,
                "label": sec.get("label", ""),
                "created_at": sec.get("created_at", ""),
            }
        )

    items.sort(key=lambda x: x["created_at"], reverse=True)
    return {"bookmarks": items}


@app.post("/api/bookmarks")
def add_bookmark(payload: BookmarkPayload):
    book = _get_book_or_404(payload.book_id)
    p0 = max(0, payload.page)
    sp0 = max(0, payload.subpage)
    line_num = payload.line if payload.line is not None else 0
    _save_book_state(book, mode=payload.mode, page_idx=p0, subpage_idx=sp0, line_num=line_num)

    if book["ext"] == "txt" and line_num > 0:
        default_label = f"Line {line_num}"
    elif payload.mode == "epub":
        default_label = f"Chapter {p0 + 1} · p. {sp0 + 1}"
    else:
        default_label = f"Page {p0 + 1}"

    bm_id = uuid.uuid4().hex[:12]
    sec = _bookmark_section(bm_id)
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    label = payload.label.strip() or default_label

    with _ini_lock:
        cp = _read_ini()
        cp.add_section(sec)
        cp[sec]["book_id"] = book["id"]
        cp[sec]["title"] = book["title"]
        cp[sec]["path"] = book.get("path", "")
        cp[sec]["source"] = book.get("source", "")
        cp[sec]["ext"] = book["ext"]
        cp[sec]["mode"] = payload.mode
        cp[sec]["page"] = str(p0 + 1)
        cp[sec]["subpage"] = str(sp0 + 1)
        cp[sec]["line"] = str(line_num)
        cp[sec]["label"] = label
        cp[sec]["created_at"] = created_at
        _write_ini(cp)

    return {
        "bookmark": {
            "id": bm_id,
            "book_id": book["id"],
            "book_title": book["title"],
            "ext": book["ext"],
            "mode": payload.mode,
            "page": p0,
            "subpage": sp0,
            "line": line_num,
            "label": label,
            "created_at": created_at,
        }
    }


@app.delete("/api/bookmarks/{bookmark_id}")
def delete_bookmark(bookmark_id: str):
    sec = _bookmark_section(bookmark_id)
    with _ini_lock:
        cp = _read_ini()
        if cp.has_section(sec):
            cp.remove_section(sec)
            _write_ini(cp)
    return {"ok": True}


@app.get("/api/browse")
def browse_dir(path: str = Query("")):
    if not path:
        shortcuts = [
            {"name": label, "path": str(p.resolve())}
            for label, p in BROWSE_SHORTCUTS
            if p.exists() and p.is_dir()
        ]
        return {"current": "", "parent": "", "folders": shortcuts, "files": []}

    target = Path(path)
    if not _is_allowed_path(target) or not target.is_dir():
        raise HTTPException(status_code=404, detail="Folder not accessible")

    resolved = target.resolve()
    parent = ""
    if resolved.parent != resolved and _is_allowed_path(resolved.parent):
        parent = str(resolved.parent)

    folders: list[dict[str, str]] = []
    files: list[dict[str, str]] = []
    new_browse_map: dict[str, dict[str, Any]] = {}
    source_name = _source_label_for_path(resolved)

    try:
        with os.scandir(resolved) as entries:
            for item in entries:
                if item.name.startswith("."):
                    continue
                try:
                    if item.is_dir():
                        folders.append({"name": item.name, "path": str(Path(item.path).resolve())})
                    elif item.is_file():
                        ext = Path(item.name).suffix.lower()
                        if ext in SUPPORTED_EXTS:
                            reg = _book_entry_from_path(Path(item.path), source_name)
                            new_browse_map[reg["id"]] = reg
                            files.append(
                                {"id": reg["id"], "name": item.name, "ext": reg["ext"], "path": reg["path"]}
                            )
                except OSError:
                    continue
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Cannot read folder: {exc}") from exc

    with _browse_lock:
        CURRENT_BROWSE_FILES.clear()
        CURRENT_BROWSE_FILES.update(new_browse_map)

    folders.sort(key=lambda x: x["name"].lower())
    files.sort(key=lambda x: x["name"].lower())
    return {"current": str(resolved), "parent": parent, "folders": folders, "files": files}


@app.post("/api/open-local")
def open_local(payload: OpenLocalPayload):
    target = Path(payload.path)
    if not _is_allowed_path(target) or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    if target.suffix.lower() not in SUPPORTED_EXTS:
        raise HTTPException(status_code=400, detail="Unsupported file format")
    entry = _book_entry_from_path(target, _source_label_for_path(target))
    _save_book_state(entry)
    return {"id": entry["id"], "filename": entry["filename"]}


@app.post("/api/upload")
async def upload_book(request: Request, filename: str = Query(...)):
    safe_name = Path(filename.replace("\\", "/")).name.strip()
    ext = Path(safe_name).suffix.lower()
    if not safe_name or ext not in SUPPORTED_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported format '{ext or 'unknown'}'. Supported: {', '.join(sorted(SUPPORTED_EXTS))}",
        )

    dest = (UPLOADS_DIR / safe_name).resolve()
    tmp = UPLOADS_DIR / f".{safe_name}.part"
    try:
        with tmp.open("wb") as fh:
            async for chunk in request.stream():
                fh.write(chunk)
        tmp.replace(dest)
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Failed to save file: {exc}") from exc

    entry = _book_entry_from_path(dest, "Opened Files")
    _save_book_state(entry)
    return {"id": entry["id"], "filename": safe_name}


@app.get("/api/books/{book_id}/meta")
def book_meta(book_id: str):
    t0 = time.monotonic()
    book = _get_book_or_404(book_id)
    ext = book["ext"]
    saved_page, saved_subpage, saved_line = _get_saved_location(book_id)

    if ext == "txt":
        local_path = _ensure_local_path(book)
        chunks, total_lines = _read_text_chunks(local_path)
        total = len(chunks)
        last_page = min(saved_page, total - 1)
        if saved_line > 0:
            for idx, (s_ln, e_ln, _) in enumerate(chunks):
                if s_ln <= saved_line <= e_ln:
                    last_page = idx
                    break
        start_ln = chunks[last_page][0]
        _save_book_state(
            book,
            mode="text",
            page_idx=last_page,
            subpage_idx=saved_subpage,
            line_num=saved_line or start_ln,
        )
        return {
            "id": book_id,
            "title": book["title"],
            "ext": ext,
            "mode": "text",
            "total_pages": total,
            "total_lines": total_lines,
            "toc": [],
            "last_page": last_page,
            "last_subpage": saved_subpage,
        }

    if ext in ("epub", "azw3"):
        try:
            epub_path = _resolve_epub_path(book)
            if epub_path is not None:
                parsed = _parse_epub(epub_path)
                total = len(parsed["spine"])
                last_page = min(saved_page, max(0, total - 1))
                _save_book_state(book, mode="epub", page_idx=last_page, subpage_idx=saved_subpage)
                print(f"[saraswati] Opened EPUB '{book['title']}' ({total} ch) in {time.monotonic()-t0:.2f}s")
                return {
                    "id": book_id,
                    "title": book["title"],
                    "ext": ext,
                    "mode": "epub",
                    "chapters": parsed["spine"],
                    "total_pages": total,
                    "toc": parsed["toc"],
                    "last_page": last_page,
                    "last_subpage": saved_subpage,
                }
        except Exception as exc:
            print(f"[saraswati] Native EPUB parse failed, falling back to PyMuPDF: {exc}")

    if ext == "djvu":
        local_path = _ensure_local_path(book)
        try:
            total = _djvu_page_count(local_path)
            toc = _djvu_toc(local_path)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"DjVu error: {exc}") from exc
        last_page = min(saved_page, max(0, total - 1))
        _save_book_state(book, mode="pages", page_idx=last_page, subpage_idx=0)
        return {
            "id": book_id,
            "title": book["title"],
            "ext": ext,
            "mode": "pages",
            "total_pages": total,
            "toc": toc,
            "last_page": last_page,
            "last_subpage": 0,
        }

    local_path = _ensure_local_path(book)
    try:
        render_path = _resolve_azw3(local_path) if ext == "azw3" else local_path
        doc, lock = _get_mupdf_doc(render_path)
        with lock:
            total = len(doc)
            toc = [
                {"level": lvl, "title": title.strip(), "page": max(0, pg - 1)}
                for lvl, title, pg in doc.get_toc()
            ]
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not open {ext.upper()}: {exc}") from exc

    last_page = min(saved_page, max(0, total - 1))
    _save_book_state(book, mode="pages", page_idx=last_page, subpage_idx=0)
    print(f"[saraswati] Opened {ext.upper()} '{book['title']}' ({total} pages) in {time.monotonic()-t0:.2f}s")
    return {
        "id": book_id,
        "title": book["title"],
        "ext": ext,
        "mode": "pages",
        "total_pages": total,
        "toc": toc,
        "last_page": last_page,
        "last_subpage": 0,
    }


@app.get("/api/books/{book_id}/epub/{asset_path:path}")
def get_epub_asset(
    book_id: str,
    asset_path: str,
    theme: str = Query("light"),
    font: int = Query(18, ge=12, le=36),
):
    book = _get_book_or_404(book_id)
    epub_path = _resolve_epub_path(book)
    if epub_path is None:
        raise HTTPException(status_code=404, detail="Not an EPUB book")

    parsed = _parse_epub(epub_path)
    norm = _norm_zip_path(asset_path)
    actual = parsed["name_map"].get(norm) or parsed["lower_map"].get(norm.lower())
    if not actual:
        raise HTTPException(status_code=404, detail=f"Asset not found: {norm}")

    with zipfile.ZipFile(epub_path, "r") as zf:
        raw = zf.read(actual)

    ext = Path(actual).suffix.lower()
    media_type = EXTRA_MIME_TYPES.get(ext) or mimetypes.guess_type(actual)[0] or "application/octet-stream"

    if ext in (".xhtml", ".html", ".htm"):
        bg, fg, link = EPUB_THEMES.get(theme, EPUB_THEMES["light"])
        injected_css = f"""
<style id="saraswati-theme">
  html {{
    background: {bg} !important;
    overflow: hidden !important;
    margin: 0 !important;
    padding: 0 !important;
  }}
  body {{
    background: {bg} !important;
    color: {fg} !important;
    font-size: {font}px !important;
    line-height: 1.75 !important;
    font-family: "Noto Serif", "Noto Sans Tibetan", "Noto Serif CJK TC", "Noto Serif CJK SC",
      "Hiragino Mincho ProN", "PingFang TC", "Microsoft YaHei", Georgia, serif;
    overflow-wrap: break-word;
  }}
  a {{ color: {link} !important; }}
  img, svg {{
    max-width: 100% !important;
    max-height: calc(100vh - 76px) !important;
    height: auto !important;
    break-inside: avoid;
  }}
  p, h1, h2, h3, h4, blockquote, pre {{
    orphans: 2;
    widows: 2;
  }}
</style>
"""
        html_text = raw.decode("utf-8", errors="replace")
        if re.search(r"</head>", html_text, re.IGNORECASE):
            html_text = re.sub(r"</head>", injected_css + "</head>", html_text, count=1, flags=re.IGNORECASE)
        else:
            html_text = injected_css + html_text
        return Response(content=html_text.encode("utf-8"), media_type="text/html; charset=utf-8")

    return Response(
        content=raw,
        media_type=media_type,
        headers={"Cache-Control": "private, max-age=3600"},
    )


@app.get("/api/books/{book_id}/page/{page_idx}")
def get_page(book_id: str, page_idx: int, scale: float = Query(1.5, ge=0.5, le=3.0)):
    book = _get_book_or_404(book_id)
    local_path = _ensure_local_path(book)
    ext = book["ext"]

    if ext == "txt":
        chunks, total_lines = _read_text_chunks(local_path)
        if page_idx < 0 or page_idx >= len(chunks):
            raise HTTPException(status_code=404, detail="Section out of range")
        start_line, end_line, chunk_text = chunks[page_idx]
        return {
            "page": page_idx,
            "start_line": start_line,
            "end_line": end_line,
            "total_lines": total_lines,
            "text": chunk_text,
        }

    if ext == "djvu":
        try:
            jpg = _djvu_render_jpeg(local_path, page_idx, scale)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"DjVu render failed: {exc}") from exc
        return Response(
            content=jpg,
            media_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=300"},
        )

    render_path = _resolve_azw3(local_path) if ext == "azw3" else local_path
    doc, lock = _get_mupdf_doc(render_path)
    with lock:
        if page_idx < 0 or page_idx >= len(doc):
            raise HTTPException(status_code=404, detail="Page out of range")
        page = doc[page_idx]
        rect = page.rect
        max_dim = max(rect.width, rect.height, 1.0)
        target_max = 1400.0 * scale
        eff_scale = min(scale, target_max / max_dim)
        eff_scale = max(0.2, min(eff_scale, 3200.0 / max_dim))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(eff_scale, eff_scale), alpha=False)
        jpg = pix.tobytes("jpeg", jpg_quality=88)

    return Response(
        content=jpg,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=300"},
    )


@app.post("/api/books/{book_id}/progress")
def update_progress(book_id: str, payload: ProgressPayload):
    book = _get_book_or_404(book_id)
    _save_book_state(
        book,
        page_idx=payload.page,
        subpage_idx=payload.subpage,
        line_num=payload.line,
    )
    return {"ok": True}
