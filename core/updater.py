import os
import re
import sys
import shutil
import zipfile
import tempfile
import subprocess
from io import BytesIO
import requests
from core.config import Config


def _parse_version_tuple(ver_str: str) -> tuple:
    """Mengonversi string versi seperti 'v2.1.0' atau '2026.12.6' menjadi tuple integer."""
    nums = [int(x) for x in re.findall(r"\d+", str(ver_str or ""))]
    return tuple(nums) if nums else (0,)


class YtdlpUpdater:
    """
    Manajer pengecekan & pembaruan engine yt-dlp + yt-dlp-ejs.
    - Di environment Python/venv: menjalankan `pip install --upgrade yt-dlp[default]`.
    - Di executable PyInstaller (.exe): mengunduh wheel (.whl) murni Python dari PyPI
      dan mengekstraknya ke Config.ENGINE_OVERRIDE_DIR agar bisa update tanpa rebuild.
    """

    @staticmethod
    def get_current_version() -> str:
        try:
            import yt_dlp
            return yt_dlp.version.__version__
        except Exception:
            return "Unknown"

    @staticmethod
    def check_latest_version(timeout: int = 5) -> tuple:
        """
        Mengecek versi rilis terbaru yt-dlp dari PyPI.
        Returns: (current_version, latest_version, has_update, error_msg)
        """
        curr = YtdlpUpdater.get_current_version()
        try:
            res = requests.get("https://pypi.org/pypi/yt-dlp/json", timeout=timeout)
            if res.status_code == 200:
                data = res.json()
                latest = data.get("info", {}).get("version", curr)
                has_update = _parse_version_tuple(latest) > _parse_version_tuple(curr)
                return (curr, latest, has_update, None)
            return (curr, curr, False, f"HTTP Error {res.status_code}")
        except Exception as e:
            return (curr, curr, False, str(e))

    @staticmethod
    def _download_wheel_to_dir(pkg_name: str, target_dir: str, log) -> str:
        """Mengunduh pure-Python wheel terbaru dari PyPI dan mengekstraknya ke target_dir."""
        meta_resp = requests.get(f"https://pypi.org/pypi/{pkg_name}/json", timeout=10)
        meta_resp.raise_for_status()
        data = meta_resp.json()
        version = data.get("info", {}).get("version", "latest")
        urls = data.get("urls") or []
        wheel_url = next((u.get("url") for u in urls if u.get("packagetype") == "bdist_wheel"), None)
        if not wheel_url:
            raise RuntimeError(f"Wheel tidak ditemukan untuk {pkg_name}")

        log(f"[Updater] Downloading {pkg_name} {version} wheel...")
        whl_resp = requests.get(wheel_url, timeout=30)
        whl_resp.raise_for_status()

        with zipfile.ZipFile(BytesIO(whl_resp.content)) as zf:
            zf.extractall(target_dir)
        return version

    @classmethod
    def _run_frozen_wheel_update(cls, log) -> tuple:
        """Update yt-dlp & yt-dlp-ejs ke folder override lokal untuk build .exe."""
        override_dir = Config.ENGINE_OVERRIDE_DIR
        parent_dir = os.path.dirname(override_dir)
        os.makedirs(parent_dir, exist_ok=True)
        staging_dir = tempfile.mkdtemp(prefix="ytdlp_upd_", dir=parent_dir)

        try:
            yt_ver = cls._download_wheel_to_dir("yt-dlp", staging_dir, log)
            try:
                cls._download_wheel_to_dir("yt-dlp-ejs", staging_dir, log)
            except Exception as ejs_err:
                log(f"[Updater Warning] yt-dlp-ejs skipped: {ejs_err}")

            # Ganti direktori override secara aman
            backup_dir = override_dir + "_old"
            if os.path.exists(backup_dir):
                shutil.rmtree(backup_dir, ignore_errors=True)
            if os.path.exists(override_dir):
                os.replace(override_dir, backup_dir)
            os.replace(staging_dir, override_dir)
            if os.path.exists(backup_dir):
                shutil.rmtree(backup_dir, ignore_errors=True)

            if override_dir not in sys.path:
                sys.path.insert(0, override_dir)

            log(f"[Updater] yt-dlp {yt_ver} ready in override folder. Restart app to apply.")
            return (True, f"yt-dlp {yt_ver} (Restart required)")
        except Exception as e:
            shutil.rmtree(staging_dir, ignore_errors=True)
            log(f"[Updater Error] {e}")
            return (False, str(e))

    @classmethod
    def run_update(cls, log_callback=None) -> tuple:
        """
        Menjalankan pembaruan engine yt-dlp.
        Returns: (success: bool, message: str)
        """
        def log(msg):
            if log_callback:
                log_callback(msg)

        log("[Updater] Starting yt-dlp update...")

        if getattr(sys, "frozen", False):
            return cls._run_frozen_wheel_update(log)

        cmd = [sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp[default]"]
        try:
            log(f"[Updater] Running: {' '.join(cmd)}")
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )
            for line in proc.stdout:
                line_str = line.strip()
                if line_str:
                    log(f"[pip] {line_str}")
            proc.wait()

            if proc.returncode == 0:
                log("[Updater] yt-dlp updated successfully!")
                return (True, "yt-dlp updated successfully.")
            log(f"[Updater] Update failed (exit code {proc.returncode})")
            return (False, f"Exit code {proc.returncode}")
        except Exception as e:
            log(f"[Updater Error] {e}")
            return (False, str(e))


class AppUpdater:
    """Pemeriksa versi rilis terbaru aplikasi MediaDownloader via GitHub Releases API."""

    @staticmethod
    def check_latest_release(repo: str = None, current_version: str = None, timeout: int = 6) -> tuple:
        """
        Returns: (current_ver, latest_ver, has_update, release_url, notes, error_msg)
        """
        repo = (repo or Config.GITHUB_REPO or "").strip()
        curr = (current_version or Config.VERSION).strip()
        if not repo or "/" not in repo:
            return (curr, curr, False, "", "", "GitHub repo not configured")

        api_url = f"https://api.github.com/repos/{repo}/releases/latest"
        try:
            headers = {
                "Accept": "application/vnd.github+json",
                "User-Agent": f"{Config.APP_TITLE}/{curr}",
            }
            res = requests.get(api_url, headers=headers, timeout=timeout)
            if res.status_code == 404:
                return (curr, curr, False, f"https://github.com/{repo}/releases", "", None)
            if res.status_code != 200:
                return (curr, curr, False, "", "", f"HTTP {res.status_code}")

            data = res.json()
            latest = str(data.get("tag_name") or curr).strip()
            html_url = str(data.get("html_url") or f"https://github.com/{repo}/releases").strip()
            notes = str(data.get("body") or "").strip()
            has_update = _parse_version_tuple(latest) > _parse_version_tuple(curr)
            return (curr, latest, has_update, html_url, notes, None)
        except Exception as e:
            return (curr, curr, False, "", "", str(e))
