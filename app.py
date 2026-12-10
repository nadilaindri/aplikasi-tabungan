"""Titik masuk WSGI untuk server production (gunicorn, uWSGI, waitress).

Jalankan dengan:
    gunicorn app:aplikasi --bind 0.0.0.0:8000 --workers 2 --threads 4

Lokasi database diambil dari variabel lingkungan TABUNGAN_DB. Saat deploy,
arahkan ke disk permanen, misal TABUNGAN_DB=/data/tabungan.db, supaya datanya
tidak hilang setiap kali aplikasi di-deploy ulang.
"""

from tabungan.wsgi import buat_aplikasi

aplikasi = buat_aplikasi()

# Alias bahasa Inggris, karena sebagian platform mencari nama "app"
app = aplikasi
