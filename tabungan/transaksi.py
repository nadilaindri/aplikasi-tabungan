"""Pencatatan uang masuk (setoran) dan uang keluar (penarikan)."""

from .utils import ValidasiError, format_uang, parse_tanggal, parse_uang, sekarang

JENIS_MASUK = "masuk"
JENIS_KELUAR = "keluar"
PANJANG_KETERANGAN_MAX = 120


class SaldoKurangError(Exception):
    """Uang keluar melebihi saldo yang tersedia."""

    def __init__(self, saldo, jumlah):
        self.saldo = saldo
        self.jumlah = jumlah
        super(SaldoKurangError, self).__init__(
            "Saldo tidak cukup. Saldo saat ini {}, uang keluar {}.".format(
                format_uang(saldo), format_uang(jumlah)
            )
        )


def _bersihkan_keterangan(keterangan):
    teks = (keterangan or "").strip()
    if len(teks) > PANJANG_KETERANGAN_MAX:
        raise ValidasiError(
            "Keterangan maksimal {} karakter.".format(PANJANG_KETERANGAN_MAX)
        )
    return teks


def saldo(conn, user_id):
    """Saldo tabungan = total uang masuk - total uang keluar."""
    baris = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN jenis = 'masuk' THEN jumlah ELSE -jumlah END), 0)"
        " AS saldo FROM transaksi WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return int(baris["saldo"])


def ringkasan(conn, user_id):
    """Total uang masuk, uang keluar, saldo, dan jumlah transaksi."""
    baris = conn.execute(
        "SELECT"
        " COALESCE(SUM(CASE WHEN jenis = 'masuk' THEN jumlah ELSE 0 END), 0) AS masuk,"
        " COALESCE(SUM(CASE WHEN jenis = 'keluar' THEN jumlah ELSE 0 END), 0) AS keluar,"
        " COUNT(*) AS jumlah_transaksi"
        " FROM transaksi WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    masuk = int(baris["masuk"])
    keluar = int(baris["keluar"])
    return {
        "total_masuk": masuk,
        "total_keluar": keluar,
        "saldo": masuk - keluar,
        "jumlah_transaksi": int(baris["jumlah_transaksi"]),
    }


def tambah(conn, user_id, jenis, jumlah, keterangan="", tanggal=None,
           izinkan_saldo_minus=False):
    """Catat satu transaksi. `jumlah` boleh berupa teks ("50.000") atau angka."""
    if jenis not in (JENIS_MASUK, JENIS_KELUAR):
        raise ValidasiError("Jenis transaksi harus 'masuk' atau 'keluar'.")

    nilai = parse_uang(jumlah)
    tgl = parse_tanggal(tanggal)
    ket = _bersihkan_keterangan(keterangan)

    if jenis == JENIS_KELUAR and not izinkan_saldo_minus:
        tersedia = saldo(conn, user_id)
        if nilai > tersedia:
            raise SaldoKurangError(tersedia, nilai)

    cur = conn.execute(
        "INSERT INTO transaksi (user_id, jenis, jumlah, keterangan, tanggal, dibuat_pada)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, jenis, nilai, ket, tgl, sekarang()),
    )
    conn.commit()
    return cur.lastrowid


def tambah_masuk(conn, user_id, jumlah, keterangan="", tanggal=None):
    """Catat uang masuk / setoran."""
    return tambah(conn, user_id, JENIS_MASUK, jumlah, keterangan, tanggal)


def tambah_keluar(conn, user_id, jumlah, keterangan="", tanggal=None,
                  izinkan_saldo_minus=False):
    """Catat uang keluar / penarikan."""
    return tambah(
        conn, user_id, JENIS_KELUAR, jumlah, keterangan, tanggal,
        izinkan_saldo_minus=izinkan_saldo_minus,
    )


def daftar(conn, user_id, jenis=None, limit=None):
    """Riwayat transaksi, terbaru di atas."""
    sql = "SELECT * FROM transaksi WHERE user_id = ?"
    params = [user_id]

    if jenis is not None:
        if jenis not in (JENIS_MASUK, JENIS_KELUAR):
            raise ValidasiError("Filter jenis harus 'masuk' atau 'keluar'.")
        sql += " AND jenis = ?"
        params.append(jenis)

    sql += " ORDER BY tanggal DESC, id DESC"
    if limit is not None:
        sql += " LIMIT ?"
        params.append(int(limit))

    return [dict(b) for b in conn.execute(sql, params).fetchall()]


def ambil(conn, user_id, transaksi_id):
    """Ambil satu transaksi milik user ini, atau None."""
    baris = conn.execute(
        "SELECT * FROM transaksi WHERE id = ? AND user_id = ?",
        (transaksi_id, user_id),
    ).fetchone()
    return dict(baris) if baris else None


def hapus(conn, user_id, transaksi_id):
    """Hapus transaksi milik user ini. True bila ada yang terhapus."""
    cur = conn.execute(
        "DELETE FROM transaksi WHERE id = ? AND user_id = ?",
        (transaksi_id, user_id),
    )
    conn.commit()
    return cur.rowcount > 0
