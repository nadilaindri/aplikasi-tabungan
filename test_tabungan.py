#!/usr/bin/env python3
"""Pengujian logika aplikasi tabungan.

Jalankan: python3 -m unittest -v test_tabungan.py
"""

import http.cookiejar
import os
import re
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from tabungan import transaksi as trx
from tabungan.auth import (PANJANG_PASSWORD_MIN, AuthError, Sesi, login,
                           register)
from tabungan.database import connect
from tabungan.utils import ValidasiError, format_uang, parse_tanggal, parse_uang


class TestUtils(unittest.TestCase):
    def test_parse_uang_menerima_berbagai_format(self):
        self.assertEqual(parse_uang("50000"), 50000)
        self.assertEqual(parse_uang("50.000"), 50000)
        self.assertEqual(parse_uang("Rp 1.250.000"), 1250000)
        self.assertEqual(parse_uang(75000), 75000)

    def test_parse_uang_menolak_nilai_tidak_valid(self):
        for buruk in ("", "   ", "abc", "-5000", "0", "12.5x", None):
            with self.assertRaises(ValidasiError):
                parse_uang(buruk)

    def test_format_uang(self):
        self.assertEqual(format_uang(1250000), "Rp 1.250.000")
        self.assertEqual(format_uang(-50000), "-Rp 50.000")
        self.assertEqual(format_uang(0), "Rp 0")

    def test_parse_tanggal(self):
        self.assertEqual(parse_tanggal("2026-12-09"), "2026-12-09")
        self.assertEqual(len(parse_tanggal("")), 10)  # default hari ini
        with self.assertRaises(ValidasiError):
            parse_tanggal("09/12/2026")
        with self.assertRaises(ValidasiError):
            parse_tanggal("2026-13-40")


class BasisTest(unittest.TestCase):
    def setUp(self):
        self.conn = connect(":memory:")
        self.sesi = Sesi(self.conn)

    def tearDown(self):
        self.conn.close()


class TestAuth(BasisTest):
    def test_register_lalu_login(self):
        register(self.conn, "nadila", "rahasia123456", "Nadila")
        user = login(self.conn, "nadila", "rahasia123456")
        self.assertEqual(user["username"], "nadila")
        self.assertEqual(user["nama"], "Nadila")

    def test_password_tidak_disimpan_polos(self):
        register(self.conn, "nadila", "rahasia123456", "Nadila")
        baris = self.conn.execute(
            "SELECT password_hash, salt FROM users WHERE username = 'nadila'"
        ).fetchone()
        self.assertNotIn("rahasia123456", baris["password_hash"])
        self.assertEqual(len(baris["salt"]), 32)

    def test_username_tidak_boleh_ganda(self):
        register(self.conn, "nadila", "rahasia123456", "Nadila")
        with self.assertRaises(AuthError):
            register(self.conn, "NADILA", "lainnya123456", "Nadila Lain")

    def test_login_password_salah(self):
        register(self.conn, "nadila", "rahasia123456", "Nadila")
        with self.assertRaises(AuthError):
            login(self.conn, "nadila", "rahasia124")

    def test_login_user_tidak_ada(self):
        with self.assertRaises(AuthError):
            login(self.conn, "hantu", "apapun123")

    def test_validasi_pendaftaran(self):
        with self.assertRaises(ValidasiError):
            register(self.conn, "ab", "rahasia123456", "Pendek")  # username < 3
        with self.assertRaises(ValidasiError):
            # Satu karakter kurang dari batas, berapa pun batasnya disetel.
            register(self.conn, "nadila",
                     "a" * (PANJANG_PASSWORD_MIN - 1), "Nadila")
        with self.assertRaises(ValidasiError):
            register(self.conn, "nadila", "rahasia123456", "   ")  # nama kosong
        with self.assertRaises(ValidasiError):
            register(self.conn, "nadila spasi", "rahasia123456", "Nadila")

    def test_sesi_login_logout(self):
        self.sesi.daftar_lalu_masuk("nadila", "rahasia123456", "Nadila")
        self.assertTrue(self.sesi.aktif)

        keluar = self.sesi.keluar()
        self.assertEqual(keluar["username"], "nadila")
        self.assertFalse(self.sesi.aktif)

        # Setelah logout, operasi butuh login lagi
        with self.assertRaises(AuthError):
            self.sesi.user_id()


class TestTransaksi(BasisTest):
    def setUp(self):
        BasisTest.setUp(self)
        self.user = self.sesi.daftar_lalu_masuk("nadila", "rahasia123456", "Nadila")
        self.uid = self.user["id"]

    def test_saldo_awal_nol(self):
        self.assertEqual(trx.saldo(self.conn, self.uid), 0)

    def test_uang_masuk_menambah_saldo(self):
        trx.tambah_masuk(self.conn, self.uid, "500.000", "Gaji", "2026-12-01")
        trx.tambah_masuk(self.conn, self.uid, 250000, "Bonus", "2026-12-02")
        self.assertEqual(trx.saldo(self.conn, self.uid), 750000)

    def test_uang_keluar_mengurangi_saldo(self):
        trx.tambah_masuk(self.conn, self.uid, 500000, "Gaji")
        trx.tambah_keluar(self.conn, self.uid, 120000, "Belanja")
        self.assertEqual(trx.saldo(self.conn, self.uid), 380000)

    def test_uang_keluar_melebihi_saldo_ditolak(self):
        trx.tambah_masuk(self.conn, self.uid, 100000, "Setoran")
        with self.assertRaises(trx.SaldoKurangError):
            trx.tambah_keluar(self.conn, self.uid, 150000, "Kebanyakan")
        self.assertEqual(trx.saldo(self.conn, self.uid), 100000)

    def test_uang_keluar_minus_bila_diizinkan(self):
        trx.tambah_keluar(self.conn, self.uid, 50000, "Minus",
                          izinkan_saldo_minus=True)
        self.assertEqual(trx.saldo(self.conn, self.uid), -50000)

    def test_ringkasan(self):
        trx.tambah_masuk(self.conn, self.uid, 300000, "Setoran")
        trx.tambah_keluar(self.conn, self.uid, 100000, "Tarik")
        info = trx.ringkasan(self.conn, self.uid)
        self.assertEqual(info["total_masuk"], 300000)
        self.assertEqual(info["total_keluar"], 100000)
        self.assertEqual(info["saldo"], 200000)
        self.assertEqual(info["jumlah_transaksi"], 2)

    def test_daftar_urut_terbaru_dan_filter(self):
        trx.tambah_masuk(self.conn, self.uid, 100000, "Lama", "2026-11-01")
        trx.tambah_masuk(self.conn, self.uid, 200000, "Baru", "2026-12-01")
        trx.tambah_keluar(self.conn, self.uid, 50000, "Tarik", "2026-12-05")

        semua = trx.daftar(self.conn, self.uid)
        self.assertEqual([b["keterangan"] for b in semua], ["Tarik", "Baru", "Lama"])

        masuk = trx.daftar(self.conn, self.uid, jenis=trx.JENIS_MASUK)
        self.assertEqual(len(masuk), 2)
        keluar = trx.daftar(self.conn, self.uid, jenis=trx.JENIS_KELUAR)
        self.assertEqual(len(keluar), 1)

    def test_hapus_transaksi(self):
        tid = trx.tambah_masuk(self.conn, self.uid, 100000, "Salah input")
        self.assertTrue(trx.hapus(self.conn, self.uid, tid))
        self.assertEqual(trx.saldo(self.conn, self.uid), 0)
        self.assertFalse(trx.hapus(self.conn, self.uid, tid))  # sudah tidak ada

    def test_jumlah_tidak_valid_ditolak(self):
        for buruk in ("abc", "-1000", "0", ""):
            with self.assertRaises(ValidasiError):
                trx.tambah_masuk(self.conn, self.uid, buruk, "Tes")
        self.assertEqual(trx.ringkasan(self.conn, self.uid)["jumlah_transaksi"], 0)

    def test_data_antar_pengguna_terpisah(self):
        trx.tambah_masuk(self.conn, self.uid, 500000, "Punya Nadila")

        self.sesi.keluar()
        user2 = self.sesi.daftar_lalu_masuk("budi", "rahasia123456", "Budi")
        self.assertEqual(trx.saldo(self.conn, user2["id"]), 0)
        self.assertEqual(trx.daftar(self.conn, user2["id"]), [])

        # Budi tidak bisa menghapus transaksi Nadila
        milik_nadila = trx.daftar(self.conn, self.uid)[0]
        self.assertFalse(trx.hapus(self.conn, user2["id"], milik_nadila["id"]))
        self.assertEqual(trx.saldo(self.conn, self.uid), 500000)


