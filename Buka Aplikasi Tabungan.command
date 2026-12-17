#!/bin/bash
# Klik dua kali berkas ini di Finder untuk membuka Aplikasi Tabungan di browser.
#
# Berkas .command adalah skrip biasa yang bisa dijalankan Finder lewat Terminal.
# Jendela Terminal yang muncul ITU servernya — selama jendela itu terbuka,
# aplikasinya hidup. Tutup jendelanya (atau tekan Ctrl+C) untuk menghentikan.

# Pindah ke folder tempat berkas ini berada, bukan folder tempat Terminal
# kebetulan dibuka. Dengan begini foldernya boleh dipindah ke mana saja.
cd "$(dirname "$0")" || exit 1

echo "================================================"
echo "  Aplikasi Tabungan"
echo "================================================"
echo

# --- Cari Python yang bisa dipakai ------------------------------------------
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

# --- Cari port yang masih kosong --------------------------------------------
# Kalau 8000 sedang dipakai (misal servernya sudah pernah dibuka), naik ke
# 8001, 8002, dan seterusnya. Supaya klik dua kali tidak pernah gagal cuma
# gara-gara port bentrok.
PORT=$("$PY" - <<'PILIH_PORT'
import socket
for p in range(8000, 8050):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", p))
        print(p)
        break
    except OSError:
        continue
    finally:
        s.close()
PILIH_PORT
)

if [ -z "$PORT" ]; then
    echo "GAGAL: tidak ada port kosong antara 8000-8049."
    echo
    echo "Tekan Enter untuk menutup jendela ini."
    read -r _
    exit 1
fi

ALAMAT="http://127.0.0.1:$PORT"

# --- Buka browser sesaat setelah server siap --------------------------------
(
    for _ in $(seq 1 30); do
        if curl -s -o /dev/null "$ALAMAT/sehat" 2>/dev/null; then
            open "$ALAMAT"
            exit 0
        fi
        sleep 0.2
    done
) &

echo "Alamat     : $ALAMAT"
echo "Python     : $PY"
echo "Data       : $(pwd)/data/tabungan.db"
echo
echo "Browser akan terbuka sendiri sebentar lagi."
echo "JANGAN tutup jendela ini selama kamu memakai aplikasinya."
echo "Untuk berhenti: tekan Ctrl+C, atau tutup jendela ini."
echo

"$PY" web.py --port "$PORT"

echo
echo "Server sudah berhenti. Jendela ini boleh ditutup."
echo "Tekan Enter untuk menutup."
read -r _
