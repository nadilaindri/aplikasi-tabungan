"""Antarmuka grafis (tkinter) aplikasi tabungan."""

import tkinter as tk
from tkinter import messagebox, ttk

from . import transaksi as trx
from .auth import PANJANG_PASSWORD_MIN, AuthError, Sesi
from .database import connect
from .utils import ValidasiError, format_uang

WARNA_MASUK = "#117a3d"
WARNA_KELUAR = "#b3261e"


class LayarLogin(ttk.Frame):
    """Layar login + registrasi."""

    def __init__(self, master, app):
        ttk.Frame.__init__(self, master, padding=24)
        self.app = app

        ttk.Label(self, text="Aplikasi Tabungan", font=("Helvetica", 20, "bold")).pack(
            pady=(0, 2)
        )
        ttk.Label(self, text="Catat uang masuk dan uang keluar tabunganmu").pack(
            pady=(0, 16)
        )

        buku = ttk.Notebook(self)
        buku.pack(fill="both", expand=True)
        buku.add(self._tab_login(buku), text="  Login  ")
        buku.add(self._tab_daftar(buku), text="  Daftar Akun  ")

    # --- tab login ---------------------------------------------------------
    def _tab_login(self, master):
        frame = ttk.Frame(master, padding=20)
        self.login_username = tk.StringVar()
        self.login_password = tk.StringVar()

        ttk.Label(frame, text="Username").grid(row=0, column=0, sticky="w", pady=4)
        e_user = ttk.Entry(frame, textvariable=self.login_username, width=28)
        e_user.grid(row=0, column=1, pady=4)

        ttk.Label(frame, text="Password").grid(row=1, column=0, sticky="w", pady=4)
        e_pass = ttk.Entry(frame, textvariable=self.login_password, show="*", width=28)
        e_pass.grid(row=1, column=1, pady=4)

        ttk.Button(frame, text="Login", command=self.aksi_login).grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=(14, 0)
        )

        e_user.bind("<Return>", lambda _e: e_pass.focus_set())
        e_pass.bind("<Return>", lambda _e: self.aksi_login())
        e_user.focus_set()
        return frame

    def aksi_login(self):
        try:
            self.app.sesi.masuk(self.login_username.get(), self.login_password.get())
        except (AuthError, ValidasiError) as err:
            messagebox.showerror("Login gagal", str(err), parent=self)
            return
        self.login_password.set("")
        self.app.tampilkan_dashboard()

    # --- tab daftar --------------------------------------------------------
    def _tab_daftar(self, master):
        frame = ttk.Frame(master, padding=20)
        self.daftar_nama = tk.StringVar()
        self.daftar_username = tk.StringVar()
        self.daftar_password = tk.StringVar()
        self.daftar_password2 = tk.StringVar()

        baris = [
            ("Nama lengkap", self.daftar_nama, None),
            ("Username", self.daftar_username, None),
            ("Password", self.daftar_password, "*"),
            ("Ulangi password", self.daftar_password2, "*"),
        ]
        for i, (label, var, show) in enumerate(baris):
            ttk.Label(frame, text=label).grid(row=i, column=0, sticky="w", pady=4)
            entry = ttk.Entry(frame, textvariable=var, width=28)
            if show:
                entry.configure(show=show)
            entry.grid(row=i, column=1, pady=4)

        ttk.Label(
            frame,
            text="Username 3-30 karakter, password minimal {} karakter.".format(
                PANJANG_PASSWORD_MIN),
            foreground="#666666",
        ).grid(row=len(baris), column=0, columnspan=2, sticky="w", pady=(8, 0))

        ttk.Button(frame, text="Daftar & Login", command=self.aksi_daftar).grid(
            row=len(baris) + 1, column=0, columnspan=2, sticky="ew", pady=(10, 0)
        )
        return frame

    def aksi_daftar(self):
        if self.daftar_password.get() != self.daftar_password2.get():
            messagebox.showerror(
                "Pendaftaran gagal", "Password dan ulangi password tidak sama.",
                parent=self,
            )
            return
        try:
            self.app.sesi.daftar_lalu_masuk(
                self.daftar_username.get(),
                self.daftar_password.get(),
                self.daftar_nama.get(),
            )
        except (AuthError, ValidasiError) as err:
            messagebox.showerror("Pendaftaran gagal", str(err), parent=self)
            return
        for var in (self.daftar_password, self.daftar_password2):
            var.set("")
        self.app.tampilkan_dashboard()