class TestGUIDibangun(unittest.TestCase):
    """Smoke test: layar GUI bisa dibangun tanpa error (jendela disembunyikan)."""

    def test_layar_login_dan_dashboard(self):
        # Tk 8.5 bawaan macOS bisa abort (bukan raise), yang akan mematikan
        # seluruh test runner. Jadi dicek dulu lewat proses terpisah.
        from main import tk_sehat
        sehat, pesan = tk_sehat()
        if not sehat:
            raise unittest.SkipTest("Tk tidak bisa membuka jendela: {}".format(pesan))

        try:
            from tabungan.gui import AplikasiTabungan
            app = AplikasiTabungan(":memory:")
        except Exception as err:
            raise unittest.SkipTest("GUI tidak bisa diuji di sini: {}".format(err))

        try:
            app.withdraw()
            self.assertEqual(app.layar.__class__.__name__, "LayarLogin")

            app.sesi.daftar_lalu_masuk("nadila", "rahasia123456", "Nadila")
            app.tampilkan_dashboard()
            self.assertEqual(app.layar.__class__.__name__, "LayarDashboard")

            from tabungan import transaksi as t
            t.tambah_masuk(app.conn, app.sesi.user_id(), 150000, "Setoran")
            app.layar.muat_ulang()
            self.assertEqual(app.layar.var_saldo.get(), "Rp 150.000")
            self.assertEqual(len(app.layar.tabel.get_children()), 1)

            app.logout()
            self.assertEqual(app.layar.__class__.__name__, "LayarLogin")
            self.assertFalse(app.sesi.aktif)
        finally:
            app.destroy()


class KlienWeb(object):
    """Klien HTTP sederhana yang menyimpan cookie (satu klien = satu browser)."""

    def __init__(self, port):
        self.base = "http://127.0.0.1:{}".format(port)
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar)
        )

    def _buka(self, req):
        try:
            resp = self.opener.open(req, timeout=15)
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode("utf-8", "replace")
        return resp.getcode(), resp.read().decode("utf-8", "replace")

    def get(self, path="/"):
        return self._buka(urllib.request.Request(self.base + path))

    def post(self, path, data):
        body = urllib.parse.urlencode(data).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=body, method="POST")
        return self._buka(req)

    def csrf(self):
        _, isi = self.get("/")
        cocok = re.search(r"name='csrf' value='([^']+)'", isi)
        return cocok.group(1) if cocok else None

    def punya_cookie_sesi(self):
        from tabungan.wsgi import NAMA_COOKIE
        return any(c.name == NAMA_COOKIE and c.value for c in self.jar)


