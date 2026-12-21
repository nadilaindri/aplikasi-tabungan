# Cara mendapatkan URL yang bisa dibuka dari device mana pun

Tujuannya: satu alamat seperti `https://tabungan-nadila.onrender.com` yang bisa dibuka
dari Mac, Windows, maupun HP — dan tetap hidup walaupun laptopmu dimatikan atau kamu
ganti laptop.

Supaya itu terjadi, aplikasinya harus berjalan di komputer orang lain yang menyala
24 jam (platform hosting), bukan di laptopmu. Berkas yang dibutuhkan sudah lengkap di
project ini: `Dockerfile`, `Procfile`, `requirements.txt`, dan `app.py`.

**Yang hanya bisa kamu lakukan sendiri:** membuat akun platform dan memasukkan metode
pembayaran. Selebihnya sudah siap.

---

## Langkah 1 — Dorong project ke GitHub

Repo Git lokal sudah dibuat dan semua berkas sudah di-commit. Tinggal dihubungkan ke
GitHub:

1. Buat repository baru dan **kosong** di <https://github.com/new>.
   Beri nama misalnya `aplikasi-tabungan`. Pilih **Private** kalau tidak ingin kodenya
   dilihat publik. Jangan centang "Add a README".
2. Jalankan dua perintah ini (ganti `NAMAMU` dengan username GitHub-mu):

```bash
cd /Users/nadila/Downloads/aplikasi-tabungan && git remote add origin https://github.com/NAMAMU/aplikasi-tabungan.git
```

```bash
cd /Users/nadila/Downloads/aplikasi-tabungan && git push -u origin main
```

> File database (`data/tabungan.db`) sengaja **tidak** ikut ke GitHub — ada di
> `.gitignore`. Isi tabunganmu adalah data pribadi, jangan sampai terunggah.

---

## Langkah 2 — Buat service di platform hosting

### Platform mana yang cocok?

Aplikasi ini menyimpan data di SQLite — satu file. Jadi syaratnya cuma dua, dan dua ini
yang menggugurkan banyak paket gratis:

1. **Disk permanen** (volume) yang bisa dipasang di `/data`
2. **Satu instance saja**, tanpa auto-scaling

| Platform | Cocoknya | Catatan |
|---|---|---|
| **Railway** | Pilihan pertama | Semua lewat web UI: hubungkan GitHub, tambah Volume, isi variabel. Paket termurah sekitar $5/bulan dan sudah termasuk volume. |
| **Fly.io** | Kalau mau paling murah | Mesin terkecil + volume 1 GB biasanya di bawah $4/bulan, dan bisa auto-stop saat tidak dipakai. Tapi semuanya lewat terminal (`flyctl`), bukan klik-klik. |
| **Render** | Kalau suka UI yang paling menuntun | Disk permanen hanya ada di paket berbayar (sekitar $7/bulan). Paket gratisnya **tidak bisa dipakai** untuk aplikasi ini: tanpa disk, data hilang tiap restart. |

Yang **tidak** cocok: Vercel, Netlify, Cloudflare Pages, dan sejenisnya. Semuanya
serverless — tidak ada disk yang bertahan, dan proses Python-nya tidak hidup terus.

> Harga dan isi paket sering berubah. Angka di atas untuk gambaran saja — cek halaman
> harga platformnya sebelum memasukkan kartu.

Langkah di bawah ini berlaku untuk ketiganya, karena kita pakai `Dockerfile` dan bukan
konfigurasi khusus platform.

1. Daftar akun, lalu hubungkan ke akun GitHub-mu.
2. Buat **Web Service** baru dari repository `aplikasi-tabungan`.
3. Saat ditanya cara build, pilih **Docker / Dockerfile** (bukan "Python").
   Dengan begitu perintah start-nya sudah ikut di dalam `Dockerfile`, tidak perlu
   diketik manual.
4. Isi **Health Check Path**: `/sehat`

## Langkah 3 — Pasang disk permanen (paling sering terlewat)

Aplikasi ini menyimpan data di SQLite, yaitu satu file. Tanpa disk permanen, file itu
ikut terhapus **setiap kali aplikasi di-deploy ulang atau restart** — semua akun dan
transaksi hilang.

- Tambahkan **Disk / Volume**
- **Mount path**: `/data`
- Ukuran 1 GB sudah sangat cukup

> Di sebagian besar platform, disk permanen termasuk fitur **berbayar** dan tidak ada di
> paket gratis. Cek dulu paket terkini sebelum memilih platform. Kalau paketmu tidak
> punya disk permanen, jangan dilanjutkan — datanya pasti hilang.

Satu hal lagi: karena SQLite berupa satu file, jalankan **satu instance saja**. Jangan
nyalakan auto-scaling ke beberapa mesin.

## Langkah 4 — Isi variabel lingkungan

| Variabel | Nilai |
|---|---|
| `TABUNGAN_DB` | `/data/tabungan.db` |
| `TABUNGAN_BEHIND_PROXY` | `1` |
| `HOST` | `0.0.0.0` |

`PORT` biasanya diisi platform sendiri — jangan ditimpa kecuali diminta.

## Langkah 5 — Deploy, lalu catat URL-nya

