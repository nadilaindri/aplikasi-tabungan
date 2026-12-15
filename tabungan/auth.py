"""Registrasi, login, dan logout pengguna."""

import binascii
import hashlib
import hmac
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone

from .utils import ValidasiError, sekarang

ITERASI_PBKDF2 = 120_000

# Panjang minimal password. Awalnya 6, waktu aplikasi ini cuma jalan di laptop
# sendiri. Dinaikkan ke 12 begitu halaman login ikut terbuka ke internet:
# pembatasan percobaan login di bawah menahan tebakan yang pelan, tapi tidak
# menolong kalau passwordnya memang pendek. Semua teks bantuan di antarmuka
# mengambil angkanya dari sini, jadi tidak ada yang perlu diubah dua kali.
PANJANG_PASSWORD_MIN = int(os.environ.get("TABUNGAN_PANJANG_PASSWORD", 12))

POLA_USERNAME = re.compile(r"^[A-Za-z0-9._-]{3,30}$")
POLA_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")

# Pembatasan percobaan login, supaya password tidak bisa ditebak terus-menerus
# saat aplikasi dibuka ke internet. Bisa diatur lewat variabel lingkungan.
BATAS_GAGAL = int(os.environ.get("TABUNGAN_BATAS_GAGAL", 8))
JENDELA_GAGAL_DETIK = int(os.environ.get("TABUNGAN_JENDELA_GAGAL", 900))
_FORMAT_WAKTU = "%Y-%m-%d %H:%M:%S"


class AuthError(Exception):
    """Login/registrasi gagal."""


class TerlaluBanyakPercobaan(AuthError):
    """Percobaan login gagal sudah melewati batas."""

    def __init__(self, menit):
        self.menit = menit
        super(TerlaluBanyakPercobaan, self).__init__(
            "Terlalu banyak percobaan login yang gagal. "
            "Coba lagi sekitar {} menit.".format(menit)
        )


def _hash_password(password, salt_hex):
    """Hash password dengan PBKDF2-HMAC-SHA256 (password tidak disimpan polos)."""
    turunan = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        binascii.unhexlify(salt_hex),
        ITERASI_PBKDF2,
    )
    return binascii.hexlify(turunan).decode("ascii")


def _validasi_kredensial(username, password, nama):
    if not POLA_USERNAME.match(username or ""):
        raise ValidasiError(
            "Username 3-30 karakter dan hanya boleh huruf, angka, titik, "
            "garis bawah, atau strip."
        )
    if not password or len(password) < PANJANG_PASSWORD_MIN:
        raise ValidasiError(
            "Password minimal {} karakter.".format(PANJANG_PASSWORD_MIN)
        )
    if not (nama or "").strip():
        raise ValidasiError("Nama lengkap belum diisi.")


def validasi_email(email):
    """Kembalikan email yang sudah dirapikan, atau None bila dikosongkan.

    Email bersifat opsional, tapi tanpa email fitur "lupa password" tidak bisa
    dipakai karena tidak ada alamat tujuan pengiriman tautannya.
    """
    bersih = (email or "").strip().lower()
    if not bersih:
        return None
    if len(bersih) > 254 or not POLA_EMAIL.match(bersih):
        raise ValidasiError("Format email tidak valid, contoh: nama@contoh.com")
    return bersih