class TestWeb(unittest.TestCase):
    """Pengujian versi web lewat HTTP sungguhan ke server lokal."""

    @classmethod
    def setUpClass(cls):
        from tabungan.wsgi import buat_server

        cls.tmpdir = tempfile.mkdtemp(prefix="tes-tabungan-web-")
        cls.db_path = os.path.join(cls.tmpdir, "web.db")
        # port 0 = biarkan sistem pilih port bebas; senyap = tanpa log permintaan
        cls.server = buat_server(port=0, db_path=cls.db_path, senyap=True)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever)
        cls.thread.daemon = True
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def klien_login(self, username, nama="Pengguna Tes", password="rahasia123456"):
        klien = KlienWeb(self.port)
        status, isi = klien.post("/daftar", {
            "nama": nama, "username": username,
            "password": password, "password2": password,
        })
        self.assertEqual(status, 200, isi[:300])
        return klien

    # --- login / logout ---------------------------------------------------
    def test_tanpa_login_tampil_form_login(self):
        klien = KlienWeb(self.port)
        status, isi = klien.get("/")
        self.assertEqual(status, 200)
        self.assertIn("Aplikasi Tabungan", isi)
        self.assertIn("name='password'", isi)
        self.assertNotIn("Ringkasan Tabungan", isi)

    def test_daftar_lalu_dashboard_muncul(self):
        klien = self.klien_login("web_daftar", nama="Nadila Komara")
        status, isi = klien.get("/")
        self.assertEqual(status, 200)
        self.assertIn("Halo, Nadila Komara", isi)
        self.assertIn("@web_daftar", isi)
        self.assertIn("Ringkasan Tabungan", isi)
        self.assertTrue(klien.punya_cookie_sesi())

    def test_login_password_salah_ditolak(self):
        self.klien_login("web_salah")
        klien = KlienWeb(self.port)
        status, isi = klien.post("/login", {
            "username": "web_salah", "password": "salahbanget",
        })
        self.assertEqual(status, 401)
        self.assertIn("Username atau password salah.", isi)
        self.assertFalse(klien.punya_cookie_sesi())

    def test_login_ulang_berhasil(self):
        self.klien_login("web_login2")
        klien = KlienWeb(self.port)
        status, isi = klien.post("/login", {
            "username": "web_login2", "password": "rahasia123456",
        })
        self.assertEqual(status, 200)
        self.assertIn("Ringkasan Tabungan", isi)

    def test_logout_mengakhiri_sesi(self):
        klien = self.klien_login("web_logout")
        csrf = klien.csrf()

        status, isi = klien.post("/logout", {"csrf": csrf})
        self.assertEqual(status, 200)
        self.assertIn("Kamu sudah logout", isi)

        # Setelah logout, dashboard tidak bisa diakses lagi
        status, isi = klien.get("/")
        self.assertIn("name='password'", isi)
        self.assertNotIn("Ringkasan Tabungan", isi)

        # Dan transaksi dengan token lama ditolak
        status, _ = klien.post("/transaksi", {
            "csrf": csrf, "jenis": "masuk", "jumlah": "10000",
        })
        self.assertEqual(status, 401)

    # --- uang masuk / keluar ----------------------------------------------
    def test_catat_uang_masuk_dan_keluar(self):
        klien = self.klien_login("web_trx")
        csrf = klien.csrf()

        status, isi = klien.post("/transaksi", {
            "csrf": csrf, "jenis": "masuk", "jumlah": "1.500.000",
            "keterangan": "Gaji Desember", "tanggal": "2026-12-01",
        })
        self.assertEqual(status, 200)
        self.assertIn("Uang masuk berhasil dicatat.", isi)
        self.assertIn("Rp 1.500.000", isi)

        status, isi = klien.post("/transaksi", {
            "csrf": csrf, "jenis": "keluar", "jumlah": "250000",
            "keterangan": "Belanja bulanan", "tanggal": "2026-12-09",
        })
        self.assertEqual(status, 200)
        self.assertIn("Uang keluar berhasil dicatat.", isi)
        self.assertIn("Rp 1.250.000", isi)  # saldo
        self.assertIn("Gaji Desember", isi)
        self.assertIn("Belanja bulanan", isi)

    def test_jumlah_tidak_valid_tampil_pesan_galat(self):
        klien = self.klien_login("web_invalid")
        status, isi = klien.post("/transaksi", {
            "csrf": klien.csrf(), "jenis": "masuk", "jumlah": "abc",
        })
        self.assertEqual(status, 200)
        self.assertIn("Jumlah uang harus berupa angka", isi)

    def test_saldo_kurang_minta_konfirmasi_dulu(self):
        klien = self.klien_login("web_minus")
        csrf = klien.csrf()
        klien.post("/transaksi", {
            "csrf": csrf, "jenis": "masuk", "jumlah": "100000",
            "keterangan": "Setoran",
        })

        status, isi = klien.post("/transaksi", {
            "csrf": csrf, "jenis": "keluar", "jumlah": "150000",
            "keterangan": "Kebanyakan",
        })
        self.assertEqual(status, 200)
        self.assertIn("Saldo tidak cukup", isi)
        self.assertIn("Ya, tetap catat", isi)

        # Belum tercatat selama belum dikonfirmasi
        _, dashboard = klien.get("/")
        self.assertNotIn("Kebanyakan", dashboard)

        # Setelah dikonfirmasi (paksa=1), tercatat dan saldo minus
        status, isi = klien.post("/transaksi", {
            "csrf": csrf, "jenis": "keluar", "jumlah": "150000",
            "keterangan": "Kebanyakan", "paksa": "1",
        })
        self.assertEqual(status, 200)
        self.assertIn("Kebanyakan", isi)
        self.assertIn("-Rp 50.000", isi)

    def test_hapus_transaksi(self):
        klien = self.klien_login("web_hapus")
        csrf = klien.csrf()
        klien.post("/transaksi", {
            "csrf": csrf, "jenis": "masuk", "jumlah": "75000",
            "keterangan": "Salah input",
        })

        _, isi = klien.get("/")
        cocok = re.search(r"name='id' value='(\d+)'", isi)
        self.assertIsNotNone(cocok)

        status, isi = klien.post("/hapus", {"csrf": csrf, "id": cocok.group(1)})
        self.assertEqual(status, 200)
        self.assertIn("Transaksi dihapus.", isi)
        self.assertNotIn("Salah input", isi)

    def test_filter_riwayat(self):
        klien = self.klien_login("web_filter")
        csrf = klien.csrf()
        klien.post("/transaksi", {
            "csrf": csrf, "jenis": "masuk", "jumlah": "200000",
            "keterangan": "Setoran awal",
        })
        klien.post("/transaksi", {
            "csrf": csrf, "jenis": "keluar", "jumlah": "50000",
            "keterangan": "Tarik tunai",
        })

        _, hanya_masuk = klien.get("/?filter=masuk")
        self.assertIn("Setoran awal", hanya_masuk)
        self.assertNotIn("Tarik tunai", hanya_masuk)

        _, hanya_keluar = klien.get("/?filter=keluar")
        self.assertIn("Tarik tunai", hanya_keluar)
        self.assertNotIn("Setoran awal", hanya_keluar)

    # --- keamanan ---------------------------------------------------------
    def test_csrf_salah_ditolak(self):
        klien = self.klien_login("web_csrf")
        status, isi = klien.post("/transaksi", {
            "csrf": "token-palsu", "jenis": "masuk", "jumlah": "10000",
        })
        self.assertEqual(status, 403)
        self.assertIn("Token keamanan tidak cocok", isi)

    def test_transaksi_tanpa_sesi_ditolak(self):
        klien = KlienWeb(self.port)
        status, isi = klien.post("/transaksi", {
            "csrf": "apa-saja", "jenis": "masuk", "jumlah": "10000",
        })
        self.assertEqual(status, 401)
        self.assertIn("Sesi sudah berakhir", isi)

    def test_data_pengguna_tidak_bocor_ke_pengguna_lain(self):
        a = self.klien_login("web_user_a", nama="User A")
        a.post("/transaksi", {
            "csrf": a.csrf(), "jenis": "masuk", "jumlah": "999000",
            "keterangan": "Rahasia A",
        })

        b = self.klien_login("web_user_b", nama="User B")
        _, isi = b.get("/")
        self.assertIn("Halo, User B", isi)
        self.assertNotIn("Rahasia A", isi)
        self.assertIn("Belum ada transaksi", isi)

    def test_username_ganda_ditolak(self):
        self.klien_login("web_ganda")
        klien = KlienWeb(self.port)
        status, isi = klien.post("/daftar", {
            "nama": "Orang Lain", "username": "web_ganda",
            "password": "rahasia123456", "password2": "rahasia123456",
        })
        self.assertEqual(status, 400)
        self.assertIn("sudah terpakai", isi)

    def test_password_ulangi_tidak_sama(self):
        klien = KlienWeb(self.port)
        status, isi = klien.post("/daftar", {
            "nama": "Beda Password", "username": "web_beda",
            "password": "rahasia123456", "password2": "rahasia124",
        })
        self.assertEqual(status, 400)
        self.assertIn("tidak sama", isi)

    def test_galat_daftar_membuka_tab_daftar(self):
        klien = KlienWeb(self.port)
        status, isi = klien.post("/daftar", {
            "nama": "Tab Daftar", "username": "ab",  # username terlalu pendek
            "password": "rahasia123456", "password2": "rahasia123456",
        })
        self.assertEqual(status, 400)
        self.assertIn("id='tab-daftar' checked", isi)
        self.assertNotIn("id='tab-login' checked", isi)
        self.assertIn("Tab Daftar", isi)  # isian sebelumnya tidak hilang

    def test_galat_login_tetap_di_tab_login(self):
        klien = KlienWeb(self.port)
        status, isi = klien.post("/login", {
            "username": "tidak_ada", "password": "salahsalah",
        })
        self.assertEqual(status, 401)
        self.assertIn("id='tab-login' checked", isi)
        self.assertNotIn("id='tab-daftar' checked", isi)

    def test_html_disaring_dari_input(self):
        klien = self.klien_login("web_xss")
        klien.post("/transaksi", {
            "csrf": klien.csrf(), "jenis": "masuk", "jumlah": "10000",
            "keterangan": "<script>alert(1)</script>",
        })
        _, isi = klien.get("/")
        self.assertNotIn("<script>alert(1)</script>", isi)
        self.assertIn("&lt;script&gt;", isi)

    def test_halaman_tidak_ada(self):
        klien = KlienWeb(self.port)
        status, isi = klien.get("/tidak-ada")
        self.assertEqual(status, 404)
        self.assertIn("404", isi)

    def test_batas_percobaan_login(self):
        from tabungan.auth import BATAS_GAGAL
        self.klien_login("web_batas")

        klien = KlienWeb(self.port)
        for _ in range(BATAS_GAGAL):
            status, _isi = klien.post("/login", {
                "username": "web_batas", "password": "salah-terus",
            })
            self.assertEqual(status, 401)

        # Percobaan berikutnya ditolak karena sudah melewati batas
        status, isi = klien.post("/login", {
            "username": "web_batas", "password": "salah-terus",
        })
        self.assertEqual(status, 429)
        self.assertIn("Terlalu banyak percobaan login", isi)

        # Password yang benar pun ikut ditahan selama masa tunggu
        status, _isi = klien.post("/login", {
            "username": "web_batas", "password": "rahasia123456",
        })
        self.assertEqual(status, 429)

    def test_login_berhasil_mengosongkan_catatan_gagal(self):
        from tabungan import auth
        self.klien_login("web_reset")

        klien = KlienWeb(self.port)
        klien.post("/login", {"username": "web_reset", "password": "salah"})

        conn = connect(self.db_path)
        try:
            self.assertGreater(
                auth.jumlah_gagal_login(conn, "web_reset", "127.0.0.1"), 0)
        finally:
            conn.close()

        status, _isi = klien.post("/login", {
            "username": "web_reset", "password": "rahasia123456",
        })
        self.assertEqual(status, 200)

        conn = connect(self.db_path)
        try:
            self.assertEqual(
                auth.jumlah_gagal_login(conn, "web_reset", "127.0.0.1"), 0)
        finally:
            conn.close()

    def test_sesi_bertahan_setelah_server_restart(self):
        """Sesi disimpan di database, jadi deploy ulang tidak melogout orang."""
        from tabungan.wsgi import buat_aplikasi

        klien = self.klien_login("web_restart", nama="Tetap Masuk")
        cookie = "; ".join(
            "{}={}".format(c.name, c.value) for c in klien.jar)

        # Aplikasi baru = proses baru, tidak berbagi memori dengan yang lama
        aplikasi_baru = buat_aplikasi(self.db_path)
        status, _header, isi = panggil_wsgi(
            aplikasi_baru, jalur="/", cookie=cookie)
        self.assertTrue(status.startswith("200"))
        self.assertIn("Halo, Tetap Masuk", isi)


