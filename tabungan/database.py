"""Koneksi dan skema database SQLite untuk aplikasi tabungan."""

import os
import sqlite3

# Folder data berada di dalam folder project: aplikasi-tabungan/data/tabungan.db.
# Saat deploy, timpa dengan variabel lingkungan TABUNGAN_DB supaya databasenya
# bisa diarahkan ke disk permanen, misal TABUNGAN_DB=/data/tabungan.db
_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.environ.get(
    "TABUNGAN_DB", os.path.join(_BASE_DIR, "data", "tabungan.db")
)

SKEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    nama          TEXT    NOT NULL,
    password_hash TEXT    NOT NULL,
    salt          TEXT    NOT NULL,
    dibuat_pada   TEXT    NOT NULL,
    email         TEXT
);

CREATE TABLE IF NOT EXISTS transaksi (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    jenis       TEXT    NOT NULL CHECK (jenis IN ('masuk', 'keluar')),
    jumlah      INTEGER NOT NULL CHECK (jumlah > 0),
    keterangan  TEXT    NOT NULL DEFAULT '',
    tanggal     TEXT    NOT NULL,
    dibuat_pada TEXT    NOT NULL,
    -- Siapa yang menabung/menarik. Boleh NULL: transaksi yang dicatat sebelum
    -- kolom ini ada tidak diketahui penabungnya, dan ditampilkan apa adanya
    -- sebagai "Belum dicatat" (bukan ditebak jadi salah satu nama).
    penabung    TEXT
);

CREATE INDEX IF NOT EXISTS idx_transaksi_user ON transaksi(user_id, tanggal);

-- Sesi login disimpan di database (bukan di memori) supaya tetap hidup saat
-- server di-restart dan tetap benar walau dijalankan dengan beberapa worker.
-- Yang disimpan hash token-nya, bukan tokennya, agar bocornya file database
-- tidak langsung memberi akses ke sesi yang sedang aktif.
CREATE TABLE IF NOT EXISTS sesi (
    token_hash  TEXT    PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    csrf        TEXT    NOT NULL,
    pesan       TEXT,
    galat       TEXT,
    dibuat_pada TEXT    NOT NULL,
    kedaluwarsa TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sesi_kedaluwarsa ON sesi(kedaluwarsa);

-- Catatan percobaan login yang gagal, untuk membatasi tebakan password.
CREATE TABLE IF NOT EXISTS percobaan_login (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    kunci TEXT    NOT NULL,
    waktu TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_percobaan ON percobaan_login(kunci, waktu);

-- Token "lupa password". Seperti sesi, yang disimpan hash-nya saja. Token
-- hanya berlaku sekali dan punya batas waktu.
CREATE TABLE IF NOT EXISTS reset_password (
    token_hash  TEXT    PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    dibuat_pada TEXT    NOT NULL,
    kedaluwarsa TEXT    NOT NULL,
    dipakai_pada TEXT
);

CREATE INDEX IF NOT EXISTS idx_reset_user ON reset_password(user_id);
"""

# Indeks yang menyentuh kolom hasil migrasi dibuat setelah migrasi dijalankan.
SKEMA_INDEKS = """
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email
    ON users(email) WHERE email IS NOT NULL;
"""


class DatabaseTidakBisaDibuka(Exception):
    """File database tidak bisa dibuka atau ditulis."""

    def __init__(self, path, penyebab):
        self.path = path
        self.penyebab = penyebab
        super(DatabaseTidakBisaDibuka, self).__init__(
            "Tidak bisa membuka database di '{path}' ({penyebab}).\n"
            "Periksa: folder tujuannya ada, dan pengguna yang menjalankan "
            "aplikasi punya izin menulis di situ.\n"
            "Saat deploy, lokasi ini diatur lewat variabel lingkungan "
            "TABUNGAN_DB.".format(path=path, penyebab=penyebab)
        )


def _migrasi(conn):
    """Tambahkan kolom baru pada database lama yang dibuat versi sebelumnya."""
    kolom = {baris["name"] for baris in conn.execute("PRAGMA table_info(users)")}
    if "email" not in kolom:
        conn.execute("ALTER TABLE users ADD COLUMN email TEXT")
        conn.commit()

    kolom = {baris["name"] for baris in conn.execute("PRAGMA table_info(transaksi)")}
    if "penabung" not in kolom:
        conn.execute("ALTER TABLE transaksi ADD COLUMN penabung TEXT")
        conn.commit()


def connect(db_path=None):
    """Buka koneksi SQLite dan pastikan skema sudah dibuat.

    db_path=":memory:" dipakai untuk pengujian.
    """
    path = db_path or DEFAULT_DB_PATH
    if path != ":memory:":
        folder = os.path.dirname(path)
        if folder:
            try:
                os.makedirs(folder, exist_ok=True)
            except OSError as err:
                raise DatabaseTidakBisaDibuka(path, err)

    try:
        conn = sqlite3.connect(path, timeout=15)
    except sqlite3.OperationalError as err:
        # Paling sering terjadi saat deploy: folder disk permanen tidak bisa
        # ditulis oleh pengguna yang menjalankan aplikasi.
        raise DatabaseTidakBisaDibuka(path, err)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # Menunggu kalau ada proses lain yang sedang menulis, bukan langsung gagal.
    conn.execute("PRAGMA busy_timeout = 10000")
    if path != ":memory:":
        # WAL: beberapa pembaca tetap jalan saat ada satu penulis. Penting kalau
        # gunicorn dijalankan dengan lebih dari satu worker.
        try:
            conn.execute("PRAGMA journal_mode = WAL")
        except sqlite3.DatabaseError:
            pass  # sebagian filesystem (misal share jaringan) tidak mendukung WAL
    conn.executescript(SKEMA)
    _migrasi(conn)
    conn.executescript(SKEMA_INDEKS)
    conn.commit()
    return conn
