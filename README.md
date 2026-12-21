# Aplikasi Tabungan (Python)

Aplikasi pencatat tabungan bersama: **login**, **logout**, **uang masuk**, dan **uang keluar**,
lengkap dengan **lupa password**. Tiap transaksi mencatat **siapa yang menabung**, jadi
kelihatan masing-masing orang sudah mengumpulkan berapa. Data disimpan di SQLite, password di-hash
(PBKDF2-HMAC-SHA256 + salt), dan setiap pengguna hanya melihat transaksinya sendiri.

Tersedia tiga antarmuka dengan logika yang sama:

| Antarmuka | File | Perintah |
|---|---|---|
| **Web (browser)** | `web.py` | `python3 web.py` → buka http://127.0.0.1:8000 |
| Jendela (GUI, tkinter) | `main.py` | `python3 main.py` |
| Terminal (teks) | `cli.py` | `python3 cli.py` |

Tanpa library tambahan — hanya Python standar (tidak perlu Flask/Django). Satu-satunya
dependensi, `gunicorn`, hanya dibutuhkan saat deploy ke production.

## Cara paling gampang: klik dua kali

Di dalam folder ini ada dua berkas yang bisa dibuka langsung dari Finder, tanpa
mengetik perintah apa pun:

| Berkas | Yang terjadi |
|---|---|
| **Buka Aplikasi Tabungan.command** | Server dinyalakan, browser terbuka sendiri ke halamannya |
| **Buka Versi Desktop.command** | Aplikasi muncul sebagai jendela sendiri, tanpa browser |

Keduanya akan membuka satu jendela Terminal. **Jendela itu adalah aplikasinya** —
selama terbuka, aplikasinya hidup. Tutup jendela itu (atau `Ctrl+C`) untuk berhenti.

Keduanya mencari sendiri Python yang cocok dan, untuk versi web, mencari port yang
masih kosong mulai dari 8000. Jadi tetap jalan walaupun foldernya kamu pindah atau
servernya sudah terbuka sekali.

