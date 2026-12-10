"""Token "lupa password": sekali pakai dan ada batas waktunya.

Sama seperti sesi, yang disimpan di database adalah hash SHA-256 dari token.
Token aslinya hanya ada di tautan yang dikirim ke email pemilik akun, jadi
bocornya file database tidak membuat orang lain bisa mengambil alih akun.
"""

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

UMUR_TOKEN_DETIK = int(os.environ.get("TABUNGAN_UMUR_RESET", 3600))  # 1 jam
FORMAT_WAKTU = "%Y-%m-%d %H:%M:%S"


def _sekarang_utc():
    return datetime.now(timezone.utc)


def _teks(waktu):
    return waktu.strftime(FORMAT_WAKTU)


def _hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def buat(conn, user_id, umur_detik=None):
    """Buat token reset baru untuk satu pengguna."""
    token = secrets.token_urlsafe(32)
    sekarang = _sekarang_utc()
    habis = sekarang + timedelta(seconds=umur_detik or UMUR_TOKEN_DETIK)

    conn.execute(
        "INSERT INTO reset_password (token_hash, user_id, dibuat_pada, kedaluwarsa)"
        " VALUES (?, ?, ?, ?)",
        (_hash(token), user_id, _teks(sekarang), _teks(habis)),
    )
    conn.commit()
    return token


def ambil(conn, token):
    """Data pengguna pemilik token, bila token masih sah. None bila tidak.

    Token dianggap tidak sah kalau: tidak ada, sudah kedaluwarsa, atau sudah
    pernah dipakai.
    """
    if not token:
        return None

    baris = conn.execute(
        "SELECT r.token_hash, u.id AS user_id, u.username, u.nama, u.email"
        " FROM reset_password r JOIN users u ON u.id = r.user_id"
        " WHERE r.token_hash = ? AND r.kedaluwarsa > ? AND r.dipakai_pada IS NULL",
        (_hash(token), _teks(_sekarang_utc())),
    ).fetchone()

    return dict(baris) if baris else None


def pakai(conn, token):
    """Tandai token sudah dipakai supaya tautannya tidak bisa diulang."""
    cur = conn.execute(
        "UPDATE reset_password SET dipakai_pada = ?"
        " WHERE token_hash = ? AND dipakai_pada IS NULL",
        (_teks(_sekarang_utc()), _hash(token)),
    )
    conn.commit()
    return cur.rowcount > 0


def batalkan_milik(conn, user_id):
    """Hapus semua token milik satu pengguna (setelah password berhasil diganti)."""
    cur = conn.execute("DELETE FROM reset_password WHERE user_id = ?", (user_id,))
    conn.commit()
    return cur.rowcount


def jumlah_permintaan_terakhir(conn, user_id, dalam_detik=3600):
    """Berapa token yang dibuat untuk pengguna ini dalam rentang waktu tertentu."""
    batas = _teks(_sekarang_utc() - timedelta(seconds=dalam_detik))
    baris = conn.execute(
        "SELECT COUNT(*) AS n FROM reset_password"
        " WHERE user_id = ? AND dibuat_pada > ?",
        (user_id, batas),
    ).fetchone()
    return int(baris["n"])


def bersihkan(conn):
    """Buang token yang sudah lewat masa berlakunya."""
    cur = conn.execute(
        "DELETE FROM reset_password WHERE kedaluwarsa <= ?",
        (_teks(_sekarang_utc()),),
    )
    conn.commit()
    return cur.rowcount
