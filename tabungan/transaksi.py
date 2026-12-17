"""Pencatatan uang masuk (setoran) dan uang keluar (penarikan)."""

import os

from .utils import ValidasiError, format_uang, parse_tanggal, parse_uang, sekarang

JENIS_MASUK = "masuk"
JENIS_KELUAR = "keluar"
PANJANG_KETERANGAN_MAX = 120

# Nama orang yang menabung di satu tabungan yang sama. Dipakai untuk pilihan di
# form dan untuk menghitung "siapa sudah menabung berapa". Bisa diganti lewat
# variabel lingkungan, misal TABUNGAN_PENABUNG="Ani,Budi".
PENABUNG = tuple(
    nama.strip()
    for nama in os.environ.get("TABUNGAN_PENABUNG", "Nadila,Dendy").split(",")
    if nama.strip()
) or ("Nadila", "Dendy")

# Label untuk transaksi lama yang dicatat sebelum kolom penabung ada.
PENABUNG_KOSONG = "Belum dicatat"


def nama_penabung(nilai):
    """Cocokkan teks ke salah satu nama di PENABUNG (huruf besar/kecil bebas).

    Kembalikan None kalau kosong — artinya penabungnya memang tidak dicatat.
    """
    teks = (nilai or "").strip()
    if not teks:
        return None
    for nama in PENABUNG:
        if teks.lower() == nama.lower():
            return nama
    raise ValidasiError(
        "Penabung harus salah satu dari: {}.".format(", ".join(PENABUNG))
    )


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
        "per_penabung": ringkasan_penabung(conn, user_id),
    }


def ringkasan_penabung(conn, user_id):
    """Total per orang: sudah menabung berapa, ambil berapa, sisanya berapa.

    Semua nama di PENABUNG selalu muncul walau belum punya transaksi, supaya
    tampilannya tidak berubah-ubah. "Belum dicatat" hanya muncul kalau memang
    ada transaksi lama yang penabungnya kosong.
    """
    hitung = {}
    for baris in conn.execute(
        "SELECT penabung,"
        " COALESCE(SUM(CASE WHEN jenis = 'masuk' THEN jumlah ELSE 0 END), 0) AS masuk,"
        " COALESCE(SUM(CASE WHEN jenis = 'keluar' THEN jumlah ELSE 0 END), 0) AS keluar,"
        " COUNT(*) AS jumlah_transaksi"
        " FROM transaksi WHERE user_id = ? GROUP BY penabung",
        (user_id,),
    ):
        kunci = baris["penabung"] or PENABUNG_KOSONG
        lama = hitung.get(kunci)
        if lama is None:
            hitung[kunci] = {
                "masuk": int(baris["masuk"]),
                "keluar": int(baris["keluar"]),
                "jumlah_transaksi": int(baris["jumlah_transaksi"]),
            }
        else:
            # Nama yang sama tapi beda huruf besar/kecil digabung jadi satu.
            lama["masuk"] += int(baris["masuk"])
            lama["keluar"] += int(baris["keluar"])
            lama["jumlah_transaksi"] += int(baris["jumlah_transaksi"])

    urutan = list(PENABUNG)
    if PENABUNG_KOSONG in hitung:
        urutan.append(PENABUNG_KOSONG)

    hasil = []
    for nama in urutan:
        angka = hitung.get(nama, {"masuk": 0, "keluar": 0, "jumlah_transaksi": 0})
        hasil.append({
            "nama": nama,
            "total_masuk": angka["masuk"],
            "total_keluar": angka["keluar"],
            "saldo": angka["masuk"] - angka["keluar"],
            "jumlah_transaksi": angka["jumlah_transaksi"],
        })
    return hasil


def kelompok_tahun(daftar_trx):
    """Kelompokkan riwayat per tahun, tahun terbaru di depan.

    Dipakai supaya riwayat yang sudah panjang tidak ditampilkan sebagai satu
    tabel beruntun. Urutan di dalam tiap tahun mengikuti urutan masukannya.
    """
    tahun_urut = []
    isi = {}
    for trx in daftar_trx:
        tahun = str(trx.get("tanggal") or "")[:4] or "?"
        if tahun not in isi:
            isi[tahun] = []
            tahun_urut.append(tahun)
        isi[tahun].append(trx)

    hasil = []
    for tahun in sorted(tahun_urut, reverse=True):
        baris = isi[tahun]
        masuk = sum(t["jumlah"] for t in baris if t["jenis"] == JENIS_MASUK)
        keluar = sum(t["jumlah"] for t in baris if t["jenis"] == JENIS_KELUAR)
        hasil.append({
            "tahun": tahun,
            "transaksi": baris,
            "total_masuk": masuk,
            "total_keluar": keluar,
            "saldo": masuk - keluar,
            "jumlah_transaksi": len(baris),
        })
    return hasil


