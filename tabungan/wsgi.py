"""Aplikasi web tabungan sebagai aplikasi WSGI.

WSGI adalah antarmuka standar Python antara aplikasi web dan server-nya. Dengan
bentuk ini, aplikasi yang sama bisa dijalankan oleh:

- server pengembangan bawaan Python (``python3 web.py``), dan
- server production seperti gunicorn (``gunicorn app:aplikasi``).

Routing, cookie, CSRF, dan header keamanan ada di sini; perakitan HTML-nya ada
di tabungan/tampilan.py.
"""

import os
import secrets
import sys
import traceback
from datetime import datetime
from http.cookies import SimpleCookie
from urllib.parse import parse_qs

from . import reset as reset_db
from . import sesi as sesi_db
from . import surel
from . import tampilan
from . import transaksi as trx
from .auth import (AuthError, TerlaluBanyakPercobaan, bersihkan_percobaan,
                   bersihkan_percobaan_username, cari_user, catat_gagal_login,
                   cek_batas_login, ganti_password, jumlah_gagal_login, login,
                   register)
from .database import connect
from .utils import ValidasiError

# Batas permintaan "lupa password", supaya kotak masuk orang tidak bisa dibanjiri.
BATAS_RESET_PER_AKUN = int(os.environ.get("TABUNGAN_BATAS_RESET", 5))
BATAS_RESET_PER_IP = int(os.environ.get("TABUNGAN_BATAS_RESET_IP", 20))
_KUNCI_RESET = "#permintaan-reset"

NAMA_COOKIE = "sesi_tabungan"

# --- Konfigurasi lewat variabel lingkungan (dipakai saat deploy) -----------
# HOST    : 127.0.0.1 saat lokal; isi 0.0.0.0 di dalam container
# PORT    : hampir semua platform hosting mengisi variabel ini sendiri
HOST_DEFAULT = os.environ.get("HOST", "127.0.0.1")
PORT_DEFAULT = int(os.environ.get("PORT", 8000))

# Nyalakan (=1) bila aplikasi berada di belakang reverse proxy / load balancer,
# supaya header X-Forwarded-* dari proxy dipercaya. Jangan dinyalakan kalau
# aplikasi diakses langsung, karena header itu bisa dipalsukan pengunjung.
DI_BELAKANG_PROXY = os.environ.get("TABUNGAN_BEHIND_PROXY", "0") == "1"

# auto = cookie diberi flag Secure begitu permintaan datang lewat https
COOKIE_SECURE = os.environ.get("TABUNGAN_COOKIE_SECURE", "auto").lower()

BATAS_BODY = 1_000_000  # 1 MB, lebih dari cukup untuk form aplikasi ini


# --------------------------------------------------------------------------
# Bantuan permintaan & respon
# --------------------------------------------------------------------------
def _skema(environ):
    """http atau https, dengan memperhitungkan proxy bila diizinkan."""
    if DI_BELAKANG_PROXY:
        diteruskan = environ.get("HTTP_X_FORWARDED_PROTO", "")
        if diteruskan:
            return diteruskan.split(",")[0].strip().lower()
    return environ.get("wsgi.url_scheme", "http").lower()


def _alamat_ip(environ):
    """IP pengunjung, dipakai untuk membatasi percobaan login."""
    if DI_BELAKANG_PROXY:
        diteruskan = environ.get("HTTP_X_FORWARDED_FOR", "")
        if diteruskan:
            return diteruskan.split(",")[0].strip()
    return environ.get("REMOTE_ADDR", "-")


def _pakai_secure(environ):
    if COOKIE_SECURE in ("1", "true", "ya"):
        return True
    if COOKIE_SECURE in ("0", "false", "tidak"):
        return False
    return _skema(environ) == "https"


def _cookie_sesi(nilai, environ, hapus=False):
    bagian = ["{}={}".format(NAMA_COOKIE, nilai or ""), "Path=/", "HttpOnly",
              "SameSite=Strict"]
    if _pakai_secure(environ):
        bagian.append("Secure")
    if hapus:
        bagian.append("Max-Age=0")
    else:
        bagian.append("Max-Age={}".format(sesi_db.UMUR_SESI_DETIK))
    return "; ".join(bagian)