def panggil_wsgi(aplikasi, metode="GET", jalur="/", form=None, cookie=None,
                 skema="http", query=""):
    """Panggil aplikasi WSGI langsung, tanpa menjalankan server."""
    import io

    badan = urllib.parse.urlencode(form or {}).encode("utf-8")
    environ = {
        "REQUEST_METHOD": metode,
        "PATH_INFO": jalur,
        "QUERY_STRING": query,
        "SERVER_NAME": "contoh.test",
        "SERVER_PORT": "443" if skema == "https" else "80",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "REMOTE_ADDR": "203.0.113.9",
        "CONTENT_TYPE": "application/x-www-form-urlencoded",
        "CONTENT_LENGTH": str(len(badan)),
        "wsgi.version": (1, 0),
        "wsgi.url_scheme": skema,
        "wsgi.input": io.BytesIO(badan),
        "wsgi.errors": io.StringIO(),
        "wsgi.multithread": True,
        "wsgi.multiprocess": False,
        "wsgi.run_once": False,
    }
    if cookie:
        environ["HTTP_COOKIE"] = cookie

    tangkap = {}

    def start_response(status, headers, exc_info=None):
        tangkap["status"] = status
        tangkap["headers"] = headers

    isi = b"".join(aplikasi(environ, start_response))
    return tangkap["status"], tangkap["headers"], isi.decode("utf-8", "replace")


class TestTampilanHP(unittest.TestCase):
    """Hal-hal yang cuma jadi masalah di HP sungguhan, bukan di jendela kecil.

    Yang bisa diperiksa di sini hanya yang tercetak di HTML. Hasil tata
    letaknya sendiri diperiksa langsung di browser pada ukuran layar HP.
    """

    def setUp(self):
        from tabungan import tampilan
        self.tampilan = tampilan
        self.login = tampilan.halaman_login()
        self.dasbor = tampilan.halaman_dashboard(
            {"nama": "Nadila", "username": "nadila", "id": 1},
            {"saldo": 1750000, "total_masuk": 2500000, "total_keluar": 750000,
             "jumlah_transaksi": 1},
            [{"id": 1, "jenis": "keluar", "jumlah": 750000,
              "keterangan": "Belanja bulanan", "tanggal": "2026-12-17"}],
            "semua", "csrf-uji", "2026-12-17")

    def test_viewport_menutupi_layar_berponi(self):
        self.assertIn("viewport-fit=cover", self.login)
        self.assertIn("width=device-width", self.login)

    def test_zoom_cubit_tidak_dimatikan(self):
        """Mematikan zoom menyulitkan orang yang penglihatannya terbatas."""
        for halaman in (self.login, self.dasbor):
            self.assertNotIn("user-scalable=no", halaman)
            self.assertNotIn("maximum-scale", halaman)

    def test_warna_bilah_alamat_android(self):
        self.assertIn("name='theme-color'", self.login)

    def test_username_tidak_diawali_huruf_besar_di_ios(self):
        """iOS mengawali kolom teks dengan huruf besar; username jadi aneh."""
        self.assertIn("autocapitalize='none'", self.login)

    def test_kolom_jumlah_memunculkan_papan_angka(self):
        self.assertIn("inputmode='decimal'", self.dasbor)

    def test_sel_riwayat_punya_kelas_untuk_tata_letak_hp(self):
        """Di layar sempit riwayat ditumpuk jadi kartu, bukan tabel melebar."""
        for kelas in ("class='tanggal'", "class='jenis-sel'", "class='aksi'"):
            self.assertIn(kelas, self.dasbor)

    def test_isian_cukup_besar_supaya_ios_tidak_zoom(self):
        css = self.tampilan.CSS
        self.assertIn("pointer: coarse", css)
        blok = css.split("pointer: coarse", 1)[1]
        self.assertIn("font-size: 16px", blok.split("@media", 1)[0])

    def test_tinggi_layar_pakai_dvh(self):
        """100vh di HP dihitung seolah bilah alamat selalu tersembunyi."""
        self.assertIn("100dvh", self.tampilan.CSS)

    def test_jarak_aman_layar_berponi(self):
        self.assertIn("env(safe-area-inset-left)", self.tampilan.CSS)


