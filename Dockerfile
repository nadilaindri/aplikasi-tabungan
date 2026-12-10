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

# Jalan sebagai pengguna biasa, bukan root.
RUN useradd --create-home --uid 1000 tabungan \
    && mkdir -p /data \
    && chown -R tabungan:tabungan /data /app
USER tabungan

VOLUME ["/data"]
EXPOSE 8000

CMD ["sh", "-c", "gunicorn app:aplikasi --bind 0.0.0.0:${PORT:-8000} --workers 2 --threads 4 --timeout 60 --access-logfile -"]