Setelah deploy selesai, platform memberi alamat seperti:

- Render → `https://<nama-service>.onrender.com`
- Railway → `https://<nama>.up.railway.app`
- Fly.io → `https://<nama>.fly.dev`

**Itulah URL yang kamu pakai dari device mana pun.** HTTPS-nya sudah otomatis.

Buka alamat itu, lalu **daftar akun baru di sana**. Akun yang ada di laptop ini tidak
ikut pindah (lihat bagian "Memindahkan data lama" di bawah).

## Langkah 6 — Lengkapi setelah URL-nya ada

Tambahkan satu variabel lagi, isi dengan URL dari Langkah 5:

| Variabel | Nilai |
|---|---|
| `TABUNGAN_BASE_URL` | `https://alamat-aplikasimu` |

Ini membuat tautan "lupa password" menunjuk ke alamat publik, bukan ke `127.0.0.1`.

Kalau mau fitur lupa password benar-benar mengirim email, isi juga `TABUNGAN_SMTP_HOST`,
`TABUNGAN_SMTP_USER`, `TABUNGAN_SMTP_PASSWORD`, dan `TABUNGAN_EMAIL_FROM`.
Daftar lengkapnya ada di `.env.contoh`.

---

## Memindahkan data lama dari laptop ini

Akun dan transaksi yang sudah kamu buat tersimpan di `data/tabungan.db` di laptop ini,
dan **tidak ikut** ter-deploy. Dua pilihan:

1. **Mulai dari nol** di aplikasi yang sudah online — paling sederhana.
2. **Bawa datanya.** Salin `data/tabungan.db` dengan cara yang aman saat aplikasi jalan:

```bash
cd /Users/nadila/Downloads/aplikasi-tabungan && sqlite3 data/tabungan.db ".backup cadangan.db"
```

Lalu unggah `cadangan.db` ke disk `/data` di platform (lewat shell/SSH yang disediakan
platform) dengan nama `tabungan.db`. Hentikan dulu aplikasinya sebelum menimpa file.

## Pindah ke laptop baru

Yang perlu dibawa cuma kodenya, dan itu sudah ada di GitHub setelah Langkah 1:

```bash
git clone https://github.com/NAMAMU/aplikasi-tabungan.git
```

Setelah aplikasinya online, laptop baru tidak perlu apa-apa lagi — cukup buka URL-nya
di browser.

## Kalau ada masalah

**"Tidak bisa membuka database di /data/tabungan.db"**
Disk permanennya tidak bisa ditulis oleh aplikasi. Biasanya karena volume yang baru
dipasang dimiliki root, sementara aplikasi berjalan sebagai pengguna biasa. `Dockerfile`
di repo ini sudah berjalan sebagai root justru supaya ini tidak terjadi — kalau kamu
pernah menghidupkan lagi baris `USER tabungan`, matikan kembali, atau pakai opsi
platform untuk menyetel pemilik volume ke uid 1000.

**Container berhenti sendiri: "'$PORT' is not a valid port number"**
Perintah startnya dijalankan tanpa shell, jadi tulisan `$PORT` tidak pernah berubah jadi
angka. Jangan tulis `--bind 0.0.0.0:$PORT` di perintah start mana pun — baik di `Procfile`,
di `CMD` Dockerfile, maupun di kolom "Start Command" panel platform. Nomor portnya sudah
dibaca Python sendiri di `gunicorn.conf.py`, jadi perintah startnya cukup
`gunicorn app:aplikasi` tanpa opsi apa pun.

**Build gagal: "docker VOLUME at Line N is not supported, use Railway Volumes"**
Ada instruksi `VOLUME` di `Dockerfile`. Railway melarangnya karena volume diatur dari
panel Settings, bukan dari file. Hapus baris itu — disknya tetap terpasang, karena yang
menentukan lokasi adalah mount path di panel ditambah `TABUNGAN_DB`.

**Akun hilang setiap kali deploy**
Disk permanennya belum terpasang, atau `TABUNGAN_DB` tidak menunjuk ke dalamnya.
Pastikan mount path `/data` dan `TABUNGAN_DB=/data/tabungan.db`.

**Bisa login tapi langsung logout lagi, atau muncul "Token keamanan tidak cocok"**
`TABUNGAN_BEHIND_PROXY` belum diisi `1`, sehingga aplikasi mengira koneksinya `http`
dan tidak memasang cookie dengan benar.

**Tautan "lupa password" menunjuk ke 127.0.0.1**
`TABUNGAN_BASE_URL` belum diisi dengan URL publikmu (Langkah 6).

## Setelah online, periksa ini

- [ ] Buka URL-nya dari HP dan dari laptop lain — tampilannya sudah responsif
- [ ] Deploy ulang sekali, lalu login lagi. Kalau akunmu masih ada, berarti disk
      permanennya benar
- [ ] Pakai password yang kuat. Halaman login itu sekarang terbuka untuk publik.
      Aplikasi mewajibkan minimal 12 karakter dan menahan setelah 8 kali percobaan
      gagal dalam 15 menit, tapi paling aman tetap: beberapa kata acak yang
      disambung, dan tidak dipakai di layanan lain
- [ ] Backup berkala: unduh `tabungan.db` dari disk platform sesekali