class TestSiapProduksi(unittest.TestCase):
    """Hal-hal yang baru penting saat aplikasi dibuka ke internet."""

    def setUp(self):
        from tabungan.wsgi import buat_aplikasi
        self.tmpdir = tempfile.mkdtemp(prefix="tes-tabungan-prod-")
        self.db_path = os.path.join(self.tmpdir, "prod.db")
        self.aplikasi = buat_aplikasi(self.db_path)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _header(self, headers, nama):
        for k, v in headers:
            if k.lower() == nama.lower():
                return v
        return None

    def _semua_header(self, headers, nama):
        return [v for k, v in headers if k.lower() == nama.lower()]

    def test_ikon_tab_tersedia(self):
        """Tanpa ini Chrome memakai ikon bola dunia bawaannya."""
        status, headers, isi = panggil_wsgi(
            self.aplikasi, jalur="/favicon.svg")
        self.assertTrue(status.startswith("200"))
        self.assertEqual(self._header(headers, "Content-Type"),
                         "image/svg+xml")
        self.assertIn("<svg", isi)
        # Ikon tidak memuat data siapa pun, jadi boleh disimpan browser.
        self.assertIn("max-age", self._header(headers, "Cache-Control"))

    def test_panel_kiri_sederhana(self):
        """Panel kiri cuma nama aplikasi, foto, dan nama pemiliknya."""
        from tabungan import tampilan
        _status, _headers, isi = panggil_wsgi(self.aplikasi, jalur="/login")
        self.assertIn("Aplikasi Tabungan", isi)
        self.assertIn(tampilan.NAMA_PEMILIK, isi)
        # Bahasa halaman jualan yang dulu ada di situ sudah dibuang.
        self.assertNotIn("Kelola tabunganmu dengan rapi", isi)
        self.assertNotIn("Saldo dihitung otomatis", isi)
        self.assertNotIn("<ul>", isi)

    def test_foto_panel_disajikan(self):
        from tabungan import tampilan
        if not tampilan.foto_panel_ada():
            raise unittest.SkipTest("belum ada foto untuk panel")
        _status, _headers, isi = panggil_wsgi(self.aplikasi, jalur="/login")
        self.assertIn("/foto.png", isi)
        status, headers, _isi = panggil_wsgi(
            self.aplikasi, jalur="/foto.png")
        self.assertTrue(status.startswith("200"))
        self.assertEqual(self._header(headers, "Content-Type"), "image/png")

    def test_tanpa_foto_panel_tidak_ada_gambar_rusak(self):
        """Tanpa fotonya, panel tidak boleh menunjuk ke gambar yang 404."""
        from tabungan import tampilan
        if tampilan.foto_panel_ada():
            raise unittest.SkipTest("pemiliknya sudah memasang foto panel")
        _status, _headers, isi = panggil_wsgi(self.aplikasi, jalur="/login")
        self.assertNotIn("/foto.png", isi)
        self.assertIn(tampilan.NAMA_PEMILIK, isi)

    def test_jalur_statis_tertutup(self):
        """Jalur dari luar tidak boleh dipakai menyusun nama berkas."""
        for jalur in ("/../wsgi.py", "/statis/../../README.md",
                      "/favicon.png/../foto.png"):
            status, _headers, _isi = panggil_wsgi(self.aplikasi, jalur=jalur)
            self.assertFalse(status.startswith("200"), jalur)

    def test_halaman_menunjuk_ke_tepat_satu_ikon(self):
        """Dua tautan berarti satu di antaranya 404 tiap halaman dibuka."""
        from tabungan import tampilan
        _status, _headers, isi = panggil_wsgi(self.aplikasi, jalur="/login")
        tautan = re.findall(r"<link rel='icon'[^>]*>", isi)
        self.assertEqual(len(tautan), 1, tautan)
        diharapkan = ("/favicon.png" if tampilan.favicon_foto_ada()
                      else "/favicon.svg")
        self.assertIn(diharapkan, tautan[0])

    def test_ikon_yang_ditautkan_tidak_pernah_404(self):
        """Berlaku baik saat pemiliknya memasang foto maupun belum."""
        from tabungan import tampilan
        ada_foto = tampilan.favicon_foto_ada()
        jalur = "/favicon.png" if ada_foto else "/favicon.svg"
        status, headers, _isi = panggil_wsgi(self.aplikasi, jalur=jalur)
        self.assertTrue(status.startswith("200"), status)
        self.assertEqual(self._header(headers, "Content-Type"),
                         "image/png" if ada_foto else "image/svg+xml")
        self.assertGreater(int(self._header(headers, "Content-Length")), 0)

    def test_jalur_foto_404_saat_tidak_dipasang(self):
        from tabungan import tampilan
        if tampilan.favicon_foto_ada():
            raise unittest.SkipTest("pemiliknya sudah memasang foto sendiri")
        status, _headers, _isi = panggil_wsgi(
            self.aplikasi, jalur="/favicon.png")
        self.assertTrue(status.startswith("404"))

    def test_halaman_biasa_tetap_tidak_boleh_disimpan_cache(self):
        """Jangan sampai aturan cache ikon bocor ke halaman berisi saldo."""
        _status, headers, _isi = panggil_wsgi(self.aplikasi, jalur="/login")
        self.assertEqual(self._header(headers, "Cache-Control"), "no-store")

    def test_kolom_password_bisa_diintip(self):
        """Password 12 karakter susah diketik buta, jadi ada tombol mata."""
        _status, _headers, isi = panggil_wsgi(self.aplikasi, jalur="/login")
        self.assertIn("lihat-password", isi)
        self.assertIn("bungkus-password", isi)
        # Tombolnya dipasang dari skrip, bukan ditulis di HTML, supaya tidak
        # menyisakan tombol mati kalau JavaScript dimatikan.
        self.assertNotIn("<button type='button' class='lihat-password'", isi)

    def test_tombol_lihat_ada_juga_di_halaman_reset(self):
        _status, _headers, isi = panggil_wsgi(
            self.aplikasi, jalur="/reset-password")
        self.assertIn("lihat-password", isi)

    def test_password_tidak_pernah_dikembalikan_ke_halaman(self):
        """Yang diubah tombol mata cuma atribut type, bukan menyalin isinya."""
        rahasia = "jangan-sampai-muncul-123"
        _status, _headers, isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/daftar",
            form={"nama": "Uji Bocor", "username": "ujibocor",
                  "password": rahasia, "password2": rahasia + "beda"})
        self.assertNotIn(rahasia, isi)

    def test_batas_password_cukup_panjang_untuk_publik(self):
        """Halaman login terbuka ke internet, jadi 6 karakter tidak cukup."""
        self.assertGreaterEqual(PANJANG_PASSWORD_MIN, 12)

    def test_pendaftaran_menolak_password_pendek(self):
        pendek = "a" * (PANJANG_PASSWORD_MIN - 1)
        status, _headers, isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/daftar",
            form={"nama": "Uji Pendek", "username": "ujipendek",
                  "password": pendek, "password2": pendek})
        self.assertTrue(status.startswith("400"))
        self.assertIn("minimal {} karakter".format(PANJANG_PASSWORD_MIN), isi)

        pas = "a" * PANJANG_PASSWORD_MIN
        status, _headers, _isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/daftar",
            form={"nama": "Uji Pas", "username": "ujipas",
                  "password": pas, "password2": pas})
        self.assertTrue(status.startswith("303"))

    def test_teks_bantuan_ikut_batas_yang_berlaku(self):
        """Angka di layar tidak boleh beda dengan yang dicek di server."""
        _status, _headers, isi = panggil_wsgi(self.aplikasi, jalur="/login")
        self.assertIn(
            "Password minimal {} karakter".format(PANJANG_PASSWORD_MIN), isi)
        self.assertNotIn("minimal 6 karakter", isi)

    def test_header_keamanan_terpasang(self):
        status, headers, _isi = panggil_wsgi(self.aplikasi)
        self.assertTrue(status.startswith("200"))
        self.assertEqual(self._header(headers, "X-Content-Type-Options"),
                         "nosniff")
        self.assertEqual(self._header(headers, "X-Frame-Options"), "DENY")
        self.assertEqual(self._header(headers, "Referrer-Policy"), "same-origin")
        self.assertEqual(self._header(headers, "Cache-Control"), "no-store")
        # HSTS hanya relevan di https
        self.assertIsNone(self._header(headers, "Strict-Transport-Security"))

    def test_https_memberi_hsts_dan_cookie_secure(self):
        data = {"nama": "Orang HTTPS", "username": "https_user",
                "password": "rahasia123456", "password2": "rahasia123456"}
        status, headers, _isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/daftar", form=data,
            skema="https")

        self.assertTrue(status.startswith("303"))
        self.assertIn("max-age=", self._header(
            headers, "Strict-Transport-Security"))

        cookie = self._header(headers, "Set-Cookie")
        self.assertIn("Secure", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)

    def test_http_tidak_memberi_flag_secure(self):
        data = {"nama": "Orang HTTP", "username": "http_user",
                "password": "rahasia123456", "password2": "rahasia123456"}
        _status, headers, _isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/daftar", form=data,
            skema="http")
        cookie = self._header(headers, "Set-Cookie")
        self.assertNotIn("Secure", cookie)
        self.assertIn("HttpOnly", cookie)

    def test_endpoint_sehat_untuk_health_check(self):
        status, _headers, isi = panggil_wsgi(self.aplikasi, jalur="/sehat")
        self.assertTrue(status.startswith("200"))
        self.assertEqual(isi, "ok")

    def test_metode_tidak_didukung(self):
        status, _headers, _isi = panggil_wsgi(self.aplikasi, metode="PUT")
        self.assertTrue(status.startswith("405"))

    def test_token_sesi_tidak_disimpan_polos(self):
        data = {"nama": "Orang Token", "username": "token_user",
                "password": "rahasia123456", "password2": "rahasia123456"}
        _status, headers, _isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/daftar", form=data)
        cookie = self._header(headers, "Set-Cookie")
        token = cookie.split("=", 1)[1].split(";")[0]

        conn = connect(self.db_path)
        try:
            baris = conn.execute("SELECT token_hash FROM sesi").fetchall()
        finally:
            conn.close()
        self.assertEqual(len(baris), 1)
        self.assertNotEqual(baris[0]["token_hash"], token)
        self.assertEqual(len(baris[0]["token_hash"]), 64)  # sha256 hex