def tambah(conn, user_id, jenis, jumlah, keterangan="", tanggal=None,
           izinkan_saldo_minus=False, penabung=None):
    """Catat satu transaksi. `jumlah` boleh berupa teks ("50.000") atau angka."""
    if jenis not in (JENIS_MASUK, JENIS_KELUAR):
        raise ValidasiError("Jenis transaksi harus 'masuk' atau 'keluar'.")

    nilai = parse_uang(jumlah)
    tgl = parse_tanggal(tanggal)
    ket = _bersihkan_keterangan(keterangan)
    orang = nama_penabung(penabung)

    if jenis == JENIS_KELUAR and not izinkan_saldo_minus:
        tersedia = saldo(conn, user_id)
        if nilai > tersedia:
            raise SaldoKurangError(tersedia, nilai)

    cur = conn.execute(
        "INSERT INTO transaksi"
        " (user_id, jenis, jumlah, keterangan, tanggal, dibuat_pada, penabung)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, jenis, nilai, ket, tgl, sekarang(), orang),
    )
    conn.commit()
    return cur.lastrowid


def tambah_masuk(conn, user_id, jumlah, keterangan="", tanggal=None,
                 penabung=None):
    """Catat uang masuk / setoran."""
    return tambah(conn, user_id, JENIS_MASUK, jumlah, keterangan, tanggal,
                  penabung=penabung)


def tambah_keluar(conn, user_id, jumlah, keterangan="", tanggal=None,
                  izinkan_saldo_minus=False, penabung=None):
    """Catat uang keluar / penarikan."""
    return tambah(
        conn, user_id, JENIS_KELUAR, jumlah, keterangan, tanggal,
        izinkan_saldo_minus=izinkan_saldo_minus, penabung=penabung,
    )


def daftar(conn, user_id, jenis=None, limit=None, penabung=None):
    """Riwayat transaksi, terbaru di atas."""
    sql = "SELECT * FROM transaksi WHERE user_id = ?"
    params = [user_id]

    if jenis is not None:
        if jenis not in (JENIS_MASUK, JENIS_KELUAR):
            raise ValidasiError("Filter jenis harus 'masuk' atau 'keluar'.")
        sql += " AND jenis = ?"
        params.append(jenis)

    orang = nama_penabung(penabung)
    if orang is not None:
        sql += " AND penabung = ? COLLATE NOCASE"
        params.append(orang)

    sql += " ORDER BY tanggal DESC, id DESC"
    if limit is not None:
        sql += " LIMIT ?"
        params.append(int(limit))

    return [dict(b) for b in conn.execute(sql, params).fetchall()]


def ubah(conn, user_id, transaksi_id, jenis=None, jumlah=None, keterangan=None,
         tanggal=None, penabung=None, izinkan_saldo_minus=False):
    """Ubah satu transaksi yang sudah tercatat. False bila tidak ditemukan.

    Yang tidak diisi (None) dibiarkan seperti sebelumnya.
    """
    lama = ambil(conn, user_id, transaksi_id)
    if lama is None:
        return False

    jenis_baru = lama["jenis"] if jenis is None else jenis
    if jenis_baru not in (JENIS_MASUK, JENIS_KELUAR):
        raise ValidasiError("Jenis transaksi harus 'masuk' atau 'keluar'.")

    nilai = lama["jumlah"] if jumlah is None else parse_uang(jumlah)
    tgl = lama["tanggal"] if tanggal is None else parse_tanggal(tanggal)
    ket = (lama["keterangan"] if keterangan is None
           else _bersihkan_keterangan(keterangan))
    orang = lama["penabung"] if penabung is None else nama_penabung(penabung)

    if not izinkan_saldo_minus:
        # Saldo tanpa transaksi ini, lalu dihitung ulang dengan nilai barunya.
        # Perlu begini supaya menaikkan uang keluar yang sudah ada tetap
        # ketahuan kalau jadinya minus.
        efek_lama = lama["jumlah"] if lama["jenis"] == JENIS_MASUK else -lama["jumlah"]
        tanpa_ini = saldo(conn, user_id) - efek_lama
        efek_baru = nilai if jenis_baru == JENIS_MASUK else -nilai
        if tanpa_ini + efek_baru < 0:
            raise SaldoKurangError(tanpa_ini, nilai)

    conn.execute(
        "UPDATE transaksi SET jenis = ?, jumlah = ?, keterangan = ?, tanggal = ?,"
        " penabung = ? WHERE id = ? AND user_id = ?",
        (jenis_baru, nilai, ket, tgl, orang, transaksi_id, user_id),
    )
    conn.commit()
    return True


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
