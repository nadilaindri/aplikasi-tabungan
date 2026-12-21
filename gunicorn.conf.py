"""Konfigurasi gunicorn untuk server production.

gunicorn membaca file ini otomatis kalau namanya `gunicorn.conf.py` dan
berada di folder kerja, jadi perintah startnya cukup `gunicorn app:aplikasi`
tanpa deretan opsi panjang.

Kenapa nomor port dibaca di sini, bukan ditulis di perintah start:

Platform hosting memberi tahu port lewat variabel lingkungan PORT, dan nomornya
bisa berbeda tiap kali deploy. Kalau perintah startnya ditulis
`--bind 0.0.0.0:$PORT`, tulisan `$PORT` itu baru jadi angka kalau perintahnya
dijalankan lewat shell. Sebagian platform (Railway salah satunya) menjalankan
perintah start tanpa shell, jadi gunicorn menerima teks `$PORT` apa adanya dan
langsung berhenti dengan pesan "'$PORT' is not a valid port number".

Dibaca di sini, Python sendiri yang mengambil nilainya, jadi jalan di mana pun
tanpa bergantung pada shell.
"""

import os

# 8000 dipakai kalau PORT tidak diisi, misalnya waktu dijalankan di laptop.
bind = "0.0.0.0:" + os.environ.get("PORT", "8000")

# SQLite berupa satu file, jadi cukup satu proses dengan beberapa thread.
# Jangan dinaikkan jadi banyak worker di mesin yang berbeda: tulisannya bentrok.
workers = 2
threads = 4

timeout = 60

# "-" artinya log akses dicetak ke layar, supaya terbaca di panel log platform.
accesslog = "-"