class TestLupaPassword(unittest.TestCase):
    """Alur lupa password: minta tautan, pakai tautan, ganti password."""

    def setUp(self):
        from tabungan import surel
        from tabungan.wsgi import buat_aplikasi

        self.tmpdir = tempfile.mkdtemp(prefix="tes-tabungan-reset-")
        self.db_path = os.path.join(self.tmpdir, "reset.db")
        self.aplikasi = buat_aplikasi(self.db_path)

        # Tangkap email, jangan benar-benar dikirim
        self.surel = surel
        self.terkirim = []
        self.kirim_asli = surel.kirim_tautan_reset

        def tangkap(penerima, nama, tautan, menit_berlaku=60):
            self.terkirim.append({"penerima": penerima, "nama": nama,
                                  "tautan": tautan})
            return True

        surel.kirim_tautan_reset = tangkap

    def tearDown(self):
        self.surel.kirim_tautan_reset = self.kirim_asli
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    # --- bantuan ------------------------------------------------------
    def daftar(self, username="pelupa", email="pelupa@contoh.com",
               password="rahasia123456"):
        status, headers, _isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/daftar", form={
                "nama": "Si Pelupa", "username": username, "email": email,
                "password": password, "password2": password,
            })
        self.assertTrue(status.startswith("303"), status)
        for k, v in headers:
            if k.lower() == "set-cookie":
                return v.split("=", 1)[1].split(";")[0]
        return None

    def minta_tautan(self, identitas="pelupa"):
        status, _headers, isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/lupa-password",
            form={"identitas": identitas})
        return status, isi

    def token_terakhir(self):
        tautan = self.terkirim[-1]["tautan"]
        return tautan.split("token=", 1)[1]

    def login(self, username="pelupa", password="rahasia123456"):
        return panggil_wsgi(self.aplikasi, metode="POST", jalur="/login",
                            form={"username": username, "password": password})

    # --- tes ----------------------------------------------------------
    def test_halaman_lupa_password_tampil(self):
        status, _headers, isi = panggil_wsgi(
            self.aplikasi, jalur="/lupa-password")
        self.assertTrue(status.startswith("200"))
        self.assertIn("Lupa password", isi)
        self.assertIn("name='identitas'", isi)

    def test_tautan_lupa_password_ada_di_halaman_login(self):
        _status, _headers, isi = panggil_wsgi(self.aplikasi, jalur="/")
        self.assertIn("href='/lupa-password'", isi)

    def test_alur_lengkap_ganti_password(self):
        self.daftar()

        status, isi = self.minta_tautan("pelupa")
        self.assertTrue(status.startswith("200"))
        self.assertIn("Cek emailmu", isi)
        self.assertEqual(len(self.terkirim), 1)
        self.assertEqual(self.terkirim[0]["penerima"], "pelupa@contoh.com")

        token = self.token_terakhir()

        # Halaman atur ulang bisa dibuka dengan token itu
        status, _headers, isi = panggil_wsgi(
            self.aplikasi, jalur="/reset-password", query="token=" + token)
        self.assertTrue(status.startswith("200"))
        self.assertIn("Buat password baru", isi)

        # Ganti passwordnya
        status, _headers, isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/reset-password", form={
                "token": token, "password": "passwordbaru1",
                "password2": "passwordbaru1",
            })
        self.assertTrue(status.startswith("200"))
        self.assertIn("Password berhasil diganti", isi)

        # Password lama tidak berlaku, yang baru berlaku
        status, _headers, _isi = self.login(password="rahasia123456")
        self.assertTrue(status.startswith("401"))
        status, _headers, _isi = self.login(password="passwordbaru1")
        self.assertTrue(status.startswith("303"))

    def test_token_hanya_bisa_dipakai_sekali(self):
        self.daftar()
        self.minta_tautan()
        token = self.token_terakhir()

        panggil_wsgi(self.aplikasi, metode="POST", jalur="/reset-password",
                     form={"token": token, "password": "passwordbaru1",
                           "password2": "passwordbaru1"})

        status, _headers, isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/reset-password",
            form={"token": token, "password": "lagilagi123456",
                  "password2": "lagilagi123456"})
        self.assertTrue(status.startswith("400"))
        self.assertIn("Tautan tidak berlaku", isi)

    def test_token_karangan_ditolak(self):
        status, _headers, isi = panggil_wsgi(
            self.aplikasi, jalur="/reset-password", query="token=ngarang")
        self.assertTrue(status.startswith("400"))
        self.assertIn("Tautan tidak berlaku", isi)

    def test_token_kedaluwarsa_ditolak(self):
        from tabungan import reset as reset_db
        self.daftar()

        conn = connect(self.db_path)
        try:
            user = conn.execute(
                "SELECT id FROM users WHERE username = 'pelupa'").fetchone()
            token = reset_db.buat(conn, user["id"], umur_detik=-10)
        finally:
            conn.close()

        status, _headers, isi = panggil_wsgi(
            self.aplikasi, jalur="/reset-password", query="token=" + token)
        self.assertTrue(status.startswith("400"))
        self.assertIn("Tautan tidak berlaku", isi)

    def test_password_baru_tidak_sama(self):
        self.daftar()
        self.minta_tautan()
        token = self.token_terakhir()

        status, _headers, isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/reset-password",
            form={"token": token, "password": "passwordbaru1",
                  "password2": "passwordbaru2"})
        self.assertTrue(status.startswith("400"))
        self.assertIn("tidak sama", isi)

        # Token belum hangus, masih bisa dicoba lagi
        status, _headers, isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/reset-password",
            form={"token": token, "password": "passwordbaru1",
                  "password2": "passwordbaru1"})
        self.assertIn("Password berhasil diganti", isi)

    def test_password_baru_terlalu_pendek(self):
        self.daftar()
        self.minta_tautan()
        token = self.token_terakhir()

        status, _headers, isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/reset-password",
            form={"token": token,
                  "password": "a" * (PANJANG_PASSWORD_MIN - 1),
                  "password2": "a" * (PANJANG_PASSWORD_MIN - 1)})
        self.assertTrue(status.startswith("400"))
        self.assertIn(
            "minimal {} karakter".format(PANJANG_PASSWORD_MIN), isi)

    def test_reset_memutus_semua_sesi_lama(self):
        from tabungan.wsgi import NAMA_COOKIE
        cookie_lama = self.daftar()
        self.assertIsNotNone(cookie_lama)
        kue = "{}={}".format(NAMA_COOKIE, cookie_lama)

        # Sesi lama masih jalan
        status, _headers, isi = panggil_wsgi(self.aplikasi, jalur="/",
                                             cookie=kue)
        self.assertIn("Halo, Si Pelupa", isi)

        self.minta_tautan()
        panggil_wsgi(self.aplikasi, metode="POST", jalur="/reset-password",
                     form={"token": self.token_terakhir(),
                           "password": "passwordbaru1",
                           "password2": "passwordbaru1"})

        # Setelah reset, cookie lama tidak berlaku lagi
        _status, _headers, isi = panggil_wsgi(self.aplikasi, jalur="/",
                                              cookie=kue)
        self.assertNotIn("Halo, Si Pelupa", isi)
        self.assertIn("name='password'", isi)

    def test_username_tidak_dikenal_tidak_membocorkan_apa_pun(self):
        self.daftar()
        status, isi = self.minta_tautan("tidak-ada-orangnya")
        self.assertTrue(status.startswith("200"))
        self.assertIn("Cek emailmu", isi)  # pesannya sama persis
        self.assertEqual(self.terkirim, [])

    def test_akun_tanpa_email_tidak_dikirimi(self):
        self.daftar(username="tanpamail", email="")
        status, isi = self.minta_tautan("tanpamail")
        self.assertTrue(status.startswith("200"))
        self.assertIn("Cek emailmu", isi)
        self.assertEqual(self.terkirim, [])

    def test_bisa_minta_lewat_email(self):
        self.daftar()
        self.minta_tautan("PELUPA@CONTOH.COM")  # huruf besar pun cocok
        self.assertEqual(len(self.terkirim), 1)

    def test_identitas_kosong_ditolak(self):
        status, _headers, isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/lupa-password",
            form={"identitas": "  "})
        self.assertTrue(status.startswith("400"))
        self.assertIn("Isi dulu username atau email", isi)

    def test_permintaan_dibatasi_per_akun(self):
        from tabungan.wsgi import BATAS_RESET_PER_AKUN
        self.daftar()
        for _ in range(BATAS_RESET_PER_AKUN):
            self.minta_tautan()
        self.assertEqual(len(self.terkirim), BATAS_RESET_PER_AKUN)

        # Permintaan berikutnya tetap menampilkan pesan yang sama,
        # tapi tidak ada email baru yang dikirim
        status, isi = self.minta_tautan()
        self.assertTrue(status.startswith("200"))
        self.assertIn("Cek emailmu", isi)
        self.assertEqual(len(self.terkirim), BATAS_RESET_PER_AKUN)

    def test_reset_membebaskan_akun_dari_penguncian_login(self):
        from tabungan.auth import BATAS_GAGAL
        self.daftar()
        for _ in range(BATAS_GAGAL):
            self.login(password="salah-terus")
        status, _headers, _isi = self.login(password="rahasia123456")
        self.assertTrue(status.startswith("429"))

        self.minta_tautan()
        panggil_wsgi(self.aplikasi, metode="POST", jalur="/reset-password",
                     form={"token": self.token_terakhir(),
                           "password": "passwordbaru1",
                           "password2": "passwordbaru1"})

        status, _headers, _isi = self.login(password="passwordbaru1")
        self.assertTrue(status.startswith("303"), status)

    def test_email_tidak_valid_saat_daftar(self):
        status, _headers, isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/daftar", form={
                "nama": "Email Aneh", "username": "emailaneh",
                "email": "bukan-email", "password": "rahasia123456",
                "password2": "rahasia123456",
            })
        self.assertTrue(status.startswith("400"))
        self.assertIn("Format email tidak valid", isi)

    def test_email_ganda_ditolak(self):
        self.daftar()
        status, _headers, isi = panggil_wsgi(
            self.aplikasi, metode="POST", jalur="/daftar", form={
                "nama": "Orang Lain", "username": "oranglain",
                "email": "pelupa@contoh.com", "password": "rahasia123456",
                "password2": "rahasia123456",
            })
        self.assertTrue(status.startswith("400"))
        self.assertIn("sudah terdaftar", isi)