> **Kalau folder ini baru diekstrak dari zip atau diunduh,** macOS menandainya sebagai
> berkas dari internet dan menolak membukanya ("tidak dapat dibuka karena berasal dari
> pengembang yang tidak dikenal"). Dua cara melepasnya: klik kanan berkasnya lalu pilih
> **Open** (sekali saja, lalu pilih Open lagi di peringatannya), atau jalankan ini
> sekali di Terminal:
>
> ```bash
> xattr -dr com.apple.quarantine ~/Documents/aplikasi-tabungan
> ```

## Menjalankan versi web lewat Terminal

```bash
cd /Users/nadila/Downloads/aplikasi-tabungan && python3 web.py
```

Lalu buka **http://127.0.0.1:8000** di browser. Hentikan server dengan `Ctrl+C`.

Ganti port kalau 8000 sedang dipakai:

```bash
cd /Users/nadila/Downloads/aplikasi-tabungan && python3 web.py --port 8080
```

`web.py` adalah **server pengembangan** (modul `wsgiref` bawaan Python). Untuk dipakai
di internet, jalankan lewat gunicorn — lihat [Deploy ke production](#deploy-ke-production).

Catatan versi web:

- Secara bawaan server hanya mendengarkan di `127.0.0.1`, jadi tidak bisa diakses dari
  komputer lain. Pakai `--host 0.0.0.0` untuk membukanya ke jaringan lokal (tanpa HTTPS,
  jadi hanya untuk jaringan yang kamu percaya).
- Login memakai cookie sesi (`HttpOnly`, `SameSite=Strict`, dan `Secure` begitu diakses
  lewat https). Sesinya disimpan di database, jadi **tidak ikut hilang saat server
  di-restart**.
- Form yang mengubah data dilindungi token CSRF, dan semua teks dari pengguna di-escape
  sebelum ditampilkan.
- Percobaan login yang gagal dibatasi (bawaan: 8 kali per 15 menit per username+IP).

## Deploy ke production

Aplikasi ini sudah berbentuk **aplikasi WSGI**, jadi bisa dijalankan server production
mana pun. Titik masuknya `app.py`, dengan nama callable `aplikasi` (alias `app`).

```bash
gunicorn app:aplikasi
```

Opsinya — port, jumlah worker, timeout — dibaca dari `gunicorn.conf.py`, jadi tidak perlu
diketik. Portnya diambil dari variabel lingkungan `PORT`, dan jatuh ke `8000` kalau kosong.

Susunan yang dituju:

```
Browser --https--> reverse proxy / platform hosting --http--> gunicorn --> SQLite
                   (yang mengurus sertifikat TLS)             (app.py)     (disk permanen)
```

### Variabel lingkungan

| Variabel | Bawaan | Keterangan |
|---|---|---|
| `PORT` | `8000` | Port yang didengarkan. Banyak platform mengisinya sendiri |
| `HOST` | `127.0.0.1` | **Wajib `0.0.0.0`** di dalam container |
| `TABUNGAN_DB` | `data/tabungan.db` | **Arahkan ke disk permanen**, misal `/data/tabungan.db` |
| `TABUNGAN_BEHIND_PROXY` | `0` | Isi `1` bila ada reverse proxy di depan, supaya `X-Forwarded-Proto` dan `X-Forwarded-For` dipercaya |
| `TABUNGAN_COOKIE_SECURE` | `auto` | `auto` = flag `Secure` menyala saat https. Isi `1` untuk memaksa |
| `TABUNGAN_UMUR_SESI` | `1209600` | Umur sesi login dalam detik (14 hari) |
| `TABUNGAN_PANJANG_PASSWORD` | `12` | Panjang minimal password saat daftar/ganti password |
| `TABUNGAN_PENABUNG` | `Nadila,Dendy` | Nama orang yang menabung, dipisah koma. Dipakai di pilihan form dan hitungan per orang |
| `TABUNGAN_BATAS_GAGAL` | `8` | Jumlah login gagal sebelum ditahan |
| `TABUNGAN_JENDELA_GAGAL` | `900` | Lama jendela penahanan, dalam detik |
| `TABUNGAN_BASE_URL` | dari permintaan | Alamat publik aplikasi, untuk tautan di email |
| `TABUNGAN_UMUR_RESET` | `3600` | Umur tautan reset password, dalam detik |
| `TABUNGAN_SMTP_HOST` | kosong | Server SMTP. **Kosong = email tidak dikirim** |
| `TABUNGAN_SMTP_PORT` | `587` | Port SMTP |
| `TABUNGAN_SMTP_USER` / `..._PASSWORD` | kosong | Kredensial SMTP |
| `TABUNGAN_SMTP_TLS` / `..._SSL` | `1` / `0` | STARTTLS, atau SSL langsung (port 465) |
| `TABUNGAN_EMAIL_FROM` | `no-reply@localhost` | Alamat pengirim |

Contoh lengkapnya ada di `.env.contoh`.

> `TABUNGAN_BEHIND_PROXY=1` hanya boleh dinyalakan kalau benar-benar ada proxy di depan.
> Kalau aplikasi diakses langsung, header `X-Forwarded-*` bisa dipalsukan pengunjung
> untuk mengelabui pembatasan login.

### Opsi A — Docker

```bash
docker build -t aplikasi-tabungan .
```

```bash
docker run -d -p 8000:8000 -v tabungan-data:/data --name tabungan aplikasi-tabungan
```

`Dockerfile` sudah menyetel `HOST`, `TABUNGAN_DB=/data/tabungan.db`, dan menjalankan
aplikasi sebagai pengguna biasa (bukan root). Volume `tabungan-data` yang menjaga
database tetap ada saat container dibuat ulang.

### Opsi B — Platform hosting (Render, Railway, Fly.io, dan sejenisnya)

1. Dorong project ini ke repository Git.
2. Buat service baru dari repository itu. Platform akan membaca `Procfile`
   (atau `Dockerfile`, tergantung yang kamu pilih).
3. **Tambahkan disk permanen** dan pasang di `/data`. Tanpa ini, database terhapus
   setiap kali deploy — ini kesalahan yang paling sering terjadi pada aplikasi SQLite.
4. Isi variabel lingkungan: `TABUNGAN_DB=/data/tabungan.db`, `TABUNGAN_BEHIND_PROXY=1`,
   dan `HOST=0.0.0.0`.
5. Arahkan health check ke `/sehat` (mengembalikan `ok`, tanpa menyentuh database).

Paket dan harga tiap platform berubah-ubah, jadi cek dulu yang terbaru — terutama
apakah disk permanen termasuk dalam paket yang kamu ambil.

### Opsi C — VPS sendiri + Caddy

Caddy mengurus sertifikat HTTPS otomatis. Jalankan gunicorn di `127.0.0.1:8000`
(lewat systemd), lalu `Caddyfile`:

```
tabungan.domainmu.com {
    reverse_proxy 127.0.0.1:8000
}
```

### Menyiapkan email untuk "lupa password"

Isi `TABUNGAN_SMTP_*` dan `TABUNGAN_BASE_URL`, lalu coba sekali alur lupa password
untuk memastikan emailnya benar-benar sampai (cek juga folder spam). Pengirimannya
memakai `smtplib` bawaan Python, jadi server SMTP apa pun bisa dipakai.

**Kalau SMTP belum diatur**, aplikasi tetap jalan: tautan resetnya tidak dikirim lewat
email, melainkan **ditulis ke log server**. Berarti log server harus diperlakukan
sebagai rahasia, karena siapa pun yang bisa membacanya bisa mengambil alih akun.

Masih ada jalan terakhir yang tidak butuh email sama sekali — jalankan langsung di server:

```bash
python3 reset_password.py --daftar
```

```bash
python3 reset_password.py nadila
```

Perintah kedua menanyakan password baru, menggantinya, dan memutus semua sesi lama.
Tambahkan `--tautan` kalau ingin mencetak tautan reset saja, atau `--db` untuk menunjuk
database lain (`--db /data/tabungan.db` di server).

Yang perlu diketahui soal keamanan alur ini:

- Token reset disimpan sebagai **hash SHA-256**, berlaku **1 jam**, dan **sekali pakai**
- Halaman "lupa password" selalu menampilkan pesan yang sama, ada atau tidak akunnya,
  supaya tidak bisa dipakai menebak username/email mana yang terdaftar
- Permintaan dibatasi 5 kali per akun per jam dan 20 kali per IP
- Setelah password diganti, **semua sesi diputus** dan penguncian akibat login gagal
  ikut dibersihkan supaya pemiliknya bisa langsung masuk

### Sebelum dibuka ke publik

- [ ] HTTPS aktif. Tanpa ini password dikirim apa adanya di jaringan
- [ ] `TABUNGAN_DB` menunjuk ke disk permanen, dan sudah dicoba deploy ulang sekali
      untuk memastikan datanya bertahan
- [ ] Backup berkala file `tabungan.db` (plus `-wal` dan `-shm` bila ada).
      Cara aman menyalin saat aplikasi jalan: `sqlite3 tabungan.db ".backup cadangan.db"`
- [ ] Buat akun untuk dirimu sendiri **dengan email terisi**, lalu pastikan orang lain
      tidak bisa menebak password-nya
- [ ] `TABUNGAN_SMTP_*` terisi dan alur lupa password sudah dicoba sekali sampai
      emailnya benar-benar masuk

Yang **belum** ada dan sebaiknya ditambah kalau dipakai serius: verifikasi alamat email
saat pendaftaran, 2FA, dan halaman ganti password dari dalam akun. SQLite + disk permanen
cukup untuk satu instance; kalau nanti perlu beberapa instance sekaligus, databasenya
harus pindah ke PostgreSQL.

## Menjalankan versi desktop / terminal

Versi terminal (paling aman, jalan di Python mana pun):

```bash
cd /Users/nadila/Downloads/aplikasi-tabungan && python3 cli.py
```

Versi jendela:

```bash
cd /Users/nadila/Downloads/aplikasi-tabungan && python3 main.py
```

> **Catatan untuk Mac ini:** `/usr/bin/python3` (Python 3.9.6) memakai Tk 8.5 yang error
> `macOS 15 (1507) or later required` sehingga tidak bisa membuka jendela. `main.py`
> mendeteksi ini dan memberi pesan, bukan crash. Untuk versi jendela pakai Python yang
> Tk-nya 8.6, misalnya miniconda yang sudah ada di komputer ini:
>
> ```bash
> cd /Users/nadila/Downloads/aplikasi-tabungan && /opt/miniconda3/bin/python3 main.py
> ```

Database default: `data/tabungan.db` (dibuat otomatis). Mau pakai file lain:

```bash
python3 cli.py --db /path/lain/tabungan.db
```

## Cara pakai

1. **Daftar akun** — nama lengkap, username (3–30 karakter: huruf, angka, `.`, `_`, `-`),
   password minimal 12 karakter, dan email (opsional — tapi tanpa email, fitur lupa
   password tidak bisa dipakai). Setelah daftar langsung login.
   Klik ikon mata di ujung kolom password kalau mau mengintip yang sudah diketik.
2. **Login** — username + password. Lupa? Klik **Lupa password?** di bawah tombol Login.
   Setelah login, ada **navbar** di atas berisi tautan ke tiap bagian halaman
   (Ringkasan, Catat, Riwayat) dan tombol Logout. Di layar laptop navbarnya ikut
   turun saat halaman digulir; di HP tidak, supaya layarnya tidak habis.
3. **Catat transaksi** — pilih dulu **siapa** yang menabung (Nadila / Dendy), lalu isi
   jumlah, keterangan, dan tanggal (kosongkan = hari ini). Terakhir pilih
   **+ Uang Masuk** atau **- Uang Keluar**.
4. **Siapa menabung berapa** — di atas form ada satu kartu per orang: sudah terkumpul
   berapa, dari berapa kali transaksi. Batang warnanya membandingkan jumlah setoran
   keduanya.
5. **Riwayat** — yang tampil **satu tahun saja**, dipilih lewat **dropdown tahun**
   (bawaannya tahun terbaru; ada juga pilihan "Semua tahun"). Dropdownnya hanya memuat
   tahun yang memang ada transaksinya, lengkap dengan jumlahnya. Di sebelahnya ada
   saringan masuk/keluar — keduanya bisa menyala bersamaan, misal **Keluar + 2026**.
   Siapa yang menabung tidak disaring di sini: hitungannya sudah ada di kartu di atas,
   dan tiap baris sudah menyebut namanya di kolom **Oleh**. Tiap baris punya tombol
   **Ubah** dan **Hapus**.
6. **Ubah transaksi** — tombol **Ubah** membuka halaman tersendiri: jenis, penabung,
   jumlah, keterangan, dan tanggal semuanya bisa dibetulkan. Kalau perubahannya membuat
   saldo jadi minus, aplikasi bertanya dulu.
7. **Logout** — sesi dikosongkan; transaksi tidak bisa dicatat sebelum login lagi.
8. **Lupa password** — masukkan username atau email, lalu buka tautan yang dikirim ke
   email. Tautannya berlaku 1 jam dan hanya bisa dipakai sekali. Setelah password
   diganti, semua sesi di semua perangkat ikut diputus.

Jumlah uang boleh ditulis bebas: `50000`, `50.000`, atau `Rp 50.000`.

Kalau uang keluar melebihi saldo, aplikasi menolak dan bertanya dulu — bisa dilanjutkan
bila memang ingin saldo minus.

## Struktur

```
aplikasi-tabungan/
├── app.py               # titik masuk WSGI untuk gunicorn (production)
├── web.py               # server pengembangan versi web
├── main.py              # entry point versi jendela (GUI)
├── cli.py               # entry point versi terminal
├── reset_password.py    # atur ulang password dari server, tanpa email
├── DEPLOY.md            # panduan mendapatkan URL publik, langkah demi langkah
├── Buka Aplikasi Tabungan.command   # klik dua kali: server + browser
├── Buka Versi Desktop.command       # klik dua kali: jendela desktop
├── test_tabungan.py     # 157 pengujian (unit + HTTP + WSGI + smoke test GUI)
├── requirements.txt     # gunicorn (hanya untuk production)
├── Procfile             # perintah start untuk platform hosting
├── Dockerfile           # image siap deploy, jalan sebagai non-root
├── .dockerignore
├── .env.contoh          # contoh variabel lingkungan untuk deploy
├── tabungan/
│   ├── database.py      # koneksi SQLite + skema tabel (WAL, busy timeout, migrasi)
│   ├── auth.py          # register, login, logout, ganti password, batas percobaan
│   ├── sesi.py          # sesi login disimpan di database (hash token)
│   ├── reset.py         # token lupa password: sekali pakai, ada masa berlaku
│   ├── surel.py         # pengiriman email lewat SMTP + fallback ke log
│   ├── transaksi.py     # uang masuk/keluar, saldo, ringkasan per orang, ubah, hapus
│   ├── utils.py         # parsing & format rupiah, validasi tanggal
│   ├── gui.py           # layar login & dashboard (tkinter)
│   ├── tampilan.py      # perakit HTML + CSS halaman web
│   └── wsgi.py          # routing, cookie, CSRF, header keamanan
└── data/tabungan.db     # dibuat otomatis saat pertama dijalankan
```

Ketiga antarmuka memakai **database dan logika yang sama** (`auth.py` + `transaksi.py`),
jadi akun dan transaksi yang dibuat di web juga terlihat di versi desktop dan terminal.
Di versi web, tampilan (`tampilan.py`) dipisah dari routing (`wsgi.py`) supaya keduanya
bisa diuji sendiri-sendiri.

## Pengujian

```bash
cd /Users/nadila/Downloads/aplikasi-tabungan && python3 -m unittest test_tabungan -v
```

157 test:

- **Logika** — validasi input uang/tanggal, hash password, username ganda, login salah,
  login–logout, saldo masuk/keluar, tolak saldo kurang, filter & hapus riwayat,
  pemisahan data antar pengguna.
- **Web** — server sungguhan dijalankan di port bebas lalu diakses lewat HTTP: daftar,
  login, login salah (401), logout mengakhiri sesi, catat uang masuk/keluar, konfirmasi
  saldo kurang, hapus, filter, token CSRF salah ditolak (403), data pengguna tidak bocor
  ke pengguna lain, input HTML di-escape, tab yang terbuka saat galat, batas percobaan
  login (429), dan sesi yang bertahan setelah server dibuat ulang.
- **Siap production** — header keamanan, `Secure` + HSTS saat https, endpoint `/sehat`,
  metode HTTP yang tidak didukung, dan token sesi yang disimpan dalam bentuk hash.
- **Sesi** — buat/ambil/hapus, token asal ditolak, sesi kedaluwarsa, pesan sekali pakai.
- **Lupa password** — alur lengkap minta tautan → ganti password → login dengan password
  baru; token sekali pakai, token kedaluwarsa, token karangan, password baru tidak sama
  atau terlalu pendek, sesi lama diputus, username tak dikenal tidak membocorkan apa pun,
  akun tanpa email, batas permintaan, dan penguncian login yang ikut dibersihkan.
- **Penabung** — nama tersimpan apa adanya walau huruf besar-kecilnya beda, nama di luar
  daftar ditolak, transaksi lama yang kosong tidak ditebak jadi salah satu nama, total
  per orang, dan hitungan yang tidak tercampur antar akun.
- **Ubah transaksi** — semua isinya bisa diganti, yang tidak diisi tidak berubah,
  perubahan yang bikin saldo minus ditolak (termasuk saat uang masuk dikecilkan),
  transaksi milik akun lain tidak bisa disentuh, dan CSRF salah ditolak.
- **Riwayat per tahun** — pengelompokan, urutan tahun, total tiap tahun, hanya tahun
  terpilih yang tampil, pilihan "Semua tahun", tahun asing di alamat yang jatuh ke tahun
  terbaru, dan dropdown yang membawa saringan jenis saat tahunnya diganti.
- **Navbar** — muncul setelah login (tidak di halaman login), tautannya punya bagian
  tujuan yang benar-benar ada, dan di halaman ubah tautannya kembali ke dasbor dulu.
- **Saringan** — saring masuk/keluar, pesan khusus saat hasil saringan kosong, dan
  riwayat yang tidak lagi disaring per orang (termasuk alamat lama `?orang=` yang
  diabaikan, bukan menyembunyikan transaksi).
- **Email & migrasi** — validasi dan perapian email, email ganda, cari akun lewat
  username/email, ganti password, dan database versi lama berisi data yang otomatis
  ditambahi kolom `email` dan `penabung` tanpa kehilangan transaksinya.
- **GUI** — smoke test layar login → dashboard → logout (dilewati otomatis bila Tk tidak
  bisa membuka jendela).

## Skema database

```sql
users           (id, username UNIQUE, nama, password_hash, salt, dibuat_pada, email UNIQUE)
transaksi       (id, user_id, jenis['masuk'|'keluar'], jumlah>0, keterangan, tanggal, dibuat_pada, penabung)
sesi            (token_hash PK, user_id, csrf, pesan, galat, dibuat_pada, kedaluwarsa)
percobaan_login (id, kunci, waktu)
reset_password  (token_hash PK, user_id, dibuat_pada, kedaluwarsa, dipakai_pada)
```

Database lama dari versi sebelumnya otomatis ditambahi kolom `email` dan `penabung` saat
pertama dibuka, jadi data yang sudah ada tidak perlu dibuat ulang. Transaksi yang dicatat
sebelum kolom `penabung` ada bernilai kosong dan ditampilkan sebagai "-" — tidak ditebak
jadi salah satu nama. Nama penabungnya diatur di `transaksi.PENABUNG`, atau lewat
variabel lingkungan `TABUNGAN_PENABUNG` (misal `TABUNGAN_PENABUNG="Ani,Budi"`).

Uang disimpan sebagai **integer rupiah** (bukan float) supaya tidak ada selisih pembulatan.

Tabel `sesi` menyimpan **hash SHA-256 token**, bukan tokennya — kalau file database
bocor, sesi yang sedang aktif tidak ikut bisa dipakai. Database dibuka dengan mode WAL
dan `busy_timeout`, supaya beberapa worker gunicorn bisa menulis bergantian tanpa error
"database is locked".
