# KILLER WIFI

**Dashboard Wi-Fi bergaya Mr Robot untuk Termux (dan Linux) — deteksi Wi-Fi yang terhubung, scan jaringan sekitar, audit keamanan defensif, ping, cek IP publik, dan monitor sinyal.**

```
[ fsociety ] initializing payload...
> mounting /dev/sda1        [OK]
> bypassing firewall        [████████████░░░░░░] 68%
> decrypting keys...        [ERR_RETRY]
> retry decrypting keys...  [OK]
> payload ready.
       ┌─[ AUTO-DETECT ]─────────────────┐
       │  ··   ●    ·········   ●    ··  │
       │··· · ····· · · ◉████████████████│
       │  ··     ●  ·······░░░░░▒▒▒▒▒▒▒  │
       └─────────────────────────────────┘
     TARGET: fsociety_5G // 192.168.1.42  ████████████ 100%
                   MR ROBOT // [ fsociety ] // HELLO, FRIEND.
                KILLER WIFI // NETWORK RECON & DIAGNOSTIC SUITE
```

> ## Baca ini dulu: batas aman
>
> - **Semua baris boot hanyalah animasi fiktif.** KILLER WIFI tidak me-mount disk, tidak mem-bypass firewall, tidak mendekripsi kunci, dan tidak menyadap apa pun.
> - Tool ini **hanya diagnostik dan audit defensif**: membaca info koneksi, memindai jaringan di sekitar lewat API sistem, menguji latensi/DNS, dan mengambil IP publik.
> - **Tidak ada** deauth, jammer, cracking password, packet injection, port scanning agresif, capture handshake, atau bypass keamanan.
> - Gunakan hanya di jaringan milikmu sendiri atau yang jelas diizinkan. Audit di sini bersifat indikatif dan **bukan uji penetrasi**.
> - Semua kode sumber terbuka (MIT) dan hanya memakai Python standard library — tanpa `pip install`.

---

## Fitur

| Menu | Aksi | Yang dilakukan |
|---|---|---|
| — | Dashboard | Langsung menampilkan target Wi-Fi yang terhubung: status, SSID, BSSID, IP lokal, gateway, interface, sinyal, keamanan, link speed/frekuensi |
| `1` | Info lengkap Wi-Fi | Laporan koneksi dalam kotak + semua catatan penting |
| `2` | Scan sekitar | Animasi radar saat TTY, lalu memindai jaringan di sekitar via `termux-wifi-scaninfo` (fallback `nmcli`), urut sinyal terkuat, menandai jaringan yang sedang terhubung |
| `3` | Audit keamanan | Audit defensif: enkripsi, kualitas sinyal, respons gateway, resolusi DNS, skor + grade A–E |
| `4` | Ping & latensi | 3 paket ke gateway, `1.1.1.1`, `8.8.8.8`: min/avg/max/loss; ICMP dengan fallback TCP bila `ping` tidak diizinkan |
| `5` | IP publik | Permintaan HTTPS ke `https://ipinfo.io/json` (hanya saat menu ini dipilih) |
| `6` | Monitor sinyal | Update RSSI/% real-time; `q`/`Esc`/`Ctrl+C` untuk berhenti |
| `7` | Bantuan/izin | Panduan Termux:API, izin Lokasi, dan batas aman |
| `0` | Keluar | Menutup sesi (juga menerima `q`, `quit`, `exit`, `keluar`) |

Tombol **Enter kosong** me-refresh dashboard.

### Boot screen

- Terminal TTY interaktif (default): welcome screen diketik, spinner `mounting /dev/sda1`, progress `bypassing firewall` berhenti di **68%** lalu selesai, `decrypting keys...` gagal `[ERR_RETRY]` lalu retry `[OK]`, matrix rain, **auto-detect radar sweep** yang berakhir di target Wi-Fi terhubung (mis. `TARGET: fsociety_5G // 192.168.1.42` atau `wlan0 // 192.168.1.98`; tanpa target: `TARGET READY`), glitch reveal **MR ROBOT**, lalu glitch reveal **KILLER WIFI** dengan ASCII art — baru masuk dashboard.
- Menu `2` (Scan sekitar) di TTY menampilkan animasi radar `[ SCAN ]` dan progress bar sebelum tabel hasil scan; di pipa/non-TTY langsung mencetak hasil tanpa animasi.
- `--fast`: boot versi statis (log + ASCII art yang sama, tanpa animasi/radar).
- `--skip-boot`: langsung ke dashboard.
- Pipa/non-TTY atau `TERM=dumb`: otomatis memakai boot statis.
- `--no-color` di TTY: animasi tetap jalan, warna dilepas, matrix rain dilewati.
- `--info` dan `--json` tidak pernah menampilkan boot.

