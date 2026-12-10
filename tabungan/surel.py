"""Pengiriman email untuk tautan "lupa password".

Memakai smtplib bawaan Python, jadi tetap tanpa library tambahan. Pengaturannya
lewat variabel lingkungan:

    TABUNGAN_SMTP_HOST      alamat server SMTP (kalau kosong, email dimatikan)
    TABUNGAN_SMTP_PORT      bawaan 587
    TABUNGAN_SMTP_USER      nama pengguna SMTP
    TABUNGAN_SMTP_PASSWORD  password SMTP
    TABUNGAN_SMTP_TLS       1 (bawaan) = pakai STARTTLS
    TABUNGAN_SMTP_SSL       1 = sambungan SSL langsung (biasanya port 465)
    TABUNGAN_EMAIL_FROM     alamat pengirim
    TABUNGAN_BASE_URL       alamat publik aplikasi, untuk merangkai tautan

Kalau SMTP belum diatur, tautan reset **ditulis ke log server** supaya pemilik
server yang memasang sendiri tetap punya jalan memulihkan akun. Di log inilah
satu-satunya tempat tautan itu muncul, jadi perlakukan log sebagai rahasia.
"""

import os
import smtplib
import sys
from email.message import EmailMessage

SMTP_HOST = os.environ.get("TABUNGAN_SMTP_HOST", "").strip()
SMTP_PORT = int(os.environ.get("TABUNGAN_SMTP_PORT", 587))
SMTP_USER = os.environ.get("TABUNGAN_SMTP_USER", "").strip()
SMTP_PASSWORD = os.environ.get("TABUNGAN_SMTP_PASSWORD", "")
SMTP_TLS = os.environ.get("TABUNGAN_SMTP_TLS", "1") == "1"
SMTP_SSL = os.environ.get("TABUNGAN_SMTP_SSL", "0") == "1"
EMAIL_FROM = os.environ.get(
    "TABUNGAN_EMAIL_FROM", "Aplikasi Tabungan <no-reply@localhost>"
)
BASE_URL = os.environ.get("TABUNGAN_BASE_URL", "").rstrip("/")


def smtp_tersedia():
    """True kalau pengiriman email sudah dikonfigurasi."""
    return bool(SMTP_HOST)


def alamat_dasar(environ=None):
    """Alamat publik aplikasi untuk merangkai tautan.

    Diambil dari TABUNGAN_BASE_URL; kalau kosong, disusun dari permintaan yang
    sedang berjalan.
    """
    if BASE_URL:
        return BASE_URL
    if not environ:
        return "http://127.0.0.1:8000"

    from .wsgi import _skema  # impor di dalam fungsi, hindari impor melingkar

    host = environ.get("HTTP_HOST") or "{}:{}".format(
        environ.get("SERVER_NAME", "127.0.0.1"),
        environ.get("SERVER_PORT", "8000"),
    )
    return "{}://{}".format(_skema(environ), host)


def _kirim_smtp(penerima, pesan):
    if SMTP_SSL:
        sambungan = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=20)
    else:
        sambungan = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20)
    try:
        if SMTP_TLS and not SMTP_SSL:
            sambungan.starttls()
        if SMTP_USER:
            sambungan.login(SMTP_USER, SMTP_PASSWORD)
        sambungan.send_message(pesan)
    finally:
        try:
            sambungan.quit()
        except Exception:
            pass


def kirim(penerima, subjek, isi):
    """Kirim satu email. True bila terkirim lewat SMTP.

    Bila SMTP belum diatur atau pengiriman gagal, isinya ditulis ke log server
    dan fungsi mengembalikan False. Pemanggil tetap menampilkan pesan yang sama
    ke pengunjung, supaya tidak ketahuan email mana yang terdaftar.
    """
    pesan = EmailMessage()
    pesan["From"] = EMAIL_FROM
    pesan["To"] = penerima
    pesan["Subject"] = subjek
    pesan.set_content(isi)

    if not smtp_tersedia():
        sys.stderr.write(
            "\n[email] SMTP belum diatur, email TIDAK dikirim.\n"
            "[email] Untuk: {}\n[email] Subjek: {}\n{}\n"
            "[email] (atur TABUNGAN_SMTP_HOST dkk. supaya benar-benar terkirim)\n\n"
            .format(penerima, subjek, isi)
        )
        return False

    try:
        _kirim_smtp(penerima, pesan)
        return True
    except Exception as err:  # jaringan/SMTP bermasalah
        sys.stderr.write("[email] Gagal mengirim ke {}: {}\n".format(penerima, err))
        return False


def kirim_tautan_reset(penerima, nama, tautan, menit_berlaku=60):
    """Email berisi tautan untuk mengatur ulang password."""
    isi = (
        "Halo {nama},\n\n"
        "Ada permintaan untuk mengatur ulang password Aplikasi Tabungan kamu.\n"
        "Buka tautan berikut untuk membuat password baru:\n\n"
        "{tautan}\n\n"
        "Tautan ini hanya berlaku {menit} menit dan hanya bisa dipakai sekali.\n\n"
        "Kalau kamu tidak merasa meminta ini, abaikan saja email ini — "
        "password kamu tidak berubah.\n"
    ).format(nama=nama, tautan=tautan, menit=menit_berlaku)

    return kirim(penerima, "Atur ulang password Aplikasi Tabungan", isi)
