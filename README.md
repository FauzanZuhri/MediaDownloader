<div align="center">

![MediaDownloader Banner](assets/logo_banner.png)

# MediaDownloader `v2.1.0`
**Universal Media Downloader & Offline Studio untuk Windows**

[![Version](https://img.shields.io/badge/Version-v2.1.0-FF5430)](https://github.com/FauzanZuhri/MediaDownloader/releases)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-181618?logo=windows&logoColor=white)](https://github.com/FauzanZuhri/MediaDownloader)
[![Python](https://img.shields.io/badge/Python-3.12-FF8C3B?logo=python&logoColor=white)](https://www.python.org/)
[![GUI](https://img.shields.io/badge/GUI-CustomTkinter-222228)](https://github.com/TomSchimansky/CustomTkinter)
[![Engine](https://img.shields.io/badge/Engine-yt--dlp%20%7C%20FFmpeg-FF5430?logo=youtube&logoColor=white)](https://github.com/yt-dlp/yt-dlp)
[![License](https://img.shields.io/badge/License-MIT-F5B942.svg)](LICENSE)

*Aplikasi desktop modern yang cepat, ringan, dan bebas iklan untuk mengunduh audio maupun video berkualitas tinggi (hingga 4K UHD) dari berbagai platform global — lengkap dengan subtitle, metadata ID3v2.3, riwayat lokal, dan auto-updater.*

</div>

---

## 🌟 Sorotan Fitur Utama

### 🌐 1. Dukungan Multi-Platform Universal & Playlist Musik
- **Spotify & Apple Music (Single, Album, & Playlist):** Ekstraksi daftar trek penuh dari tautan single track, album, maupun playlist Spotify & Apple Music tanpa memerlukan API key, lalu dicocokkan ke audio berkualitas tinggi lengkap dengan tag ID3v2.3 dan Cover Art asli.
- **YouTube, TikTok, Instagram Reels, SoundCloud, Bandcamp, X (Twitter), Facebook, Pinterest, Bilibili, & Vimeo:** Deteksi platform otomatis dengan badge sumber media dan adaptasi format cerdas (MP3 untuk platform musik, MP4 untuk video sosial).

### 🎬 2. Video 4K UHD, Subtitle Video, & Audio Kualitas Studio
- **Video Hingga 4K 60fps (MP4):** Pilihan resolusi lengkap dari 360p, 480p, 720p HD, 1080p FHD, 1440p (2K), hingga 2160p (4K UHD) dengan FFmpeg muxer otomatis.
- **Opsi Subtitle Video (Softsub + `.SRT`):** Khusus mode Video (MP4), pilih bahasa (`Indonesia`, `English`, `ID + EN`, `Semua Bahasa`) dan mode penyimpanan: ditanam sebagai **Softsub di dalam `.mp4`**, disimpan sebagai **file `.srt` terpisah**, atau **keduanya**.
- **High-Bitrate MP3 & Normalisasi EBU R128:** Ekstraksi audio hingga 320 kbps dengan opsi penyeragaman volume suara standar penyiaran (`loudnorm`) dan penandaan metadata ID3v2.3 via Mutagen.

### 📋 3. Batch Queue & Pemilih Trek Playlist Interaktif
- **Kontrol Lengkap di Batch Queue:** Masukkan banyak tautan sekaligus (multi-baris atau import `.txt`) lengkap dengan opsi mandiri untuk **Metadata/Tags**, **Cover Art**, **Skip Archive**, **Normalisasi EBU R128**, dan **Subtitle Video**.
- **Interactive Playlist Selector:** Pilih trek tertentu dari playlist YouTube, Spotify, maupun Apple Music dengan pencarian cepat, *Pilih Semua*, *Batalkan*, dan *Balikkan* sebelum dimasukkan ke antrean.
- **Turbo Multi-Threaded Engine:** Akselerasi unduhan fragmen paralel (4 koneksi simultan).

### 📜 4. Riwayat Unduhan Lengkap & Arsip Anti-Duplikasi
- **Riwayat Unduhan Kaya Metadata (`download_history.json`):** Mencatat judul, artis, platform, format, kualitas, ukuran file, indikator subtitle (`CC`), dan waktu unduh — dilengkapi tombol **▶ Buka File**, **📂 Buka Folder** (langsung menyorot file di Explorer), pencarian, dan ekspor `.txt`/`.json`.
- **Arsip ID (`download_archive.txt`):** Mencegah media yang sama terunduh berulang kali secara otomatis.

### 🔄 5. Hybrid Auto-Updater, Multi-Bahasa, & Integrasi Windows
- **Notifier Update Otomatis:** Memeriksa pembaruan **engine `yt-dlp`** (PyPI) dan **rilis aplikasi terbaru** (GitHub Releases) saat startup. Pada versi `.exe`, `yt-dlp` & `yt-dlp-ejs` dapat diperbarui langsung melalui mekanisme `.whl` override lokal tanpa perlu rebuild aplikasi.
- **Dukungan Multi-Bahasa (`🇮🇩 Bahasa Indonesia` / `🇬🇧 English`):** Seluruh antarmuka, preset penamaan file, dan Activity Console berubah seketika saat bahasa diganti di Pengaturan.
- **Background Clipboard Monitor & System Tray:** Deteksi otomatis tautan media dari clipboard Windows serta dukungan *Minimize to System Tray*.

---

## 🖥️ Tab Antarmuka

| Tab Navigasi | Fungsi Utama |
| :--- | :--- |
| **📥 Quick Downloader** | Unduh cepat satu tautan / playlist dengan Live Preview 16:9, opsi subtitle video, dan Multi-Stage Progress Stepper. |
| **📋 Batch Queue** | Antrean unduhan massal dengan opsi metadata, cover art, normalisasi, archive, dan subtitle mandiri. |
| **📁 Riwayat & Arsip** | Dua tampilan: **Riwayat Unduhan** (buka file/folder langsung) dan **Arsip ID (`yt-dlp`)**. |
| **⚙️ Pengaturan** | Bahasa, tema Dark/Light, folder default, format penamaan file, performa engine, integrasi sistem, updater, & info aplikasi. |

---

## 🚀 Panduan Penggunaan Cepat (Pengguna Windows)

Tidak memerlukan instalasi Python maupun FFmpeg tambahan.

1. Unduh paket rilis terbaru (`MediaDownloader-v2.1.0-windows-x64.zip`) dari halaman **[Releases](https://github.com/FauzanZuhri/MediaDownloader/releases)**.
2. Ekstrak file `.zip` ke folder pilihan Anda.
3. Jalankan **`MediaDownloader.exe`**.
4. Tempel tautan media favorit Anda dan klik **Unduh Sekarang**!

---

## 🛠️ Panduan Pengembangan (Developer Guide)

### Prasyarat Sistem
- **Python 3.12+**
- **Windows 10 / 11**
- **`ffmpeg.exe`** (dan opsional `upx.exe` untuk kompresi biner saat build release) di direktori utama proyek

### Struktur Proyek

```text
MediaDownloader/
├── assets/                   # Aset visual & ikon resmi
│   ├── icon.ico              # Ikon multi-size Windows (16px - 256px)
│   ├── icon.png              # Ikon transparan resolusi tinggi (512x512)
│   └── logo_banner.png       # Banner visual resmi untuk README & rilis
│
├── core/                     # Engine & logika backend
│   ├── archive_manager.py    # Manajemen arsip anti-duplikasi (download_archive.txt)
│   ├── config.py             # Konfigurasi aplikasi, versi, tema, & path
│   ├── downloader.py         # Wrapper yt-dlp, FFmpeg muxer, subtitle, & Mutagen
│   ├── history_manager.py    # Penyimpanan riwayat unduhan lengkap (JSON)
│   ├── i18n.py               # Sistem terjemahan Multi-Bahasa (ID / EN)
│   ├── platform_helper.py    # Detektor platform media universal
│   ├── queue_manager.py      # Manajer antrean Batch Queue
│   ├── settings.py           # Persistensi pengaturan pengguna (settings.json)
│   ├── spotify_parser.py     # Parser single track, album, & playlist Spotify/Apple Music
│   ├── tray_manager.py       # Integrasi Windows System Tray (pystray)
│   └── updater.py            # Hybrid updater yt-dlp (.whl/pip) & GitHub Releases checker
│
├── ui/                       # Antarmuka grafis CustomTkinter
│   ├── components.py         # Preview Card 16:9, Progress Stepper, & Activity Console
│   ├── main_window.py        # Window utama, navbar, update notifier, & seluruh tab
│   └── playlist_modal.py     # Modal pemilih trek playlist interaktif
│
├── main.py                   # Entry point aplikasi (termasuk loader engine_override)
├── MediaDownloader.spec      # Konfigurasi build PyInstaller
├── build_release.py          # Skrip build .exe & paket distribusi .zip otomatis
├── generate_assets.py        # Generator icon.ico & logo_banner.png dari icon.png
├── file_version_info.txt     # Metadata versi Windows untuk MediaDownloader.exe
├── requirements.txt          # Daftar dependensi Python
└── README.md                 # Dokumentasi proyek
```

### Menjalankan dari Source Code

```bash
git clone https://github.com/FauzanZuhri/MediaDownloader.git
cd MediaDownloader
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### 📦 Build Executable (`.exe`) & Release ZIP

Cukup jalankan skrip build resmi:

```bash
python build_release.py
```

Output akan tersedia di:
- `dist/MediaDownloader/MediaDownloader.exe`
- `dist/MediaDownloader-v2.1.0-windows-x64.zip`

---

## 🧰 Teknologi yang Digunakan

| Komponen | Teknologi | Keterangan |
| :--- | :--- | :--- |
| **GUI Framework** | CustomTkinter | Antarmuka modern Dark/Light adaptif |
| **Download Core** | `yt-dlp[default]` + `yt-dlp-ejs` | Engine ekstraksi media & JS challenge solver |
| **Media Processing** | FFmpeg | Konversi MP3, muxing 4K MP4, softsub/SRT, & normalisasi EBU R128 |
| **Metadata Tagging** | Mutagen | Penulisan tag ID3v2.3 & Cover Art JPEG |
| **Image Processing** | Pillow (PIL) | Pemrosesan thumbnail & aset visual |
| **System Tray** | Pystray | Integrasi tray notifikasi Windows |

---

## 🤝 Kontribusi

Kontribusi, saran fitur, dan laporan bug sangat disambut:
1. **Fork** repository ini dan buat branch fitur (`git checkout -b fitur-baru`).
2. **Commit** perubahan Anda dan buka **Pull Request**.
3. Laporkan kendala atau ide fitur di halaman **[Issues](https://github.com/FauzanZuhri/MediaDownloader/issues)**.

<div align="center">

Dibuat dengan ❤️ untuk kemudahan akses media berkualitas tinggi.  
**Jangan lupa berikan ⭐ jika aplikasi ini bermanfaat bagi Anda!**

</div>
