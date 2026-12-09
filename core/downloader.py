import os
import re
import requests
import sys
import time
from io import BytesIO
from PIL import Image
from core.config import Config
from core.settings import SettingsManager
from core.spotify_parser import MusicLinkParser
from core.platform_helper import PlatformHelper
from core.history_manager import HistoryManager
from core.i18n import I18n

# Lazy loader yt-dlp untuk startup instan (0.2s vs 2.5s)
_YoutubeDL = None

def get_ydl_class():
    """Mengimpor YoutubeDL secara malas (lazy) hanya saat dibutuhkan."""
    global _YoutubeDL
    if _YoutubeDL is None:
        from yt_dlp import YoutubeDL
        _YoutubeDL = YoutubeDL
    return _YoutubeDL

# Menggunakan Mutagen untuk kompatibilitas .exe yang sempurna dan bebas error biner
from mutagen.mp3 import MP3
from mutagen.id3 import ID3, TIT2, TPE1, TALB, APIC, ID3NoHeaderError

ANSI_REGEX = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')

def clean_ansi(text: str) -> str:
    """Membersihkan kode escape ANSI/warna terminal dari string output yt-dlp."""
    if not text:
        return ""
    return ANSI_REGEX.sub('', str(text)).strip()

class YtdlpManager:
    # In-memory LRU Cache untuk metadata media (maksimal 50 entri)
    _metadata_cache = {}

    def __init__(self, log_callback=None, progress_callback=None):
        self.log_callback = log_callback
        self.progress_callback = progress_callback
        self.cancel_requested = False
        self.last_error = ""
        self._last_progress_time = 0.0

    def cancel(self):
        self.cancel_requested = True
        self._ui_log(I18n.t("log_cancel_req"))

    def _ui_log(self, message: str):
        if self.log_callback:
            self.log_callback(message)

    def _cache_metadata(self, url: str, info: dict):
        if not url or not info:
            return
        if len(self._metadata_cache) >= 50:
            try:
                # Buang entri tertua
                oldest_key = next(iter(self._metadata_cache))
                del self._metadata_cache[oldest_key]
            except Exception:
                pass
        self._metadata_cache[url] = info

    def _my_progress_hook(self, d):
        if self.cancel_requested:
            raise Exception("Download dibatalkan oleh pengguna.")

        status = d.get('status')
        if status == 'downloading':
            # Frame Limiter: Maksimal 25 FPS (40ms) untuk menghemat CPU & mencegah UI micro-stutter
            now = time.time()
            if now - self._last_progress_time < 0.04:
                return
            self._last_progress_time = now

            total_bytes = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
            downloaded_bytes = d.get('downloaded_bytes', 0)
            percentage = downloaded_bytes / total_bytes if total_bytes > 0 else 0.0
            
            # Bersihkan kode ANSI (warna terminal [0;32m dsb) dari teks Speed dan ETA
            raw_speed = d.get('_speed_str') or ''
            raw_eta = d.get('_eta_str') or ''
            speed = clean_ansi(raw_speed) if raw_speed else "0 KB/s"
            eta = clean_ansi(raw_eta) if raw_eta else "00:00"
            
            raw_filename = d.get('filename') or 'Media'
            clean_filename = os.path.splitext(os.path.basename(raw_filename))[0]
            disp_filename = clean_filename if len(clean_filename) <= 35 else clean_filename[:32] + "..."
            
            info = d.get('info_dict') or {}
            playlist_idx = info.get('playlist_index')
            n_entries = info.get('n_entries')
            
            if playlist_idx and n_entries and n_entries > 1:
                status_text = f"[{playlist_idx}/{n_entries}] Mengunduh: {disp_filename}"
            else:
                status_text = f"Mengunduh: {disp_filename}"
            
            if self.progress_callback:
                self.progress_callback({
                    'percentage': percentage, 'speed': speed, 'eta': eta, 'status': status_text
                })
        elif status == 'finished':
            if self.progress_callback:
                self.progress_callback({
                    'percentage': 1.0, 'speed': '0 KB/s', 'eta': '00:00', 'status': "Menyuntikkan Tag & Cover Art..."
                })

    def fetch_metadata(self, url: str) -> dict:
        if not url.strip(): return None

        # Cek in-memory LRU Cache (0 ms instant retrieval)
        if url in self._metadata_cache:
            self._ui_log(I18n.t("log_cache_hit"))
            return self._metadata_cache[url]

        platform_info = PlatformHelper.detect(url)
        self._ui_log(I18n.t("log_platform", badge=platform_info['badge']))

        # 1. Cek apakah tautan adalah Playlist/Album Spotify atau Apple Music
        if MusicLinkParser.is_collection_url(url):
            col_data = MusicLinkParser.parse_collection(url)
            if col_data and col_data.get('entries'):
                kind_lbl = col_data.get('type', 'playlist').capitalize()
                self._ui_log(I18n.t(
                    "log_music_col",
                    kind=kind_lbl,
                    platform=col_data['platform'].capitalize(),
                    title=col_data['title'],
                    count=col_data['count'],
                ))
                res = {
                    'title': col_data.get('title'),
                    'uploader': col_data.get('uploader') or f"{col_data['platform'].capitalize()} Music",
                    'duration': 0,
                    'thumbnail': col_data.get('thumbnail_url'),
                    'entries': col_data.get('entries', []),
                    '_max_res': "Audio Only (HQ)",
                    '_music_collection': col_data,
                    '_platform_info': platform_info,
                    'webpage_url': url
                }
                self._cache_metadata(url, res)
                return res

        # 2. Cek apakah tautan adalah Single Track Spotify atau Apple Music
        music_data = MusicLinkParser.parse(url)
        if music_data.get('is_music_link') and music_data.get('title'):
            self._ui_log(I18n.t(
                "log_music_track",
                platform=music_data['platform'].capitalize(),
                title=music_data['title'],
                artist=music_data.get('artist'),
            ))
            res = {
                'title': music_data.get('title'),
                'uploader': music_data.get('artist') or f"{music_data['platform'].capitalize()} Music",
                'duration': 0,
                'thumbnail': music_data.get('thumbnail_url'),
                '_max_res': "Audio Only (HQ)",
                '_music_data': music_data,
                '_platform_info': platform_info,
                'webpage_url': url
            }
            self._cache_metadata(url, res)
            return res

        if getattr(sys, 'frozen', False):
            ffmpeg_dir = sys._MEIPASS
        else:
            ffmpeg_dir = os.getcwd()

        ydl_opts = {
            'extract_flat': True,
            'skip_download': True,
            'ffmpeg_location': ffmpeg_dir,
            'socket_timeout': 6,
            'retries': 1,
            'extractor_retries': 1,
            'noplaylist': 'list=' not in url or 'watch?v=' in url,
            'no_warnings': True,
            'quiet': True,
        }
        try:
            with get_ydl_class()(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                if not info:
                    return None

                # Materialisasi generator entries (pada playlist) agar aman dipakai len() & cache
                if 'entries' in info and info['entries'] is not None and not isinstance(info['entries'], list):
                    info['entries'] = list(info['entries'])

                # Analisis resolusi maksimum yang tersedia
                max_height = 0
                formats = info.get('formats', [])
                for f in formats:
                    h = f.get('height')
                    if h and isinstance(h, int) and h > max_height:
                        max_height = h

                if not max_height and info.get('height'):
                    max_height = info.get('height')

                if max_height >= 2160:
                    max_res_str = "4K UHD"
                elif max_height >= 1440:
                    max_res_str = "2K QHD"
                elif max_height >= 1080:
                    max_res_str = "1080p FHD"
                elif max_height >= 720:
                    max_res_str = "720p HD"
                elif max_height > 0:
                    max_res_str = f"{max_height}p"
                elif platform_info["type"] == "audio":
                    max_res_str = "Audio HQ"
                else:
                    max_res_str = "Standard"

                info['_max_res'] = max_res_str
                info['_platform_info'] = platform_info
                self._cache_metadata(url, info)
                return info
        except Exception as e:
            self._ui_log(I18n.t("log_err_info", err=str(e)))
            return None

    def fetch_playlist_tracks(self, url: str) -> dict:
        """
        Mengekstrak daftar isi playlist/album secara datar (flat extraction) tanpa mendownload media.
        Mendukung YouTube, Spotify (Playlist & Album), dan Apple Music (Playlist & Album).
        """
        if not url.strip():
            return None

        # Fast-path untuk Spotify & Apple Music Playlist / Album
        if MusicLinkParser.is_collection_url(url):
            self._ui_log(I18n.t("log_pl_music_extract"))
            col = MusicLinkParser.parse_collection(url)
            if col and col.get("entries"):
                self._ui_log(I18n.t("log_pl_music_ok", count=col['count'], platform=col['platform'].capitalize()))
                return col
            return None

        if getattr(sys, 'frozen', False):
            ffmpeg_dir = sys._MEIPASS
        else:
            ffmpeg_dir = os.getcwd()

        ydl_opts = {
            'extract_flat': True,
            'skip_download': True,
            'ffmpeg_location': ffmpeg_dir,
            'socket_timeout': 10,
            'retries': 1,
            'extractor_retries': 1,
            'ignoreerrors': True,
        }
        try:
            self._ui_log(I18n.t("log_pl_analyzing"))
            with get_ydl_class()(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                if not info:
                    return None

                raw_entries = info.get('entries', [])
                clean_entries = []
                for idx, entry in enumerate(raw_entries, 1):
                    if not entry:
                        continue
                    entry_id = entry.get('id')
                    entry_url = entry.get('url')
                    if entry_url and not entry_url.startswith("http"):
                        entry_url = f"https://www.youtube.com/watch?v={entry_url}"
                    elif not entry_url and entry_id:
                        entry_url = f"https://www.youtube.com/watch?v={entry_id}"
                    
                    entry_title = entry.get('title') or f"Track #{idx}"
                    entry_duration = entry.get('duration') or 0
                    entry_uploader = entry.get('uploader') or entry.get('channel') or "Unknown"
                    clean_entries.append({
                        'index': idx,
                        'id': entry_id,
                        'title': entry_title,
                        'url': entry_url,
                        'duration': entry_duration,
                        'uploader': entry_uploader,
                    })

                self._ui_log(I18n.t("log_pl_ok", count=len(clean_entries)))
                return {
                    'title': info.get('title', 'YouTube Playlist'),
                    'uploader': info.get('uploader') or info.get('channel') or 'YouTube Playlist',
                    'count': len(clean_entries),
                    'entries': clean_entries,
                }
        except Exception as e:
            self._ui_log(I18n.t("log_pl_err", err=str(e)))
            return None

    def _inject_mutagen_metadata(self, file_path: str, title: str, artist: str, thumb_url: str, embed_meta: bool, embed_thumb: bool, album: str = None):
        """
        Penyuntik metadata menggunakan Mutagen (Pure Python) yang dijamin bekerja mulus di dalam format .exe.
        """
        try:
            if not os.path.exists(file_path):
                self._ui_log(I18n.t("log_mutagen_not_found", path=file_path))
                return

            # Inisialisasi Tag ID3 pada file MP3
            try:
                audio = MP3(file_path, ID3=ID3)
            except ID3NoHeaderError:
                audio = MP3(file_path)
                audio.add_tags()
                audio.save()
                audio = MP3(file_path, ID3=ID3)

            # 1. Suntik Teks Metadata (Judul, Artis, Album)
            if embed_meta:
                self._ui_log(I18n.t("log_mutagen_tags"))
                clean_title = title if title else os.path.splitext(os.path.basename(file_path))[0]
                clean_album = album if (album and str(album).strip()) else clean_title

                audio.tags.add(TIT2(encoding=3, text=clean_title))    # Judul
                audio.tags.add(TPE1(encoding=3, text=artist))       # Artis / Uploader
                audio.tags.add(TALB(encoding=3, text=clean_album))    # Album Dinamis

            # 2. Suntik Cover Art Menggunakan Konversi JPEG murni
            if embed_thumb and thumb_url:
                self._ui_log(I18n.t("log_mutagen_cover"))
                headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
                res = requests.get(thumb_url, headers=headers, timeout=10)
                
                if res.status_code == 200:
                    img_data = BytesIO(res.content)
                    with Image.open(img_data) as img:
                        if img.mode in ("RGBA", "P", "LA"):
                            img = img.convert("RGB")
                        
                        output_buffer = BytesIO()
                        img.save(output_buffer, format="JPEG", quality=90)
                        jpeg_bin_data = output_buffer.getvalue()

                    audio.tags.add(APIC(
                        encoding=3,
                        mime="image/jpeg",
                        type=3,  # 3 = Front Cover
                        desc=u"Front Cover",
                        data=jpeg_bin_data
                    ))
                    self._ui_log(I18n.t("log_mutagen_cover_ok"))

            # Simpan paksa menggunakan ID3v2.3 (sangat kompatibel dengan Windows Explorer & Pemutar Musik)
            audio.save(v2_version=3)
            self._ui_log(I18n.t("log_mutagen_ok"))
        except Exception as e:
            self._ui_log(I18n.t("log_mutagen_err", err=str(e)))

    def download(
        self, 
        url: str, 
        output_dir: str, 
        format_type: str, 
        quality_setting: str, 
        embed_meta: bool, 
        embed_thumb: bool, 
        use_archive: bool = True,
        normalize_audio: bool = None,
        override_meta: dict = None,
        download_subtitles: bool = False,
        subtitle_lang: str = "id",
        subtitle_mode: str = "both",
    ):
        """
        Proses download yt-dlp multi-format (MP3, MP4) dengan muxer FFmpeg,
        kontrol resolusi adaptif (4K s/d 360p), multi-threaded fragment downloads (Turbo 4x),
        Spotify/Apple Music matching (Single, Album, Playlist), subtitle video (Softsub + .SRT),
        dan penyeragaman audio EBU R128 loudnorm.
        """
        if not url.strip():
            self.last_error = I18n.t("log_url_empty")
            self._ui_log(I18n.t("log_url_empty"))
            return "failed"

        self.cancel_requested = False
        self.last_error = ""
        original_url = url.strip()
        target_url = original_url
        platform_info = PlatformHelper.detect(original_url)

        # Jika URL adalah Playlist/Album Spotify atau Apple Music -> unduh setiap trek berurutan
        if MusicLinkParser.is_collection_url(target_url) and not override_meta:
            col = MusicLinkParser.parse_collection(target_url)
            if col and col.get("entries"):
                col_title = re.sub(r'[<>:"/\\|?*]', "_", col.get("title") or "Music Playlist").strip() or "Music Playlist"
                sub_dir = os.path.join(output_dir, col_title)
                os.makedirs(sub_dir, exist_ok=True)
                entries = col["entries"]
                total = len(entries)
                self._ui_log(I18n.t("log_pl_start", total=total, platform=col['platform'].capitalize(), title=col['title']))
                succeeded = 0
                for idx, tr in enumerate(entries, 1):
                    if self.cancel_requested:
                        self._ui_log(I18n.t("log_pl_canceled"))
                        return "canceled"
                    self._ui_log(f"[Playlist {idx}/{total}] {tr.get('artist', '')} - {tr.get('title', '')}")
                    if self.progress_callback:
                        self.progress_callback({
                            'percentage': (idx - 1) / total,
                            'speed': '0 KB/s',
                            'eta': '--:--',
                            'status': f"[{idx}/{total}] {tr.get('title', '')[:32]}"
                        })
                    st = self.download(
                        url=tr.get("url") or original_url,
                        output_dir=sub_dir,
                        format_type=format_type,
                        quality_setting=quality_setting,
                        embed_meta=embed_meta,
                        embed_thumb=embed_thumb,
                        use_archive=use_archive,
                        normalize_audio=normalize_audio,
                        override_meta=tr,
                        download_subtitles=False,
                    )
                    if st == "canceled":
                        return "canceled"
                    if st == "completed":
                        succeeded += 1
                self._ui_log(I18n.t("log_pl_done", ok=succeeded, total=total, title=col['title']))
                if self.progress_callback:
                    self.progress_callback({
                        'percentage': 1.0, 'speed': '0 KB/s', 'eta': '00:00', 'status': I18n.t("status_completed")
                    })
                return "completed" if succeeded > 0 else "failed"

        # Deteksi otomatis Spotify & Apple Music (Single Track atau override_meta dari Playlist)
        if override_meta and override_meta.get('search_query'):
            self._ui_log(I18n.t("log_music_target", title=override_meta.get('title'), artist=override_meta.get('artist', 'Unknown')))
            target_url = f"ytsearch1:{override_meta['search_query']}"
        else:
            music_data = MusicLinkParser.parse(target_url)
            if music_data.get('is_music_link') and music_data.get('search_query'):
                self._ui_log(I18n.t("log_music_convert", platform=music_data['platform'].capitalize()))
                self._ui_log(I18n.t("log_music_target", title=music_data['title'], artist=music_data.get('artist', 'Unknown')))
                target_url = f"ytsearch1:{music_data['search_query']}"
                if not override_meta:
                    override_meta = music_data

        self._ui_log(I18n.t("log_dl_start", url=target_url))
        
        naming_template = SettingsManager.get("naming_template", "{title}")
        
        if 'playlist' in target_url.lower() and not target_url.startswith("ytsearch"):
            is_playlist = True
            if naming_template == "{artist} - {title}":
                file_pattern = "%(uploader,creator,artist)s - %(title)s.%(ext)s"
            elif naming_template == "{title} [{id}]":
                file_pattern = "%(title)s [%(id)s].%(ext)s"
            elif naming_template == "{index}. {title}":
                file_pattern = "%(playlist_index)02d. %(title)s.%(ext)s"
            else:
                file_pattern = "%(title)s.%(ext)s"
            out_template = os.path.join(output_dir, '%(playlist_title)s', file_pattern)
        else:
            is_playlist = False
            if naming_template == "{artist} - {title}":
                file_pattern = "%(uploader,creator,artist)s - %(title)s.%(ext)s"
            elif naming_template == "{title} [{id}]":
                file_pattern = "%(title)s [%(id)s].%(ext)s"
            elif naming_template == "{index}. {title}":
                file_pattern = "%(title)s.%(ext)s"
            else:
                file_pattern = "%(title)s.%(ext)s"
            out_template = os.path.join(output_dir, file_pattern)

        if getattr(sys, 'frozen', False):
            ffmpeg_dir = sys._MEIPASS
        else:
            ffmpeg_dir = os.getcwd()

        postprocessors = []

        use_turbo = SettingsManager.get("turbo_speed", True)

        ydl_opts = {
            'outtmpl': out_template,
            'logger': MyYtdlpLogger(self.log_callback),
            'ffmpeg_location': ffmpeg_dir, 
            'progress_hooks': [self._my_progress_hook],
            'noplaylist': not is_playlist,
            'writethumbnail': False,      
            'embedmetadata': False,        
            'embedthumbnail': False,      
            'ignoreerrors': 'only_download',
            # Multi-Threaded Parallel Fragment Downloads
            'concurrent_fragment_downloads': 4 if use_turbo else 1,
            'buffersize': 1024 * 64,      # 64 KB buffer
            # Remote EJS challenge solver fallback agar selalu kompatibel dengan perubahan YouTube
            'remote_components': ['ejs:github'],
        }

        if use_turbo:
            ydl_opts['http_chunk_size'] = 10485760  # 10 MB HTTP chunk buffer

        # Normalisasi Volume Suara Otomatis (EBU R128 loudnorm)
        if normalize_audio is None:
            normalize_audio = SettingsManager.get("normalize_audio", False)

        if normalize_audio:
            self._ui_log(I18n.t("log_norm_on"))
            ydl_opts['postprocessor_args'] = {
                'ExtractAudio': ['-af', 'loudnorm=I=-16:TP=-1.5:LRA=11']
            }

        if use_archive:
            ydl_opts['download_archive'] = Config.ARCHIVE_FILE

        if format_type == "MP3":
            bitrate_map = {"Best Audio": "0", "320kbps": "320", "256kbps": "256", "192kbps": "192", "128kbps": "128"}
            preferred_quality = bitrate_map.get(quality_setting, "0")
            
            ydl_opts['format'] = 'bestaudio/best'
            postprocessors.append({
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': preferred_quality,
            })
        else:
            # Format Video: MP4 (Standar Universal)
            ydl_opts['merge_output_format'] = "mp4"

            # Mapping resolusi video adaptif
            res_format_map = {
                "Best (4K/Max)": "bestvideo+bestaudio/best",
                "2160p (4K UHD)": "bestvideo[height<=2160]+bestaudio/best[height<=2160]/best",
                "1440p (2K QHD)": "bestvideo[height<=1440]+bestaudio/best[height<=1440]/best",
                "1080p (Full HD)": "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
                "720p (HD)": "bestvideo[height<=720]+bestaudio/best[height<=720]/best",
                "480p (SD)": "bestvideo[height<=480]+bestaudio/best[height<=480]/best",
                "360p": "bestvideo[height<=360]+bestaudio/best[height<=360]/best",
            }
            ydl_opts['format'] = res_format_map.get(quality_setting, "bestvideo+bestaudio/best")

            # Embed Metadata untuk file video container
            if embed_meta:
                postprocessors.append({'key': 'FFmpegMetadata'})

            # Opsi Subtitle Video (Softsub embed di .mp4 dan/atau file .srt terpisah)
            if download_subtitles:
                lang_map = {
                    "id": ["id", "id-orig"],
                    "en": ["en", "en-orig"],
                    "id,en": ["id", "en"],
                    "all": ["all"],
                }
                sub_langs = lang_map.get(subtitle_lang, ["id", "en"])
                sub_mode = subtitle_mode if subtitle_mode in ("embed", "srt", "both") else "both"

                ydl_opts['writesubtitles'] = True
                ydl_opts['writeautomaticsub'] = True
                ydl_opts['subtitleslangs'] = sub_langs
                ydl_opts['subtitlesformat'] = 'srt/vtt/best'

                self._ui_log(I18n.t("log_sub_on", langs=', '.join(sub_langs), mode=sub_mode))

                if sub_mode in ("srt", "both"):
                    postprocessors.append({
                        'key': 'FFmpegSubtitlesConvertor',
                        'format': 'srt',
                    })
                if sub_mode in ("embed", "both"):
                    postprocessors.append({
                        'key': 'FFmpegEmbedSubtitle',
                        'already_have_subtitle': (sub_mode == "both"),
                    })

        if postprocessors:
            ydl_opts['postprocessors'] = postprocessors

        try:
            with get_ydl_class()(ydl_opts) as ydl:
                info_dict = ydl.extract_info(target_url, download=True)

                def _record_entry(entry_obj):
                    if not entry_obj:
                        return
                    prepared = ydl.prepare_filename(entry_obj)
                    target_ext = ".mp3" if format_type == "MP3" else ".mp4"
                    final_path = os.path.splitext(prepared)[0] + target_ext
                    if not os.path.exists(final_path) and os.path.exists(prepared):
                        final_path = prepared

                    r_title = (override_meta.get('title') if override_meta else None) or entry_obj.get('title', 'Unknown Title')
                    r_artist = (override_meta.get('artist') if override_meta else None) or entry_obj.get('uploader') or entry_obj.get('channel') or 'Unknown Artist'
                    r_thumb = (override_meta.get('thumbnail_url') if override_meta else None) or entry_obj.get('thumbnail', None)
                    r_album = (override_meta.get('album') if override_meta else None) or entry_obj.get('album', None)

                    if format_type == "MP3":
                        self._inject_mutagen_metadata(
                            file_path=final_path,
                            title=r_title,
                            artist=r_artist,
                            thumb_url=r_thumb,
                            embed_meta=embed_meta,
                            embed_thumb=embed_thumb,
                            album=r_album
                        )

                    # Catat ke Riwayat Unduhan Lengkap
                    if os.path.exists(final_path):
                        HistoryManager.add_entry(
                            title=r_title,
                            artist=r_artist,
                            platform=platform_info.get('name', 'Web Media'),
                            format_type=format_type,
                            quality=quality_setting,
                            file_path=final_path,
                            url=entry_obj.get('webpage_url') or original_url,
                            has_subtitles=(download_subtitles and format_type != "MP3"),
                        )

                if info_dict:
                    if format_type == "MP3":
                        self._ui_log(I18n.t("log_mp3_meta"))
                    if 'entries' in info_dict and info_dict['entries']:
                        for entry in info_dict['entries']:
                            _record_entry(entry)
                    else:
                        _record_entry(info_dict)

            self._ui_log(I18n.t("log_dl_done"))
            if self.progress_callback:
                self.progress_callback({
                    'percentage': 1.0, 'speed': '0 KB/s', 'eta': '00:00', 'status': I18n.t("status_completed")
                })
            return "completed"
        except Exception as e:
            if self.cancel_requested or "dibatalkan" in str(e).lower():
                self.last_error = ""
                self._ui_log(I18n.t("log_dl_canceled"))
                if self.progress_callback:
                    self.progress_callback({
                        'percentage': 0.0, 'speed': '0 KB/s', 'eta': '00:00', 'status': I18n.t("status_canceled")
                    })
                return "canceled"
            else:
                self.last_error = str(e)
                self._ui_log(I18n.t("log_dl_err", err=str(e)))
                if self.progress_callback:
                    self.progress_callback({
                        'percentage': 0.0, 'speed': '0 KB/s', 'eta': '00:00', 'status': I18n.t("status_failed")
                    })
                return "failed"

class MyYtdlpLogger:
    def __init__(self, log_callback):
        self.log_callback = log_callback
    def debug(self, msg):
        cleaned = clean_ansi(msg)
        if cleaned and "[download]" not in cleaned:
            self.log_callback(f"[yt-dlp] {cleaned}")
    def info(self, msg):
        cleaned = clean_ansi(msg)
        if cleaned:
            self.log_callback(f"[yt-dlp] {cleaned}")
    def warning(self, msg):
        cleaned = clean_ansi(msg)
        if cleaned:
            self.log_callback(f"[Warning] {cleaned}")
    def error(self, msg):
        cleaned = clean_ansi(msg)
        if not cleaned:
            return
        if "subtitles" in cleaned.lower() or "429" in cleaned:
            self.log_callback(I18n.t("log_sub_warn", msg=cleaned))
        else:
            self.log_callback(f"[Error] {cleaned}")