### Deteksi koneksi berlapis

KILLER WIFI menggabungkan beberapa sumber data agar tetap berguna walau tidak semua tool terpasang:

1. `termux-wifi-connectioninfo` — SSID, BSSID, RSSI, link speed, frekuensi (butuh Termux:API + izin Lokasi).
2. `ip route` / seluruh routing table / `ip addr` — gateway, interface, IP lokal, termasuk pemilihan rute default lewat interface wireless di antara beberapa tabel rute.
3. `/proc/net/route` + `/proc/net/wireless`, `ifconfig` — fallback gateway, IP, RSSI di Linux/Android.
4. `iwgetid`, `iw dev <iface> link`, `nmcli` — fallback SSID, RSSI, BSSID, keamanan, link speed.

Jika koneksi hanya lewat **data seluler** (`rmnet*`, `ccmni*`, `pdp*`, `wwan*`, dll.), interface itu tidak dianggap target Wi-Fi dan dashboard memberi catatan.

### Audit keamanan (defensif)

- Skor mulai 100, dikurangi pelanggaran: WPA lama, WEP, jaringan terbuka, sinyal lemah, gateway tidak merespons, DNS gagal.
- Grade: **A** ≥ 90, **B** ≥ 75, **C** ≥ 60, **D** ≥ 40, **E** < 40.
- Jika data keamanan belum terbaca (mis. tanpa Termux:API/izin Lokasi), laporan ditandai **provisional** dan skor dibatasi **≤ 60 (C)**.
- Jika hanya sinyal belum terbaca, skor dibatasi **≤ 85 (B)**.
- Dengan data lengkap dan jaringan WPA2/WPA3 yang sehat: skor 100 (A).

---

## Instalasi di Termux

Gunakan Termux dari **F-Droid** atau rilis GitHub (versi Play Store sudah usang).

```bash
pkg update && pkg install -y python git
git clone https://github.com/zexpzep-beep/WifiKillerZevxxx.git
cd killer-wifi
bash install.sh
killer-wifi
```

`install.sh` tidak menjalankan `pkg install`; ia hanya membuat pembungkus `killer-wifi` di `$PREFIX/bin` yang memanggil repo ini. Tanpa installer pun bisa:

```bash
python3 killer_wifi.py
```

### Agar SSID, RSSI, dan scan terbaca (Termux:API)

1. Pasang aplikasi **Termux:API** dari F-Droid (versinya harus cocok dengan aplikasi Termux).
2. Di Termux:
   ```bash
   pkg install -y termux-api
   ```
3. Beri izin **Lokasi** untuk **Termux** dan **Termux:API** lewat Setelan Android → Aplikasi → Izin. Alternatif lewat `adb`/Termux:
   ```bash
   pm grant com.termux android.permission.ACCESS_FINE_LOCATION
   pm grant com.termux.api android.permission.ACCESS_FINE_LOCATION
   ```
   (Opsional; jika gagal atau Android 13+ meminta izin tambahan, gunakan menu Setelan. Beberapa perangkat juga perlu mengizinkan "Perangkat di sekitar"/Nearby Wi-Fi.)
4. Aktifkan **Location/GPS** di Android.
5. Uji:
   ```bash
   termux-wifi-connectioninfo
   termux-wifi-scaninfo
   ```

Android 10+ membatasi SSID, RSSI, dan hasil scan tanpa izin Lokasi — ini aturan sistem, bukan bug. Tanpa Termux:API, KILLER WIFI tetap mendeteksi IP lokal, gateway, interface, ping, IP publik, dan audit dasar; SSID/RSSI/scan tidak tersedia dan laporan audit ditandai provisional.

Jika `ip` tidak ditemukan: `pkg install iproute2` (tool juga punya fallback `ifconfig`/`/proc`).

---

## Instalasi di Linux

```bash
sudo apt install python3 git        # opsional: iproute2, iputils-ping, network-manager, wireless-tools
git clone https://github.com/<USERNAME>/killer-wifi.git
cd killer-wifi
bash install.sh                     # memasang ~/.local/bin/killer-wifi
export PATH="$HOME/.local/bin:$PATH"
killer-wifi --info
```

