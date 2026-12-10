"""Fungsi bantu: parsing & format nilai uang, dan validasi tanggal."""

from datetime import datetime

MAX_JUMLAH = 10 ** 15  # batas aman supaya tidak overflow tampilan


class ValidasiError(Exception):
    """Dipakai saat input dari pengguna tidak valid."""


def parse_uang(teks):
    """Ubah teks jumlah uang menjadi integer rupiah.

    Menerima bentuk umum: "50000", "50.000", "50,000", "Rp 50.000".
    """
    if teks is None:
        raise ValidasiError("Jumlah uang belum diisi.")

    bersih = str(teks).strip()
    if not bersih:
        raise ValidasiError("Jumlah uang belum diisi.")

    # Buang simbol mata uang dan pemisah ribuan
    for buang in ("rp", "RP", "Rp", "rP"):
        bersih = bersih.replace(buang, "")
    bersih = bersih.replace(".", "").replace(",", "").replace(" ", "").replace("_", "")

    if not bersih.isdigit():
        raise ValidasiError(
            "Jumlah uang harus berupa angka bulat tanpa tanda minus, contoh: 50000"
        )

    nilai = int(bersih)
    if nilai <= 0:
        raise ValidasiError("Jumlah uang harus lebih besar dari 0.")
    if nilai > MAX_JUMLAH:
        raise ValidasiError("Jumlah uang terlalu besar.")
    return nilai


def format_uang(nilai):
    """Format integer rupiah menjadi teks, contoh: -50000 -> '-Rp 50.000'."""
    nilai = int(nilai)
    tanda = "-" if nilai < 0 else ""
    angka = "{:,}".format(abs(nilai)).replace(",", ".")
    return "{}Rp {}".format(tanda, angka)


def parse_tanggal(teks):
    """Validasi tanggal format YYYY-MM-DD. Kosong -> tanggal hari ini."""
    if teks is None or not str(teks).strip():
        return datetime.now().strftime("%Y-%m-%d")

    bersih = str(teks).strip()
    try:
        return datetime.strptime(bersih, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ValidasiError("Format tanggal harus YYYY-MM-DD, contoh: 2026-12-09")


def sekarang():
    """Timestamp sekarang untuk kolom dibuat_pada."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