class LayarDashboard(ttk.Frame):
    """Layar utama: saldo, form transaksi, dan riwayat."""

    def __init__(self, master, app):
        ttk.Frame.__init__(self, master, padding=16)
        self.app = app
        self.conn = app.conn
        self.sesi = app.sesi

        self.var_saldo = tk.StringVar()
        self.var_masuk = tk.StringVar()
        self.var_keluar = tk.StringVar()
        self.var_jumlah = tk.StringVar()
        self.var_keterangan = tk.StringVar()
        self.var_tanggal = tk.StringVar()
        self.var_filter = tk.StringVar(value="Semua")
        # Penabung ikut dicatat di versi desktop juga, supaya datanya sama
        # dengan yang dicatat lewat web dan hitungan per orangnya tetap benar.
        self.var_penabung = tk.StringVar(value=trx.PENABUNG[0])
        self.var_orang = {nama: tk.StringVar(value="-") for nama in trx.PENABUNG}

        self._bangun_header()
        self._bangun_ringkasan()
        self._bangun_form()
        self._bangun_riwayat()
        self.muat_ulang()

    def _bangun_header(self):
        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 12))

        user = self.sesi.user
        ttk.Label(
            header,
            # Tanpa nama, sama seperti versi web: tabungannya milik berdua.
            text="Halo",
            font=("Helvetica", 16, "bold"),
        ).pack(side="left")
        ttk.Label(header, text="  (@{})".format(user["username"]),
                  foreground="#666666").pack(side="left")
        ttk.Button(header, text="Logout", command=self.aksi_logout).pack(side="right")

    def _bangun_ringkasan(self):
        kotak = ttk.LabelFrame(self, text="Ringkasan Tabungan", padding=12)
        kotak.pack(fill="x", pady=(0, 12))

        ttk.Label(kotak, text="Saldo").grid(row=0, column=0, sticky="w")
        ttk.Label(kotak, textvariable=self.var_saldo,
                  font=("Helvetica", 22, "bold")).grid(row=1, column=0, sticky="w")

        ttk.Label(kotak, text="Total uang masuk").grid(row=0, column=1, sticky="w",
                                                       padx=(40, 0))
        ttk.Label(kotak, textvariable=self.var_masuk, foreground=WARNA_MASUK,
                  font=("Helvetica", 13, "bold")).grid(row=1, column=1, sticky="w",
                                                       padx=(40, 0))

        ttk.Label(kotak, text="Total uang keluar").grid(row=0, column=2, sticky="w",
                                                        padx=(40, 0))
        ttk.Label(kotak, textvariable=self.var_keluar, foreground=WARNA_KELUAR,
                  font=("Helvetica", 13, "bold")).grid(row=1, column=2, sticky="w",
                                                       padx=(40, 0))

        # Satu kolom per penabung: siapa sudah mengumpulkan berapa.
        for urutan, nama in enumerate(trx.PENABUNG):
            ttk.Label(kotak, text=nama).grid(row=0, column=3 + urutan, sticky="w",
                                             padx=(40, 0))
            ttk.Label(kotak, textvariable=self.var_orang[nama],
                      font=("Helvetica", 13, "bold")).grid(
                row=1, column=3 + urutan, sticky="w", padx=(40, 0)
            )

    def _bangun_form(self):
        kotak = ttk.LabelFrame(self, text="Catat Transaksi", padding=12)
        kotak.pack(fill="x", pady=(0, 12))

        ttk.Label(kotak, text="Siapa").grid(row=0, column=0, sticky="w")
        ttk.Combobox(
            kotak, textvariable=self.var_penabung, width=10, state="readonly",
            values=trx.PENABUNG,
        ).grid(row=1, column=0, padx=(0, 10))

        ttk.Label(kotak, text="Jumlah (Rp)").grid(row=0, column=1, sticky="w")
        e_jumlah = ttk.Entry(kotak, textvariable=self.var_jumlah, width=16)
        e_jumlah.grid(row=1, column=1, padx=(0, 10))

        ttk.Label(kotak, text="Keterangan").grid(row=0, column=2, sticky="w")
        ttk.Entry(kotak, textvariable=self.var_keterangan, width=30).grid(
            row=1, column=2, padx=(0, 10)
        )

        ttk.Label(kotak, text="Tanggal (YYYY-MM-DD)").grid(row=0, column=3, sticky="w")
        ttk.Entry(kotak, textvariable=self.var_tanggal, width=14).grid(
            row=1, column=3, padx=(0, 10)
        )

        ttk.Button(kotak, text="+ Uang Masuk",
                   command=lambda: self.aksi_catat(trx.JENIS_MASUK)).grid(
            row=1, column=4, padx=(0, 6)
        )
        ttk.Button(kotak, text="- Uang Keluar",
                   command=lambda: self.aksi_catat(trx.JENIS_KELUAR)).grid(
            row=1, column=5
        )

        e_jumlah.bind("<Return>", lambda _e: self.aksi_catat(trx.JENIS_MASUK))
        e_jumlah.focus_set()

    def _bangun_riwayat(self):
        kotak = ttk.LabelFrame(self, text="Riwayat Transaksi", padding=12)
        kotak.pack(fill="both", expand=True)

        bar = ttk.Frame(kotak)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Tampilkan:").pack(side="left")
        pilih = ttk.Combobox(
            bar, textvariable=self.var_filter, width=10, state="readonly",
            values=("Semua", "Masuk", "Keluar"),
        )
        pilih.pack(side="left", padx=(6, 0))
        pilih.bind("<<ComboboxSelected>>", lambda _e: self.muat_ulang())
        ttk.Button(bar, text="Hapus transaksi terpilih",
                   command=self.aksi_hapus).pack(side="right")

        kolom = ("tanggal", "jenis", "oleh", "jumlah", "keterangan")
        self.tabel = ttk.Treeview(kotak, columns=kolom, show="headings", height=10)
        for nama, lebar, anchor in (
            ("tanggal", 100, "center"),
            ("jenis", 90, "center"),
            ("oleh", 90, "center"),
            ("jumlah", 130, "e"),
            ("keterangan", 260, "w"),
        ):
            self.tabel.heading(nama, text=nama.capitalize())
            self.tabel.column(nama, width=lebar, anchor=anchor)

        self.tabel.tag_configure("masuk", foreground=WARNA_MASUK)
        self.tabel.tag_configure("keluar", foreground=WARNA_KELUAR)

        gulir = ttk.Scrollbar(kotak, orient="vertical", command=self.tabel.yview)
        self.tabel.configure(yscrollcommand=gulir.set)
        self.tabel.pack(side="left", fill="both", expand=True)
        gulir.pack(side="right", fill="y")

    # --- aksi --------------------------------------------------------------
    def muat_ulang(self):
        """Segarkan ringkasan dan tabel riwayat dari database."""
        user_id = self.sesi.user_id()
        info = trx.ringkasan(self.conn, user_id)
        self.var_saldo.set(format_uang(info["saldo"]))
        self.var_masuk.set(format_uang(info["total_masuk"]))
        self.var_keluar.set(format_uang(info["total_keluar"]))
        for orang in info["per_penabung"]:
            if orang["nama"] in self.var_orang:
                self.var_orang[orang["nama"]].set(format_uang(orang["saldo"]))

        filter_map = {"Semua": None, "Masuk": trx.JENIS_MASUK, "Keluar": trx.JENIS_KELUAR}
        jenis = filter_map.get(self.var_filter.get())

        self.tabel.delete(*self.tabel.get_children())
        for baris in trx.daftar(self.conn, user_id, jenis=jenis):
            tanda = "+" if baris["jenis"] == trx.JENIS_MASUK else "-"
            self.tabel.insert(
                "", "end", iid=str(baris["id"]),
                values=(
                    baris["tanggal"],
                    baris["jenis"].capitalize(),
                    baris["penabung"] or "-",
                    "{}{}".format(tanda, format_uang(baris["jumlah"])),
                    baris["keterangan"] or "-",
                ),
                tags=(baris["jenis"],),
            )

    def aksi_catat(self, jenis):
        user_id = self.sesi.user_id()
        try:
            trx.tambah(
                self.conn, user_id, jenis,
                self.var_jumlah.get(), self.var_keterangan.get(), self.var_tanggal.get(),
                penabung=self.var_penabung.get(),
            )
        except trx.SaldoKurangError as err:
            lanjut = messagebox.askyesno(
                "Saldo tidak cukup",
                "{}\n\nTetap catat transaksi ini (saldo akan minus)?".format(err),
                parent=self,
            )
            if not lanjut:
                return
            try:
                trx.tambah(
                    self.conn, user_id, jenis,
                    self.var_jumlah.get(), self.var_keterangan.get(),
                    self.var_tanggal.get(), izinkan_saldo_minus=True,
                    penabung=self.var_penabung.get(),
                )
            except ValidasiError as err2:
                messagebox.showerror("Input tidak valid", str(err2), parent=self)
                return
        except ValidasiError as err:
            messagebox.showerror("Input tidak valid", str(err), parent=self)
            return

        self.var_jumlah.set("")
        self.var_keterangan.set("")
        self.muat_ulang()

    def aksi_hapus(self):
        terpilih = self.tabel.selection()
        if not terpilih:
            messagebox.showinfo(
                "Belum ada pilihan",
                "Pilih dulu baris transaksi yang mau dihapus.", parent=self,
            )
            return
        if not messagebox.askyesno(
            "Hapus transaksi",
            "Hapus {} transaksi terpilih? Tindakan ini tidak bisa dibatalkan.".format(
                len(terpilih)
            ),
            parent=self,
        ):
            return
        for iid in terpilih:
            trx.hapus(self.conn, self.sesi.user_id(), int(iid))
        self.muat_ulang()

    def aksi_logout(self):
        if messagebox.askyesno("Logout", "Keluar dari akun ini?", parent=self):
            self.app.logout()


class AplikasiTabungan(tk.Tk):
    """Jendela utama; berpindah antara layar login dan dashboard."""

    def __init__(self, db_path=None):
        tk.Tk.__init__(self)
        self.title("Aplikasi Tabungan")
        self.geometry("760x640")
        self.minsize(700, 600)

        self.conn = connect(db_path)
        self.sesi = Sesi(self.conn)
        self.layar = None

        self.protocol("WM_DELETE_WINDOW", self.tutup)
        self.tampilkan_login()

    def _ganti_layar(self, pembuat):
        if self.layar is not None:
            self.layar.destroy()
        self.layar = pembuat(self)
        self.layar.pack(fill="both", expand=True)

    def tampilkan_login(self):
        self._ganti_layar(lambda master: LayarLogin(master, self))

    def tampilkan_dashboard(self):
        self._ganti_layar(lambda master: LayarDashboard(master, self))

    def logout(self):
        self.sesi.keluar()
        self.tampilkan_login()

    def tutup(self):
        try:
            self.sesi.keluar()
            self.conn.close()
        finally:
            self.destroy()


def jalankan(db_path=None):
    AplikasiTabungan(db_path).mainloop()