class TestResetToken(unittest.TestCase):
    """Modul token reset."""

    def setUp(self):
        from tabungan.auth import register
        self.conn = connect(":memory:")
        self.user = register(self.conn, "pemilik", "rahasia123456", "Pemilik",
                             "pemilik@contoh.com")

    def tearDown(self):
        self.conn.close()

    def test_buat_lalu_ambil(self):
        from tabungan import reset as reset_db
        token = reset_db.buat(self.conn, self.user["id"])
        data = reset_db.ambil(self.conn, token)
        self.assertEqual(data["username"], "pemilik")
        self.assertEqual(data["email"], "pemilik@contoh.com")

    def test_token_disimpan_sebagai_hash(self):
        from tabungan import reset as reset_db
        token = reset_db.buat(self.conn, self.user["id"])
        baris = self.conn.execute(
            "SELECT token_hash FROM reset_password").fetchone()
        self.assertNotEqual(baris["token_hash"], token)
        self.assertEqual(len(baris["token_hash"]), 64)

    def test_pakai_sekali(self):
        from tabungan import reset as reset_db
        token = reset_db.buat(self.conn, self.user["id"])
        self.assertTrue(reset_db.pakai(self.conn, token))
        self.assertFalse(reset_db.pakai(self.conn, token))
        self.assertIsNone(reset_db.ambil(self.conn, token))

    def test_kedaluwarsa_dan_bersihkan(self):
        from tabungan import reset as reset_db
        token = reset_db.buat(self.conn, self.user["id"], umur_detik=-5)
        self.assertIsNone(reset_db.ambil(self.conn, token))
        self.assertEqual(reset_db.bersihkan(self.conn), 1)

    def test_batalkan_milik_pengguna(self):
        from tabungan import reset as reset_db
        t1 = reset_db.buat(self.conn, self.user["id"])
        reset_db.buat(self.conn, self.user["id"])
        self.assertEqual(reset_db.batalkan_milik(self.conn, self.user["id"]), 2)
        self.assertIsNone(reset_db.ambil(self.conn, t1))

    def test_hitung_permintaan_terakhir(self):
        from tabungan import reset as reset_db
        self.assertEqual(
            reset_db.jumlah_permintaan_terakhir(self.conn, self.user["id"]), 0)
        reset_db.buat(self.conn, self.user["id"])
        reset_db.buat(self.conn, self.user["id"])
        self.assertEqual(
            reset_db.jumlah_permintaan_terakhir(self.conn, self.user["id"]), 2)