Di Linux, `nmcli` dipakai untuk scan jaringan sekitar (jika NetworkManager terpasang), `iw`/`iwgetid` untuk SSID/RSSI, dan `/proc/net/wireless` untuk sinyal.

---

## Cara pakai

```text
killer-wifi                       # boot animasi penuh + dashboard (di TTY)
killer-wifi --fast                # boot statis tanpa animasi
killer-wifi --skip-boot           # langsung dashboard
killer-wifi --demo                # data simulasi, tidak menyentuh jaringan nyata
killer-wifi --no-color            # tanpa ANSI color
killer-wifi --info                # cetak laporan koneksi lalu keluar
killer-wifi --json                # cetak info Wi-Fi sebagai JSON lalu keluar
killer-wifi --version             # KILLER WIFI 1.1.0
```

Tanpa installer, ganti `killer-wifi` dengan `python3 killer_wifi.py`.

Contoh:

```bash
python3 killer_wifi.py --demo --fast        # pratinjau tampilan dengan data simulasi
python3 killer_wifi.py --demo --skip-boot   # langsung ke dashboard demo
python3 killer_wifi.py --info --no-color    # laporan bersih untuk dokumentasi
python3 killer_wifi.py --json | python3 -m json.tool
```

`--json` menghasilkan:

```json
{
  "connected": true,
  "ssid": "fsociety_5G",
  "bssid": "DE:AD:BE:EF:13:37",
  "ip": "192.168.1.42",
  "gateway": "192.168.1.1",
  "interface": "wlan0",
  "rssi": -57,
  "signal_percent": 86,
  "link_speed_mbps": 433,
  "frequency_mhz": 5180,
  "security": "WPA2/WPA3",
  "source": "demo",
  "notes": [
    "Mode demo: seluruh data adalah simulasi, bukan jaringan nyata."
  ]
}
```

### Variabel lingkungan

| Variabel | Efek |
|---|---|
| `NO_COLOR` | Standar umum: jika diset, warna ANSI dimatikan |
| `KILLER_WIFI_BIN_DIR` | Mengarahkan `install.sh` ke folder lain, mis. `KILLER_WIFI_BIN_DIR="$HOME/bin" bash install.sh` |
| `TERM=dumb` | Boot otomatis statis, warna mati |

`install.sh` menolak menimpa file `killer-wifi` yang bukan buatannya, dan tidak pernah menjalankan `pkg`/`apt`/`sudo`.

---

## Tampilan dashboard (demo)

```text
╔══════════════════════════════════════════════════════════════════════════════╗
║ KILLER WIFI // fsociety network recon suite                                  ║
║ "Hello, friend."  MODE: DEMO                                                 ║
╚══════════════════════════════════════════════════════════════════════════════╝
┌──────────────────────────────────────────────────────────────────────────────┐
│ ▸ TARGET TERHUBUNG                                                           │
│   [DEMO] Data simulasi — bukan jaringan nyata.                               │
│   STATUS    : ● ONLINE                                                       │
│   SSID      : fsociety_5G                                                    │
│   BSSID     : DE:AD:BE:EF:13:37                                              │
│   IP LOKAL  : 192.168.1.42                                                   │
│   GATEWAY   : 192.168.1.1                                                    │
│   INTERFACE : wlan0                                                          │
│   SINYAL    : █████████░ 86% (-57 dBm) SANGAT KUAT                           │
│   KEAMANAN  : WPA2/WPA3                                                      │
│   LINK      : 433 Mbps @ 5180 MHz                                            │
└──────────────────────────────────────────────────────────────────────────────┘

  ──[ TOOLS ]───────────────────────────────────────────────────────────────────
  [1] Info Wi-Fi                          [2] Scan sekitar
  [3] Audit keamanan                      [4] Ping & latensi
  [5] IP publik                           [6] Monitor sinyal
  [7] Bantuan/izin                        [0] Keluar
  killer-wifi >
```

Tampilan menyesuaikan lebar terminal: pada terminal sempit, tabel scan dan menu berubah menjadi satu kolom, dan ASCII art memakai varian yang muat.

---

## Pengujian

```bash
python3 -m compileall -q killerwifi killer_wifi.py
python3 -m unittest discover -s tests -t . -v
bash tests/smoke.sh
```