def _token_dari_cookie(environ):
    mentah = environ.get("HTTP_COOKIE")
    if not mentah:
        return None
    try:
        kue = SimpleCookie(mentah)
    except Exception:
        return None
    morsel = kue.get(NAMA_COOKIE)
    return morsel.value if morsel else None


def _baca_form(environ):
    try:
        panjang = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        return {}
    if panjang <= 0 or panjang > BATAS_BODY:
        return {}
    mentah = environ["wsgi.input"].read(panjang).decode("utf-8", "replace")
    data = parse_qs(mentah, keep_blank_values=True)
    return {k: v[0] for k, v in data.items()}


def _header_keamanan(environ):
    header = [
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"),
        ("X-Frame-Options", "DENY"),
        ("Referrer-Policy", "same-origin"),
    ]
    if _skema(environ) == "https":
        header.append(
            ("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        )
    return header


def _html(isi, status=200, cookie=None, hapus_cookie=False):
    return {"status": status, "html": isi, "cookie": cookie,
            "hapus_cookie": hapus_cookie, "lokasi": None}


def _alihkan(lokasi="/", cookie=None, hapus_cookie=False):
    return {"status": 303, "html": "", "cookie": cookie,
            "hapus_cookie": hapus_cookie, "lokasi": lokasi}


def _aset(isi, tipe, umur=86400):
    """Berkas statis seperti ikon tab: bukan HTML, dan boleh disimpan browser.

    Halaman biasa dikirim dengan Cache-Control: no-store supaya saldo tidak
    tertinggal di cache. Ikon tidak mengandung data siapa pun, jadi justru
    sebaiknya disimpan browser daripada diminta ulang terus-menerus.
    """
    return {"status": 200, "html": isi, "cookie": None,
            "hapus_cookie": False, "lokasi": None, "tipe": tipe,
            "cache": "public, max-age={}".format(umur)}


TEKS_STATUS = {
    200: "200 OK", 303: "303 See Other", 400: "400 Bad Request",
    401: "401 Unauthorized", 403: "403 Forbidden", 404: "404 Not Found",
    405: "405 Method Not Allowed", 429: "429 Too Many Requests",
    500: "500 Internal Server Error",
}


def _hari_ini():
    return datetime.now().strftime("%Y-%m-%d")


def _halaman_token_tidak_sah():
    return tampilan.halaman_pesan_auth(
        "Tautan tidak berlaku",
        "Tautan reset ini sudah kedaluwarsa, sudah pernah dipakai, atau tidak "
        "dikenali. Minta tautan baru lewat halaman Lupa password.",
        tautan="/lupa-password", tautan_teks="Minta tautan baru", galat=True,
    )


# --------------------------------------------------------------------------
# Aplikasi
# --------------------------------------------------------------------------
class Aplikasi(object):
    """Aplikasi WSGI. Satu instance melayani semua permintaan."""

    def __init__(self, db_path=None):
        self.db_path = db_path
        # Pastikan skema ada sejak awal, bukan saat permintaan pertama datang.
        conn = connect(db_path)
        try:
            sesi_db.bersihkan(conn)
        finally:
            conn.close()

    # --- titik masuk WSGI ---------------------------------------------
    def __call__(self, environ, start_response):
        try:
            hasil = self._rutekan(environ)
        except Exception:  # jangan sampai traceback bocor ke pengunjung
            traceback.print_exc(file=sys.stderr)
            hasil = _html(
                tampilan.kerangka(
                    "Terjadi kesalahan",
                    "<div class='kartu'><h2>Terjadi kesalahan</h2>"
                    "<p>Maaf, ada yang tidak beres di server. Coba lagi "
                    "sebentar lagi.</p><p><a href='/'>Ke halaman utama</a></p>"
                    "</div>",
                ),
                status=500,
            )

        badan = hasil["html"] or ""
        isi = badan if isinstance(badan, bytes) else badan.encode("utf-8")
        header = [("Content-Length", str(len(isi)))] + _header_keamanan(environ)

        # Aset statis menimpa Cache-Control bawaan yang no-store.
        cache = hasil.get("cache")
        if cache:
            header = [(k, v) for k, v in header if k.lower() != "cache-control"]
            header.append(("Cache-Control", cache))

        if hasil["lokasi"]:
            header.append(("Location", hasil["lokasi"]))
        else:
            header.append(
                ("Content-Type", hasil.get("tipe") or "text/html; charset=utf-8")
            )
        if hasil["cookie"]:
            header.append(("Set-Cookie", _cookie_sesi(hasil["cookie"], environ)))
        elif hasil["hapus_cookie"]:
            header.append(
                ("Set-Cookie", _cookie_sesi("", environ, hapus=True))
            )

        start_response(TEKS_STATUS.get(hasil["status"], "200 OK"), header)
        if environ.get("REQUEST_METHOD") == "HEAD":
            return [b""]
        return [isi]

    # --- routing ------------------------------------------------------
    def _rutekan(self, environ):
        metode = environ.get("REQUEST_METHOD", "GET").upper()
        jalur = environ.get("PATH_INFO", "/") or "/"

        if jalur == "/favicon.svg":
            return _aset(tampilan.FAVICON_SVG, "image/svg+xml")
        if jalur in tampilan.BERKAS_STATIS:
            lokasi, tipe = tampilan.BERKAS_STATIS[jalur]
            try:
                with open(lokasi, "rb") as berkas:
                    return _aset(berkas.read(), tipe)
            except OSError:
                # Wajar: berkasnya memang pilihan pemiliknya, bukan keharusan.
                return _html("", status=404)
        if jalur in ("/favicon.ico", "/robots.txt"):
            return _html("", status=404)
        if jalur == "/sehat":  # dipakai health check platform hosting
            return _html("ok")

        conn = connect(self.db_path)
        try:
            if metode in ("GET", "HEAD"):
                return self._get(conn, environ, jalur)
            if metode == "POST":
                return self._post(conn, environ, jalur)
            return _html(
                tampilan.kerangka("Metode tidak didukung", "<p>405</p>"),
                status=405,
            )
        finally:
            conn.close()

    # --- GET ----------------------------------------------------------
    def _get(self, conn, environ, jalur):
        token = _token_dari_cookie(environ)
        sesi = sesi_db.ambil(conn, token)

        if jalur == "/login":
            if sesi:
                return _alihkan("/")
            return _html(tampilan.halaman_login())

        if jalur == "/lupa-password":
            if sesi:
                return _alihkan("/")
            return _html(tampilan.halaman_lupa_password())

        if jalur == "/reset-password":
            kueri = parse_qs(environ.get("QUERY_STRING", ""))
            token = (kueri.get("token") or [""])[0]
            if reset_db.ambil(conn, token) is None:
                return _html(_halaman_token_tidak_sah(), status=400)
            return _html(tampilan.halaman_reset_password(token))

        if jalur == "/ubah":
            if not sesi:
                return _html(tampilan.halaman_login(), status=401)
            kueri = parse_qs(environ.get("QUERY_STRING", ""))
            id_teks = (kueri.get("id") or [""])[0].strip()
            data = None
            if id_teks.isdigit():
                data = trx.ambil(conn, sesi["user"]["id"], int(id_teks))
            if data is None:
                sesi_db.simpan_pesan(conn, token,
                                     galat="Transaksi tidak ditemukan.")
                return _alihkan("/")
            return _html(tampilan.halaman_ubah(sesi["user"], data, sesi["csrf"]))

        if jalur != "/":
            return _html(
                tampilan.kerangka(
                    "Tidak ditemukan",
                    "<div class='kartu'><h2>404</h2>"
                    "<p>Halaman tidak ada. <a href='/'>Ke halaman utama</a></p>"
                    "</div>",
                ),
                status=404,
            )

        if not sesi:
            return _html(tampilan.halaman_login())

        kueri = parse_qs(environ.get("QUERY_STRING", ""))
        pilihan = (kueri.get("filter") or ["semua"])[0]
        jenis = {"masuk": trx.JENIS_MASUK, "keluar": trx.JENIS_KELUAR}.get(pilihan)
        if jenis is None:
            pilihan = "semua"

        # Nama yang tidak dikenal (alamat diketik sendiri, atau nama yang
        # sudah diganti) diperlakukan seperti tanpa saringan, bukan galat.
        try:
            orang = trx.nama_penabung((kueri.get("orang") or [""])[0])
        except ValidasiError:
            orang = None

        # Tahun tidak divalidasi di sini: tampilan yang tahu tahun mana saja
        # yang ada isinya, dan tahun asing otomatis jatuh ke tahun terbaru.
        tahun = (kueri.get("tahun") or [""])[0].strip()

        pesan, galat = sesi_db.ambil_pesan(conn, token)
        sesi_db.perpanjang(conn, token)
        user_id = sesi["user"]["id"]
        return _html(tampilan.halaman_dashboard(
            sesi["user"],
            trx.ringkasan(conn, user_id),
            trx.daftar(conn, user_id, jenis=jenis, penabung=orang),
            pilihan,
            sesi["csrf"],
            _hari_ini(),
            pesan,
            galat,
            orang_aktif=orang,
            tahun_aktif=tahun,
        ))

    # --- POST ---------------------------------------------------------
    def _post(self, conn, environ, jalur):
        form = _baca_form(environ)

        if jalur == "/login":
            return self._post_login(conn, environ, form)
        if jalur == "/daftar":
            return self._post_daftar(conn, environ, form)
        if jalur == "/lupa-password":
            return self._post_lupa_password(conn, environ, form)
        if jalur == "/reset-password":
            return self._post_reset_password(conn, form)

        token = _token_dari_cookie(environ)
        sesi = sesi_db.ambil(conn, token)
        if not sesi:
            return _html(
                tampilan.halaman_login(
                    galat="Sesi sudah berakhir. Silakan login lagi."),
                status=401,
            )
        if not self._csrf_valid(sesi, form):
            return _html(
                tampilan.kerangka(
                    "Permintaan ditolak",
                    "<div class='kartu'><div class='pesan galat'>"
                    "Token keamanan tidak cocok. Muat ulang halaman lalu coba "
                    "lagi.</div><p><a href='/'>Ke halaman utama</a></p></div>"),
                status=403,
            )

        if jalur == "/logout":
            sesi_db.hapus(conn, token)
            return _html(
                tampilan.halaman_login(pesan="Kamu sudah logout. Sampai jumpa!"),
                hapus_cookie=True,
            )
        if jalur == "/transaksi":
            return self._post_transaksi(conn, token, sesi, form)
        if jalur == "/ubah":
            return self._post_ubah(conn, token, sesi, form)
        if jalur == "/hapus":
            return self._post_hapus(conn, token, sesi, form)

        return _html(tampilan.kerangka("Tidak ditemukan", "<p>404</p>"),
                     status=404)

    @staticmethod
    def _csrf_valid(sesi, form):
        dikirim = form.get("csrf") or ""
        return bool(dikirim) and secrets.compare_digest(dikirim, sesi["csrf"])

    def _post_login(self, conn, environ, form):
        username = form.get("username")
        ip = _alamat_ip(environ)
        try:
            cek_batas_login(conn, username, ip)
            user = login(conn, username, form.get("password"))
        except TerlaluBanyakPercobaan as err:
            return _html(
                tampilan.halaman_login(galat=str(err),
                                       nilai={"username": username}),
                status=429,
            )
        except (AuthError, ValidasiError) as err:
            catat_gagal_login(conn, username, ip)
            return _html(
                tampilan.halaman_login(galat=str(err),
                                       nilai={"username": username}),
                status=401,
            )

        bersihkan_percobaan(conn, username, ip)
        sesi_db.bersihkan(conn)
        return _alihkan("/", cookie=sesi_db.buat(conn, user["id"]))

    def _post_daftar(self, conn, environ, form):
        nilai = {"nama": form.get("nama"),
                 "daftar_username": form.get("username"),
                 "email": form.get("email")}
        if form.get("password") != form.get("password2"):
            return _html(
                tampilan.halaman_login(
                    galat="Password dan ulangi password tidak sama.",
                    nilai=nilai, tab="daftar"),
                status=400,
            )
        try:
            register(conn, form.get("username"), form.get("password"),
                     form.get("nama"), form.get("email"))
            user = login(conn, form.get("username"), form.get("password"))
        except (AuthError, ValidasiError) as err:
            return _html(
                tampilan.halaman_login(galat=str(err), nilai=nilai,
                                       tab="daftar"),
                status=400,
            )
        return _alihkan("/", cookie=sesi_db.buat(conn, user["id"]))

    # --- lupa password ------------------------------------------------
    def _post_lupa_password(self, conn, environ, form):
        identitas = (form.get("identitas") or "").strip()
        ip = _alamat_ip(environ)

        if not identitas:
            return _html(
                tampilan.halaman_lupa_password(
                    galat="Isi dulu username atau email akunmu."),
                status=400,
            )

        # Batas per IP, supaya tidak dipakai membanjiri kotak masuk orang.
        if jumlah_gagal_login(conn, _KUNCI_RESET, ip) >= BATAS_RESET_PER_IP:
            return _html(
                tampilan.halaman_lupa_password(
                    galat="Terlalu banyak permintaan dari koneksi ini. "
                          "Coba lagi beberapa saat lagi.",
                    nilai={"identitas": identitas}),
                status=429,
            )
        catat_gagal_login(conn, _KUNCI_RESET, ip)

        menit = max(1, reset_db.UMUR_TOKEN_DETIK // 60)
        user = cari_user(conn, identitas)
        if user and user.get("email"):
            terlalu_sering = (
                reset_db.jumlah_permintaan_terakhir(conn, user["id"])
                >= BATAS_RESET_PER_AKUN
            )
            if not terlalu_sering:
                reset_db.bersihkan(conn)
                token = reset_db.buat(conn, user["id"])
                tautan = "{}/reset-password?token={}".format(
                    surel.alamat_dasar(environ), token)
                surel.kirim_tautan_reset(
                    user["email"], user["nama"], tautan, menit)

        # Pesannya selalu sama, berhasil atau tidak, supaya tidak ketahuan
        # username/email mana yang terdaftar.
        return _html(tampilan.halaman_pesan_auth(
            "Cek emailmu",
            "Kalau akun itu ada dan punya email terdaftar, tautan untuk membuat "
            "password baru sudah dikirim. Tautannya berlaku {} menit dan hanya "
            "bisa dipakai sekali.".format(menit),
        ))

    def _post_reset_password(self, conn, form):
        token = (form.get("token") or "").strip()
        data = reset_db.ambil(conn, token)
        if data is None:
            return _html(_halaman_token_tidak_sah(), status=400)

        if form.get("password") != form.get("password2"):
            return _html(
                tampilan.halaman_reset_password(
                    token, galat="Password dan ulangi password tidak sama."),
                status=400,
            )

        try:
            ganti_password(conn, data["user_id"], form.get("password"))
        except (AuthError, ValidasiError) as err:
            return _html(
                tampilan.halaman_reset_password(token, galat=str(err)),
                status=400,
            )

        # Token hangus, semua sesi lama diputus, dan catatan login gagal
        # dibersihkan supaya pemiliknya bisa langsung masuk.
        reset_db.pakai(conn, token)
        reset_db.batalkan_milik(conn, data["user_id"])
        sesi_db.hapus_semua_milik(conn, data["user_id"])
        bersihkan_percobaan_username(conn, data["username"])

        return _html(
            tampilan.halaman_login(
                pesan="Password berhasil diganti. Silakan login dengan "
                      "password barumu."),
            hapus_cookie=True,
        )

    def _post_transaksi(self, conn, token, sesi, form):
        jenis = form.get("jenis")
        if jenis not in (trx.JENIS_MASUK, trx.JENIS_KELUAR):
            sesi_db.simpan_pesan(conn, token,
                                 galat="Jenis transaksi tidak dikenal.")
            return _alihkan("/")

        try:
            trx.tambah(
                conn, sesi["user"]["id"], jenis,
                form.get("jumlah"), form.get("keterangan"), form.get("tanggal"),
                izinkan_saldo_minus=(form.get("paksa") == "1"),
                penabung=form.get("penabung"),
            )
        except trx.SaldoKurangError as err:
            return _html(
                tampilan.halaman_konfirmasi_minus(str(err), form, sesi["csrf"])
            )
        except ValidasiError as err:
            sesi_db.simpan_pesan(conn, token, galat=str(err))
            return _alihkan("/")

        label = "Uang masuk" if jenis == trx.JENIS_MASUK else "Uang keluar"
        sesi_db.simpan_pesan(conn, token,
                             pesan="{} berhasil dicatat.".format(label))
        return _alihkan("/")

    def _post_ubah(self, conn, token, sesi, form):
        id_teks = (form.get("id") or "").strip()
        if not id_teks.isdigit():
            sesi_db.simpan_pesan(conn, token, galat="ID transaksi tidak valid.")
            return _alihkan("/")
        transaksi_id = int(id_teks)

        jenis = form.get("jenis")
        if jenis not in (trx.JENIS_MASUK, trx.JENIS_KELUAR):
            sesi_db.simpan_pesan(conn, token,
                                 galat="Jenis transaksi tidak dikenal.")
            return _alihkan("/")

        try:
            berhasil = trx.ubah(
                conn, sesi["user"]["id"], transaksi_id, jenis=jenis,
                jumlah=form.get("jumlah"), keterangan=form.get("keterangan"),
                tanggal=form.get("tanggal"), penabung=form.get("penabung"),
                izinkan_saldo_minus=(form.get("paksa") == "1"),
            )
        except trx.SaldoKurangError as err:
            return _html(tampilan.halaman_konfirmasi_minus(
                str(err), form, sesi["csrf"], aksi="/ubah"))
        except ValidasiError as err:
            # Kembali ke formnya lengkap dengan isian lama, bukan dibuang ke
            # halaman utama: yang salah tinggal dibetulkan di tempat.
            data = trx.ambil(conn, sesi["user"]["id"], transaksi_id)
            if data is None:
                sesi_db.simpan_pesan(conn, token, galat=str(err))
                return _alihkan("/")
            return _html(
                tampilan.halaman_ubah(sesi["user"], data, sesi["csrf"],
                                      galat=str(err)),
                status=400,
            )

        if berhasil:
            sesi_db.simpan_pesan(conn, token, pesan="Transaksi diperbarui.")
        else:
            sesi_db.simpan_pesan(conn, token, galat="Transaksi tidak ditemukan.")
        return _alihkan("/")

    def _post_hapus(self, conn, token, sesi, form):
        id_teks = (form.get("id") or "").strip()
        if not id_teks.isdigit():
            sesi_db.simpan_pesan(conn, token, galat="ID transaksi tidak valid.")
            return _alihkan("/")

        terhapus = trx.hapus(conn, sesi["user"]["id"], int(id_teks))
        if terhapus:
            sesi_db.simpan_pesan(conn, token, pesan="Transaksi dihapus.")
        else:
            sesi_db.simpan_pesan(conn, token, galat="Transaksi tidak ditemukan.")
        return _alihkan("/")


def buat_aplikasi(db_path=None):
    """Buat aplikasi WSGI. Inilah yang diberikan ke gunicorn."""
    return Aplikasi(db_path)


# --------------------------------------------------------------------------
# Server pengembangan (bukan untuk production)
# --------------------------------------------------------------------------
def buat_server(port=None, db_path=None, senyap=False, host=None):
    """Server bawaan Python untuk dipakai saat mengembangkan dan menguji.

    Untuk production pakai gunicorn (lihat Procfile / Dockerfile).
    """
    from socketserver import ThreadingMixIn
    from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

    class Penangan(WSGIRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            if not senyap:
                sys.stderr.write("[web] {} - {}\n".format(
                    self.address_string(), format % args))

    class ServerBerutas(ThreadingMixIn, WSGIServer):
        daemon_threads = True

    return make_server(
        host if host is not None else HOST_DEFAULT,
        PORT_DEFAULT if port is None else port,
        buat_aplikasi(db_path),
        server_class=ServerBerutas,
        handler_class=Penangan,
    )


def jalankan(port=None, db_path=None, host=None):
    server = buat_server(port, db_path, host=host)
    alamat_tampil = server.server_address[0]
    if alamat_tampil in ("0.0.0.0", "::"):
        alamat_tampil = "127.0.0.1"
    alamat = "http://{}:{}".format(alamat_tampil, server.server_address[1])
    print("Aplikasi Tabungan (web) berjalan di {}".format(alamat))
    print("Buka alamat itu di browser. Tekan Ctrl+C untuk berhenti.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer dihentikan.")
    finally:
        server.server_close()