def register(conn, username, password, nama, email=None):
    """Daftarkan pengguna baru. Mengembalikan dict data user."""
    username = (username or "").strip()
    nama = (nama or "").strip()
    _validasi_kredensial(username, password, nama)
    email = validasi_email(email)

    if email is not None:
        sudah_ada = conn.execute(
            "SELECT 1 FROM users WHERE email = ?", (email,)
        ).fetchone()
        if sudah_ada:
            raise AuthError("Email '{}' sudah terdaftar.".format(email))

    salt_hex = binascii.hexlify(os.urandom(16)).decode("ascii")
    password_hash = _hash_password(password, salt_hex)

    try:
        cur = conn.execute(
            "INSERT INTO users (username, nama, password_hash, salt, dibuat_pada,"
            " email) VALUES (?, ?, ?, ?, ?, ?)",
            (username, nama, password_hash, salt_hex, sekarang(), email),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise AuthError("Username '{}' sudah terpakai.".format(username))

    return {"id": cur.lastrowid, "username": username, "nama": nama,
            "email": email}


def cari_user(conn, identitas):
    """Cari pengguna berdasarkan username ATAU email. None bila tidak ada."""
    teks = (identitas or "").strip()
    if not teks:
        return None

    baris = conn.execute(
        "SELECT id, username, nama, email FROM users"
        " WHERE username = ? OR email = ?",
        (teks, teks.lower()),
    ).fetchone()
    return dict(baris) if baris else None


def ganti_password(conn, user_id, password_baru):
    """Pasang password baru (dipakai alur lupa password)."""
    if not password_baru or len(password_baru) < PANJANG_PASSWORD_MIN:
        raise ValidasiError(
            "Password minimal {} karakter.".format(PANJANG_PASSWORD_MIN)
        )

    salt_hex = binascii.hexlify(os.urandom(16)).decode("ascii")
    cur = conn.execute(
        "UPDATE users SET password_hash = ?, salt = ? WHERE id = ?",
        (_hash_password(password_baru, salt_hex), salt_hex, user_id),
    )
    conn.commit()
    if cur.rowcount == 0:
        raise AuthError("Pengguna tidak ditemukan.")
    return True


def login(conn, username, password):
    """Periksa kredensial. Mengembalikan dict user bila cocok."""
    username = (username or "").strip()
    if not username or not password:
        raise AuthError("Username dan password wajib diisi.")

    baris = conn.execute(
        "SELECT id, username, nama, password_hash, salt FROM users WHERE username = ?",
        (username,),
    ).fetchone()

    if baris is None:
        # Pesan disamakan supaya tidak membocorkan username mana yang terdaftar.
        raise AuthError("Username atau password salah.")

    dicoba = _hash_password(password, baris["salt"])
    if not hmac.compare_digest(dicoba, baris["password_hash"]):
        raise AuthError("Username atau password salah.")

    return {"id": baris["id"], "username": baris["username"], "nama": baris["nama"]}


# --------------------------------------------------------------------------
# Pembatasan percobaan login (anti tebak password)
# --------------------------------------------------------------------------
def _waktu_utc(geser_detik=0):
    waktu = datetime.now(timezone.utc) + timedelta(seconds=geser_detik)
    return waktu.strftime(_FORMAT_WAKTU)


def _kunci_percobaan(username, alamat_ip):
    return "{}|{}".format((username or "").strip().lower(), alamat_ip or "-")


def catat_gagal_login(conn, username, alamat_ip=None):
    """Catat satu percobaan login yang gagal."""
    conn.execute(
        "INSERT INTO percobaan_login (kunci, waktu) VALUES (?, ?)",
        (_kunci_percobaan(username, alamat_ip), _waktu_utc()),
    )
    # Sekalian buang catatan lama supaya tabelnya tidak membengkak.
    conn.execute(
        "DELETE FROM percobaan_login WHERE waktu <= ?",
        (_waktu_utc(-JENDELA_GAGAL_DETIK * 4),),
    )
    conn.commit()


def jumlah_gagal_login(conn, username, alamat_ip=None):
    """Berapa kali gagal dalam jendela waktu terakhir."""
    baris = conn.execute(
        "SELECT COUNT(*) AS n FROM percobaan_login WHERE kunci = ? AND waktu > ?",
        (_kunci_percobaan(username, alamat_ip), _waktu_utc(-JENDELA_GAGAL_DETIK)),
    ).fetchone()
    return int(baris["n"])


def cek_batas_login(conn, username, alamat_ip=None):
    """Lempar TerlaluBanyakPercobaan bila batas sudah terlewati."""
    if jumlah_gagal_login(conn, username, alamat_ip) >= BATAS_GAGAL:
        raise TerlaluBanyakPercobaan(max(1, JENDELA_GAGAL_DETIK // 60))


def bersihkan_percobaan(conn, username, alamat_ip=None):
    """Hapus catatan gagal setelah login berhasil."""
    conn.execute(
        "DELETE FROM percobaan_login WHERE kunci = ?",
        (_kunci_percobaan(username, alamat_ip),),
    )
    conn.commit()


def bersihkan_percobaan_username(conn, username):
    """Hapus catatan gagal satu username dari SEMUA alamat IP.

    Dipakai setelah password berhasil diatur ulang, supaya pemilik akun tidak
    tetap tertahan oleh percobaan gagal sebelum ia melakukan reset.
    """
    awalan = (username or "").strip().lower()
    # _ dan % adalah wildcard LIKE, jadi harus di-escape dulu
    for khusus in ("\\", "%", "_"):
        awalan = awalan.replace(khusus, "\\" + khusus)
    conn.execute(
        "DELETE FROM percobaan_login WHERE kunci LIKE ? ESCAPE '\\'",
        (awalan + "|%",),
    )
    conn.commit()


class Sesi(object):
    """Menyimpan siapa yang sedang login (dipakai versi desktop & terminal)."""

    def __init__(self, conn):
        self.conn = conn
        self.user = None

    @property
    def aktif(self):
        return self.user is not None

    def masuk(self, username, password):
        """Login; menimpa sesi sebelumnya bila ada."""
        self.user = login(self.conn, username, password)
        return self.user

    def daftar_lalu_masuk(self, username, password, nama):
        """Registrasi lalu langsung login."""
        register(self.conn, username, password, nama)
        return self.masuk(username, password)

    def keluar(self):
        """Logout: hapus pengguna dari sesi."""
        sebelumnya = self.user
        self.user = None
        return sebelumnya

    def user_id(self):
        if not self.aktif:
            raise AuthError("Belum login. Silakan login terlebih dahulu.")
        return self.user["id"]
