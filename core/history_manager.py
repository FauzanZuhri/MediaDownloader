import os
import json
import uuid
import threading
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from core.config import Config


class HistoryManager:
    """
    Manajer Riwayat Unduhan Lengkap berbasis JSON lokal.
    Menyimpan metadata penuh setiap media yang selesai diunduh (judul, artis, platform,
    format, kualitas, lokasi file lokal, ukuran file, URL, dan waktu unduh).
    """
    _lock = threading.Lock()
    MAX_ENTRIES = 500

    @classmethod
    def get_history_path(cls) -> Path:
        return Path(Config.HISTORY_FILE)

    @classmethod
    def _load_raw(cls) -> List[Dict[str, Any]]:
        path = cls.get_history_path()
        if not path.exists():
            return []
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception as e:
            print(f"[HistoryManager] Error membaca riwayat: {e}")
            return []

    @classmethod
    def _save_raw(cls, entries: List[Dict[str, Any]]) -> bool:
        path = cls.get_history_path()
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(entries[:cls.MAX_ENTRIES], f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            print(f"[HistoryManager] Error menyimpan riwayat: {e}")
            return False

    @classmethod
    def add_entry(
        cls,
        title: str,
        artist: str = "",
        platform: str = "Web Media",
        format_type: str = "MP3",
        quality: str = "",
        file_path: str = "",
        url: str = "",
        has_subtitles: bool = False,
    ) -> Dict[str, Any]:
        """Menambahkan entri unduhan baru ke bagian paling atas riwayat."""
        file_size = 0
        if file_path and os.path.exists(file_path):
            try:
                file_size = os.path.getsize(file_path)
            except Exception:
                file_size = 0

        entry = {
            "id": str(uuid.uuid4())[:10],
            "title": (title or "Unknown Title").strip(),
            "artist": (artist or "Unknown").strip(),
            "platform": (platform or "Web Media").strip(),
            "format": (format_type or "MP3").upper(),
            "quality": (quality or "").strip(),
            "file_path": os.path.abspath(file_path) if file_path else "",
            "file_size": file_size,
            "url": (url or "").strip(),
            "has_subtitles": bool(has_subtitles),
            "downloaded_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }

        with cls._lock:
            entries = cls._load_raw()
            entries.insert(0, entry)
            cls._save_raw(entries)
        return entry

    @classmethod
    def get_entries(cls, query: str = "", fmt_filter: str = "ALL") -> List[Dict[str, Any]]:
        """Mengambil daftar riwayat unduhan dengan filter pencarian dan format opsional."""
        with cls._lock:
            entries = cls._load_raw()

        q = (query or "").strip().lower()
        fmt = (fmt_filter or "ALL").upper()

        result = []
        for item in entries:
            if fmt != "ALL" and item.get("format", "").upper() != fmt:
                continue
            if q:
                haystack = " ".join([
                    str(item.get("title", "")),
                    str(item.get("artist", "")),
                    str(item.get("platform", "")),
                    str(item.get("format", "")),
                    str(item.get("url", "")),
                ]).lower()
                if q not in haystack:
                    continue
            result.append(item)
        return result

    @classmethod
    def remove_entry(cls, entry_id: str) -> bool:
        """Menghapus satu entri dari riwayat berdasarkan ID (file lokal tetap aman)."""
        with cls._lock:
            entries = cls._load_raw()
            new_entries = [e for e in entries if e.get("id") != entry_id]
            if len(new_entries) == len(entries):
                return False
            return cls._save_raw(new_entries)

    @classmethod
    def clear_all(cls) -> bool:
        """Mengosongkan seluruh riwayat unduhan."""
        with cls._lock:
            return cls._save_raw([])

    @classmethod
    def export_history(cls, dest_path: str) -> bool:
        """Mengekspor riwayat unduhan ke file .json atau .txt."""
        with cls._lock:
            entries = cls._load_raw()
        try:
            if dest_path.lower().endswith(".json"):
                with open(dest_path, "w", encoding="utf-8") as f:
                    json.dump(entries, f, indent=2, ensure_ascii=False)
            else:
                with open(dest_path, "w", encoding="utf-8") as f:
                    for e in entries:
                        f.write(
                            f"[{e.get('downloaded_at', '')}] "
                            f"({e.get('format', '')} / {cls.format_size(e.get('file_size', 0))}) "
                            f"{e.get('title', '')} - {e.get('artist', '')} | {e.get('file_path', '')}\n"
                        )
            return True
        except Exception as e:
            print(f"[HistoryManager] Error ekspor riwayat: {e}")
            return False

    @staticmethod
    def format_size(size_bytes: int) -> str:
        """Memformat ukuran file dalam byte menjadi string ramah baca (KB/MB/GB)."""
        if not size_bytes or size_bytes <= 0:
            return "-"
        for unit in ("B", "KB", "MB", "GB"):
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}" if unit != "B" else f"{int(size_bytes)} B"
            size_bytes /= 1024.0
        return f"{size_bytes:.2f} TB"