class TestEmailPengguna(unittest.TestCase):
    """Kolom email pada akun."""

    def setUp(self):
        self.conn = connect(":memory:")

    def tearDown(self):
        self.conn.close()

    def test_email_opsional(self):
        from tabungan.auth import register
        user = register(self.conn, "tanpamail", "rahasia123456", "Tanpa Email")
        self.assertIsNone(user["email"])

    def test_email_dirapikan(self):
        from tabungan.auth import register, validasi_email
        self.assertEqual(validasi_email("  Nadila@Contoh.COM "),
                         "nadila@contoh.com")
        self.assertIsNone(validasi_email("   "))
        user = register(self.conn, "rapi", "rahasia123456", "Rapi",
                        " ADA@Contoh.com ")
        self.assertEqual(user["email"], "ada@contoh.com")

    def test_email_tidak_valid(self):
        from tabungan.auth import validasi_email
        for buruk in ("bukan-email", "a@b", "a b@c.com", "@contoh.com",
                      "tanpa@titik"):
            with self.assertRaises(ValidasiError):
                validasi_email(buruk)

    def test_cari_user_lewat_username_atau_email(self):
        from tabungan.auth import cari_user, register
        register(self.conn, "nadila", "rahasia123456", "Nadila", "n@contoh.com")
        self.assertEqual(cari_user(self.conn, "nadila")["email"], "n@contoh.com")
        self.assertEqual(cari_user(self.conn, "N@CONTOH.COM")["username"],
                         "nadila")
        self.assertIsNone(cari_user(self.conn, "entah"))
        self.assertIsNone(cari_user(self.conn, ""))

    def test_ganti_password(self):
        from tabungan.auth import ganti_password, login, register
        user = register(self.conn, "ganti", "rahasia123456", "Ganti")
        ganti_password(self.conn, user["id"], "passwordbaru1")

        with self.assertRaises(AuthError):
            login(self.conn, "ganti", "rahasia123456")
        self.assertEqual(login(self.conn, "ganti", "passwordbaru1")["username"],
                         "ganti")

    def test_ganti_password_terlalu_pendek(self):
        from tabungan.auth import ganti_password, register
        user = register(self.conn, "pendek", "rahasia123456", "Pendek")
        with self.assertRaises(ValidasiError):
            ganti_password(self.conn, user["id"], "123")

    def test_migrasi_database_lama(self):
        """Database versi lama (tanpa kolom email) ikut diperbarui."""
        import sqlite3 as sq
        tmpdir = tempfile.mkdtemp(prefix="tes-tabungan-migrasi-")
        try:
            jalur = os.path.join(tmpdir, "lama.db")
            lama = sq.connect(jalur)
            lama.executescript(
                "CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT,"
                " username TEXT NOT NULL UNIQUE COLLATE NOCASE, nama TEXT,"
                " password_hash TEXT, salt TEXT, dibuat_pada TEXT);"
                "INSERT INTO users (username, nama, password_hash, salt,"
                " dibuat_pada) VALUES ('lawas', 'Akun Lawas', 'x', 'y', 'z');"
            )
            lama.commit()
            lama.close()

            conn = connect(jalur)  # migrasi berjalan di sini
            try:
                kolom = {b["name"] for b in conn.execute(
                    "PRAGMA table_info(users)")}
                self.assertIn("email", kolom)
                baris = conn.execute(
                    "SELECT username, email FROM users").fetchone()
                self.assertEqual(baris["username"], "lawas")
                self.assertIsNone(baris["email"])
            finally:
                conn.close()
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)


class TestDatabaseDeploy(unittest.TestCase):
    """Hal yang menentukan berhasil-tidaknya aplikasi hidup di server."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="tes-tabungan-disk-")

    def tearDown(self):
        os.chmod(self.tmpdir, 0o700)
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_folder_database_dibuat_otomatis(self):
        """Disk permanen yang baru dipasang masih kosong — folder harus dibuat."""
        jalur = os.path.join(self.tmpdir, "data", "baru", "tabungan.db")
        conn = connect(jalur)
        try:
            self.assertTrue(os.path.isfile(jalur))
        finally:
            conn.close()

    def test_pesan_jelas_saat_folder_tidak_bisa_ditulis(self):
        from tabungan.database import DatabaseTidakBisaDibuka

        if os.geteuid() == 0:
            raise unittest.SkipTest("root menembus izin folder")

        terkunci = os.path.join(self.tmpdir, "terkunci")
        os.makedirs(terkunci)
        os.chmod(terkunci, 0o500)  # boleh dibaca, tidak boleh ditulis

        with self.assertRaises(DatabaseTidakBisaDibuka) as ctx:
            connect(os.path.join(terkunci, "tabungan.db"))

        pesan = str(ctx.exception)
        self.assertIn("Tidak bisa membuka database", pesan)
        self.assertIn("TABUNGAN_DB", pesan)


class TestSesiDatabase(unittest.TestCase):
    """Penyimpanan sesi di database."""

    def setUp(self):
        from tabungan.auth import register
        self.conn = connect(":memory:")
        self.user = register(self.conn, "pemilik", "rahasia123456", "Pemilik")

    def tearDown(self):
        self.conn.close()

    def test_buat_lalu_ambil(self):
        from tabungan import sesi as sesi_db
        token = sesi_db.buat(self.conn, self.user["id"])
        data = sesi_db.ambil(self.conn, token)
        self.assertEqual(data["user"]["username"], "pemilik")
        self.assertTrue(data["csrf"])

    def test_token_asal_ditolak(self):
        from tabungan import sesi as sesi_db
        sesi_db.buat(self.conn, self.user["id"])
        self.assertIsNone(sesi_db.ambil(self.conn, "token-karangan"))
        self.assertIsNone(sesi_db.ambil(self.conn, None))

    def test_hapus_sesi(self):
        from tabungan import sesi as sesi_db
        token = sesi_db.buat(self.conn, self.user["id"])
        self.assertTrue(sesi_db.hapus(self.conn, token))
        self.assertIsNone(sesi_db.ambil(self.conn, token))

    def test_sesi_kedaluwarsa_tidak_berlaku(self):
        from tabungan import sesi as sesi_db
        token = sesi_db.buat(self.conn, self.user["id"], umur_detik=-10)
        self.assertIsNone(sesi_db.ambil(self.conn, token))

        terhapus = sesi_db.bersihkan(self.conn)
        self.assertEqual(terhapus, 1)

    def test_pesan_sekali_pakai(self):
        from tabungan import sesi as sesi_db
        token = sesi_db.buat(self.conn, self.user["id"])
        sesi_db.simpan_pesan(self.conn, token, pesan="Tersimpan.")

        self.assertEqual(sesi_db.ambil_pesan(self.conn, token),
                         ("Tersimpan.", None))
        self.assertEqual(sesi_db.ambil_pesan(self.conn, token), (None, None))

    def test_hapus_semua_sesi_milik_pengguna(self):
        from tabungan import sesi as sesi_db
        t1 = sesi_db.buat(self.conn, self.user["id"])
        t2 = sesi_db.buat(self.conn, self.user["id"])
        self.assertEqual(sesi_db.hapus_semua_milik(self.conn, self.user["id"]), 2)
        self.assertIsNone(sesi_db.ambil(self.conn, t1))
        self.assertIsNone(sesi_db.ambil(self.conn, t2))


if __name__ == "__main__":
    unittest.main(verbosity=2)
