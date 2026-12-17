#!/bin/bash
# Klik dua kali berkas ini untuk membuka Aplikasi Tabungan sebagai jendela
# desktop (tanpa browser). Datanya sama persis dengan versi web.

cd "$(dirname "$0")" || exit 1

echo "================================================"
echo "  Aplikasi Tabungan - versi desktop"
echo "================================================"
echo

# Versi desktop memakai tkinter. Python bawaan macOS di sebagian Mac memuat
# Tk 8.5 yang rusak dan langsung berhenti sendiri saat membuka jendela, jadi
# Python lain didahulukan. main.py tetap memeriksa ini sekali lagi dan memberi
# pesan yang jelas kalau Tk-nya bermasalah.
PY=""
for kandidat in /opt/miniconda3/bin/python3 /opt/homebrew/bin/python3 \
                /usr/local/bin/python3 /usr/bin/python3; do
    if [ -x "$kandidat" ]; then
        PY="$kandidat"
        break
    fi
done

if [ -z "$PY" ]; then
    echo "GAGAL: Python 3 tidak ditemukan di komputer ini."
    echo "Pasang dulu dari https://www.python.org/downloads/"
    echo
    echo "Tekan Enter untuk menutup jendela ini."
    read -r _
    exit 1
fi

echo "Python : $PY"
echo "Data   : $(pwd)/data/tabungan.db"
echo
echo "Jendela aplikasi akan muncul sebentar lagi."
echo

"$PY" main.py
KODE=$?

echo
if [ "$KODE" -ne 0 ]; then
    echo "Aplikasi berhenti dengan kode $KODE. Pesan galatnya ada di atas."
else
    echo "Aplikasi sudah ditutup."
fi
echo "Tekan Enter untuk menutup jendela ini."
read -r _