- **Unit test** (`tests/`, tanpa dependensi): parser Termux:API/nmcli/iw/ip/proc, deteksi Wi-Fi dengan sistem palsu (termasuk kasus data seluler, rute wireless di tabel lain, izin gagal), scan & pencocokan jaringan, ping + fallback TCP, audit & pembatasan skor, mock `ipinfo.io`, lebar semua layar, boot statis/animasi, animasi radar sweep + label target auto-detect, pemulihan cursor saat `KeyboardInterrupt`, menu interaktif (termasuk radar scan di TTY), dan CLI.
- **Smoke test** (`tests/smoke.sh`): menjalankan CLI asli dengan `--demo`/`--json`, menu pipa semua aksi, dan — bila `script` (util-linux) serta `timeout` tersedia — boot animasi TTY nyata dalam mode tanpa warna dan berwarna, termasuk radar auto-detect dan radar scan.
- **CI**: `.github/workflows/tests.yml` menjalankan compile, unit test, dan smoke test di Python 3.9 & 3.12.

---

## Publikasi ke GitHub

Repo lokal ini disiapkan di branch `main`. Karena belum ada commit/push otomatis, lakukan dari komputermu setelah mengganti `<USERNAME>`:

```bash
cd killer-wifi
git init -b main                  # lewati jika sudah diinisialisasi
git add .
git commit -m "Initial commit: KILLER WIFI"
git remote add origin https://github.com/<USERNAME>/killer-wifi.git
git push -u origin main
```

Lalu clone dari Termux seperti pada bagian [Instalasi di Termux](#instalasi-di-termux). Pastikan nama repo di URL clone sama dengan yang kamu buat.

---

## Pemecahan masalah

| Gejala | Penyebab & solusi |
|---|---|
| `SSID tidak terbaca` / `Location permission is required` | Pasang Termux:API + `pkg install termux-api`, beri izin Lokasi ke Termux dan Termux:API, aktifkan GPS, lalu uji `termux-wifi-connectioninfo` |
| Scan gagal / kosong | Pastikan izin Lokasi aktif; tunggu beberapa detik (Android membatasi frekuensi scan); di Linux pasang NetworkManager (`nmcli`) |
| `Pemindai tidak tersedia` | Termux:API belum terpasang, atau di Linux tidak ada `nmcli` |
| Hanya IP/gateway yang terbaca | Normal tanpa Termux:API; data itu didapat dari `ip`/`ifconfig`/`/proc` |
| Catatan "data seluler, bukan Wi-Fi" | Perangkat sedang memakai data seluler. Aktifkan Wi-Fi lalu refresh |
| `ip` tidak ditemukan | `pkg install iproute2`; fallback `ifconfig`/`/proc` tetap dicoba |
| Ping gagal semua | Coba TCP fallback otomatis; periksa koneksi internet; di Linux pasang `iputils-ping` |
| Warna tidak muncul | Cek `NO_COLOR`, `--no-color`, atau output bukan TTY |
| `killer-wifi: command not found` | Jalankan ulang `install.sh` di sesi Termux baru, atau tambahkan folder dari pesan installer ke `PATH`. Jika repo dipindah, jalankan ulang `install.sh` |
| Laporan audit provisional | Data keamanan/sinyal belum lengkap; lengkapi Termux:API + izin Lokasi, jalankan Scan lalu Audit lagi |

---

## Struktur proyek

```text
killer-wifi/
├── killer_wifi.py            # entrypoint CLI
├── killerwifi/
│   ├── app.py                # loop menu, monitor, argparse
│   ├── art.py                # ASCII art ANSI Shadow/Mini + fallback
│   ├── boot.py               # animasi & boot statis
│   ├── demo.py               # data simulasi
│   ├── fx.py                 # animasi radar sweep (auto-detect & scan)
│   ├── models.py             # dataclass & konversi RSSI
│   ├── netcheck.py           # ping, IP publik, audit defensif
│   ├── parsers.py            # parser output tool sistem
│   ├── screens.py            # renderer semua layar
│   ├── system.py             # wrapper eksekusi perintah (injectable)
│   ├── theme.py              # warna, layout, bar, helper ANSI
│   └── wifi.py               # deteksi & scan Wi-Fi
├── tests/                    # unit test + smoke.sh
├── install.sh                # pemasang perintah `killer-wifi`
├── .github/workflows/tests.yml
├── LICENSE                   # MIT
└── README.md
```

## Lisensi

MIT — lihat [LICENSE](LICENSE).
