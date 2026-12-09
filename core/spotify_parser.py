import re
import json
import html as html_lib
import requests
from typing import Optional, Dict, Any, List


def _parse_iso_duration(iso_str: str) -> int:
    """Mengonversi durasi ISO-8601 (mis. 'PT3M32S' atau 'PT1H2M5S') ke detik."""
    if not iso_str or not isinstance(iso_str, str):
        return 0
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_str.strip(), re.I)
    if not m:
        return 0
    hours = int(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    secs = int(m.group(3) or 0)
    return hours * 3600 + mins * 60 + secs


class MusicLinkParser:
    """
    Parser cerdas untuk tautan Spotify dan Apple Music (Single Track, Album, & Playlist).
    Mengekstrak judul, artis, album, cover art, dan daftar trek tanpa memerlukan API key resmi,
    lalu memetakan query pencarian ke YouTube Music / YouTube.
    """
    _HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        )
    }

    @staticmethod
    def is_collection_url(url: str) -> bool:
        """Memeriksa apakah URL adalah playlist atau album Spotify / Apple Music."""
        if not url:
            return False
        u = url.strip().lower()
        if "spotify.com" in u and ("/playlist/" in u or "/album/" in u):
            return True
        if "music.apple.com" in u:
            # Link Apple Music album dengan parameter ?i=<id> menunjuk ke 1 lagu spesifik
            if "/playlist/" in u:
                return True
            if "/album/" in u and "i=" not in u:
                return True
        return False

    @classmethod
    def parse_collection(cls, url: str) -> Optional[Dict[str, Any]]:
        """
        Mengekstrak daftar seluruh trek dari Playlist atau Album Spotify & Apple Music.
        Mengembalikan dict berformat seragam dengan fetch_playlist_tracks().
        """
        url = (url or "").strip()
        if not url:
            return None

        if "spotify.com" in url.lower():
            return cls._parse_spotify_collection(url)
        if "music.apple.com" in url.lower():
            return cls._parse_apple_collection(url)
        return None

    @classmethod
    def _parse_spotify_collection(cls, url: str) -> Optional[Dict[str, Any]]:
        m = re.search(r"spotify\.com/(?:intl-[a-z-]+/)?(playlist|album)/([a-zA-Z0-9]+)", url, re.I)
        if not m:
            return None
        kind = m.group(1).lower()
        item_id = m.group(2)

        embed_url = f"https://open.spotify.com/embed/{kind}/{item_id}"
        try:
            resp = requests.get(embed_url, headers=cls._HEADERS, timeout=10)
            if resp.status_code != 200:
                return None

            m_data = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', resp.text, re.S)
            if not m_data:
                return None

            payload = json.loads(m_data.group(1))
            entity = (
                payload.get("props", {})
                .get("pageProps", {})
                .get("state", {})
                .get("data", {})
                .get("entity", {})
            )
            if not entity:
                return None

            col_title = html_lib.unescape(str(entity.get("name") or f"Spotify {kind.capitalize()}")).strip()
            col_uploader = html_lib.unescape(str(entity.get("subtitle") or "Spotify")).strip()

            thumb_url = None
            cover_art = entity.get("coverArt") or {}
            sources = cover_art.get("sources") or []
            if sources and isinstance(sources, list):
                # Pilih resolusi tertinggi jika ada beberapa ukuran
                best_src = max(sources, key=lambda s: int(s.get("width") or 0))
                thumb_url = best_src.get("url")

            # Fallback thumbnail via oEmbed
            if not thumb_url:
                try:
                    oe = requests.get(f"https://open.spotify.com/oembed?url={url}", timeout=5)
                    if oe.status_code == 200:
                        thumb_url = oe.json().get("thumbnail_url")
                except Exception:
                    pass

            track_list = entity.get("trackList") or []
            entries: List[Dict[str, Any]] = []
            for idx, tr in enumerate(track_list, 1):
                if not isinstance(tr, dict):
                    continue
                t_title = html_lib.unescape(str(tr.get("title") or f"Track #{idx}")).strip()
                t_artist = html_lib.unescape(str(tr.get("subtitle") or col_uploader or "Unknown")).strip()
                # Spotify memakai non-breaking space (\xa0) di antara nama artis
                t_artist = t_artist.replace("\xa0", " ").strip()
                dur_ms = tr.get("duration") or 0
                dur_sec = int(dur_ms // 1000) if isinstance(dur_ms, (int, float)) and dur_ms > 0 else 0

                uri = str(tr.get("uri") or "")
                t_id = uri.split(":")[-1] if ":" in uri else f"sp_{item_id}_{idx}"
                t_url = f"https://open.spotify.com/track/{t_id}" if ":" in uri else url
                search_q = f"{t_artist} - {t_title} audio" if t_artist else f"{t_title} audio"

                entries.append({
                    "index": idx,
                    "id": t_id,
                    "title": t_title,
                    "artist": t_artist,
                    "uploader": t_artist,
                    "album": col_title if kind == "album" else col_title,
                    "duration": dur_sec,
                    "url": t_url,
                    "thumbnail_url": thumb_url,
                    "search_query": search_q,
                    "is_music_link": True,
                    "platform": "spotify",
                })

            if not entries:
                return None

            return {
                "title": col_title,
                "uploader": col_uploader,
                "platform": "spotify",
                "type": kind,
                "thumbnail_url": thumb_url,
                "count": len(entries),
                "entries": entries,
            }
        except Exception as e:
            print(f"[MusicLinkParser] Spotify collection error: {e}")
            return None

    @classmethod
    def _parse_apple_collection(cls, url: str) -> Optional[Dict[str, Any]]:
        kind = "playlist" if "/playlist/" in url.lower() else "album"
        try:
            resp = requests.get(url, headers=cls._HEADERS, timeout=10)
            if resp.status_code != 200:
                return None

            page_html = resp.text
            ld_blocks = re.findall(
                r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
                page_html,
                re.S | re.I,
            )

            data_obj = None
            for blob in ld_blocks:
                try:
                    parsed = json.loads(blob.strip())
                    if isinstance(parsed, dict) and parsed.get("@type") in ("MusicAlbum", "MusicPlaylist"):
                        data_obj = parsed
                        break
                except Exception:
                    continue

            if not data_obj:
                return None

            col_title = html_lib.unescape(str(data_obj.get("name") or f"Apple Music {kind.capitalize()}")).strip()

            # Ambil nama artis/pembuat koleksi
            col_uploader = "Apple Music"
            by_artist = data_obj.get("byArtist") or data_obj.get("author")
            if isinstance(by_artist, dict):
                col_uploader = html_lib.unescape(str(by_artist.get("name") or col_uploader)).strip()
            elif isinstance(by_artist, list) and by_artist:
                names = [str(a.get("name", "")) for a in by_artist if isinstance(a, dict) and a.get("name")]
                if names:
                    col_uploader = html_lib.unescape(", ".join(names)).strip()

            # Ambil thumbnail utama
            thumb_url = None
            img_field = data_obj.get("image")
            if isinstance(img_field, str):
                thumb_url = img_field
            elif isinstance(img_field, dict):
                thumb_url = img_field.get("url")
            if not thumb_url:
                m_img = re.search(r'<meta\s+property=["\']og:image["\']\s+content=["\'](.*?)["\']', page_html, re.I)
                if m_img:
                    thumb_url = m_img.group(1)

            raw_tracks = data_obj.get("tracks") or data_obj.get("track") or []
            entries: List[Dict[str, Any]] = []
            for idx, tr in enumerate(raw_tracks, 1):
                if not isinstance(tr, dict):
                    continue
                t_title = html_lib.unescape(str(tr.get("name") or f"Track #{idx}")).strip()

                t_artist = col_uploader
                tr_artist = tr.get("byArtist")
                if isinstance(tr_artist, dict) and tr_artist.get("name"):
                    t_artist = html_lib.unescape(str(tr_artist["name"])).strip()
                elif isinstance(tr_artist, list) and tr_artist:
                    names = [str(a.get("name", "")) for a in tr_artist if isinstance(a, dict) and a.get("name")]
                    if names:
                        t_artist = html_lib.unescape(", ".join(names)).strip()

                dur_sec = _parse_iso_duration(str(tr.get("duration") or ""))
                t_url = str(tr.get("url") or url)
                id_match = re.search(r"/(\d+)(?:\?|$)", t_url)
                t_id = id_match.group(1) if id_match else f"am_{idx}"

                t_thumb = thumb_url
                audio_obj = tr.get("audio")
                if isinstance(audio_obj, dict) and audio_obj.get("thumbnailUrl"):
                    t_thumb = audio_obj.get("thumbnailUrl")

                search_q = f"{t_artist} - {t_title} audio" if (t_artist and t_artist != "Apple Music") else f"{t_title} audio"

                entries.append({
                    "index": idx,
                    "id": t_id,
                    "title": t_title,
                    "artist": t_artist,
                    "uploader": t_artist,
                    "album": col_title,
                    "duration": dur_sec,
                    "url": t_url,
                    "thumbnail_url": t_thumb,
                    "search_query": search_q,
                    "is_music_link": True,
                    "platform": "apple",
                })

            if not entries:
                return None

            return {
                "title": col_title,
                "uploader": col_uploader,
                "platform": "apple",
                "type": kind,
                "thumbnail_url": thumb_url,
                "count": len(entries),
                "entries": entries,
            }
        except Exception as e:
            print(f"[MusicLinkParser] Apple Music collection error: {e}")
            return None

    @staticmethod
    def parse(url: str) -> Dict[str, Any]:
        url = url.strip()
        result = {
            'is_music_link': False,
            'platform': None,
            'type': 'track',  # track, album, playlist
            'title': None,
            'artist': None,
            'album': None,
            'thumbnail_url': None,
            'search_query': None,
            'original_url': url
        }

        if not url:
            return result

        if "spotify.com" in url:
            result['is_music_link'] = True
            result['platform'] = 'spotify'

            if "/track/" in url:
                result['type'] = 'track'
            elif "/album/" in url:
                result['type'] = 'album'
            elif "/playlist/" in url:
                result['type'] = 'playlist'

            try:
                # 1. Gunakan oEmbed API resmi Spotify (Legal & Tanpa Token)
                oembed_url = f"https://open.spotify.com/oembed?url={url}"
                resp = requests.get(oembed_url, timeout=7)
                if resp.status_code == 200:
                    data = resp.json()
                    result['title'] = html_lib.unescape(str(data.get("title") or "")).strip() or None
                    result['thumbnail_url'] = data.get("thumbnail_url")

                # 2. Ambil HTML publik untuk mendapatkan nama Artis & Album yang akurat
                headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
                page = requests.get(url, headers=headers, timeout=7)
                if page.status_code == 200:
                    page_html = page.text

                    m_title = re.search(
                        r'<title>(.*?)\s*[-–|]\s*(?:Song|song|single|album|music|podcast).*?by\s+(.*?)\s*\|\s*Spotify</title>',
                        page_html,
                        re.I,
                    )
                    if m_title:
                        result['title'] = html_lib.unescape(m_title.group(1)).strip()
                        result['artist'] = html_lib.unescape(m_title.group(2)).strip()
                    else:
                        m_simple = re.search(r'<title>(.*?)\s*\|\s*Spotify</title>', page_html, re.I)
                        if m_simple:
                            parts = html_lib.unescape(m_simple.group(1)).split(" - ")
                            if len(parts) >= 2:
                                result['title'] = parts[0].strip()
                                result['artist'] = parts[1].strip()

                    if not result['artist']:
                        m_og = re.search(r'<meta\s+property=["\']og:description["\']\s+content=["\'](.*?)["\']', page_html)
                        if m_og:
                            desc = html_lib.unescape(m_og.group(1))
                            parts = [p.strip() for p in desc.split("·")]
                            if len(parts) >= 2:
                                result['artist'] = parts[0]

            except Exception as e:
                print(f"[MusicLinkParser] Spotify error: {e}")

        elif "music.apple.com" in url:
            result['is_music_link'] = True
            result['platform'] = 'apple'
            if "/playlist/" in url:
                result['type'] = 'playlist'
            elif "/album/" in url and "i=" not in url:
                result['type'] = 'album'
            else:
                result['type'] = 'track'

            try:
                headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
                page = requests.get(url, headers=headers, timeout=7)
                if page.status_code == 200:
                    page_html = page.text
                    m_title = re.search(r'<title>(.*?)\s+by\s+(.*?)\s+(?:on|–|-)\s+Apple Music</title>', page_html, re.I)
                    if m_title:
                        result['title'] = html_lib.unescape(m_title.group(1)).strip()
                        result['artist'] = html_lib.unescape(m_title.group(2)).strip()
                    else:
                        m_og_t = re.search(r'<meta\s+property=["\']og:title["\']\s+content=["\'](.*?)["\']', page_html, re.I)
                        if m_og_t:
                            result['title'] = html_lib.unescape(m_og_t.group(1)).strip()

                    m_img = re.search(r'<meta\s+property=["\']og:image["\']\s+content=["\'](.*?)["\']', page_html, re.I)
                    if m_img:
                        result['thumbnail_url'] = m_img.group(1)
            except Exception as e:
                print(f"[MusicLinkParser] Apple Music error: {e}")

        if result['is_music_link'] and result['title']:
            if result['artist']:
                result['search_query'] = f"{result['artist']} - {result['title']} audio"
            else:
                result['search_query'] = f"{result['title']} audio"

        return result
