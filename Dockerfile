FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Database ditaruh di /data supaya bisa dipasangi disk permanen.
# Tanpa disk permanen, datanya hilang setiap kali container dibuat ulang.
ENV HOST=0.0.0.0 \
    PORT=8000 \
    TABUNGAN_DB=/data/tabungan.db \
    TABUNGAN_BEHIND_PROXY=1

# Folder tempat disk permanen dipasang.
#
# Sengaja TIDAK memakai instruksi VOLUME. Railway menolak Dockerfile yang
# memakainya: "docker VOLUME is not supported, use Railway Volumes" — di sana
# volume dipasang lewat panel Settings, bukan dari file ini. Platform lain
# (Fly.io, Render) juga memasang disknya sendiri, jadi barisnya memang tidak
# dibutuhkan di mana pun.
RUN mkdir -p /data

# Container ini berjalan sebagai root. Volume yang dipasang platform biasanya
# dimiliki root, jadi pengguna biasa tidak bisa menulis database ke sana.
# Tiap container berdiri sendiri dan tidak berbagi dengan siapa pun, jadi
# risikonya kecil. Kalau nanti pindah ke platform yang bisa menyetel pemilik
# volume ke uid 1000, dua baris ini bisa dihidupkan lagi:
#   RUN useradd --create-home --uid 1000 tabungan && chown -R tabungan /data /app
#   USER tabungan

EXPOSE 8000

CMD ["sh", "-c", "gunicorn app:aplikasi --bind 0.0.0.0:${PORT:-8000} --workers 2 --threads 4 --timeout 60 --access-logfile -"]
