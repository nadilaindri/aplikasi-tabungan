"""Tampilan (HTML + CSS) aplikasi tabungan versi web.

Modul ini hanya merangkai halaman menjadi teks HTML. Urusan permintaan HTTP,
cookie, dan routing ada di tabungan/wsgi.py, supaya tampilan bisa diuji
sendiri dan bisa dipakai baik oleh server pengembangan maupun gunicorn.
"""

import html
import os

from . import transaksi as trx
from .auth import PANJANG_PASSWORD_MIN
from .utils import format_uang


# --------------------------------------------------------------------------
# Tampilan (HTML)
# --------------------------------------------------------------------------
CSS = """
* { box-sizing: border-box; }
/* text-size-adjust: Chrome Android membesarkan sendiri teks pada blok yang
   dianggapnya terlalu kecil, dan itu merusak tata letak yang sudah diatur.
   tap-highlight: kilatan kotak hitam bawaan iOS diganti warna aplikasi. */
html { -webkit-text-size-adjust: 100%; text-size-adjust: 100%;
       -webkit-tap-highlight-color: rgba(11, 92, 171, .14); }
body { margin: 0; color: #1b1b1f; background: #eef1f5;
       background-image: linear-gradient(180deg, #e7ecf3 0%, #eef1f5 320px);
       font: 15px/1.5 -apple-system, "Helvetica Neue", Arial, sans-serif; }
a { color: #0b5cab; }
.wadah { max-width: 940px; margin: 0 auto;
         padding: 26px max(20px, env(safe-area-inset-right)) 60px
                  max(20px, env(safe-area-inset-left)); }
.judul-app { font-size: 26px; font-weight: 700; margin: 0 0 4px; }
.judul-bagian { font-size: 12px; text-transform: uppercase; letter-spacing: .08em;
                color: #5f6368; font-weight: 600; margin: 0 0 10px 4px; }
.sub { color: #5f6368; margin: 0 0 24px; }
.kartu { background: #fff; border: 1px solid #e6e8ec; border-radius: 16px;
         padding: 22px; margin-bottom: 18px;
         box-shadow: 0 2px 10px rgba(16, 24, 40, .05); }
.kartu h2 { font-size: 13px; margin: 0 0 16px; text-transform: uppercase;
            letter-spacing: .07em; color: #5f6368; }
label { display: block; font-size: 13px; font-weight: 600; color: #3c4043;
        margin: 10px 0 5px; }
input[type=text], input[type=password], input[type=date], select {
  width: 100%; padding: 10px 12px; border: 1px solid #d3d6db; border-radius: 10px;
  font-size: 15px; background: #fbfbfc;
  transition: border-color .15s, box-shadow .15s, background .15s; }
input[type=text]:focus, input[type=password]:focus, input[type=date]:focus {
  outline: none; border-color: #0b5cab; background: #fff;
  box-shadow: 0 0 0 3px rgba(11, 92, 171, .16); }
button { cursor: pointer; border: 0; border-radius: 8px; padding: 10px 16px;
         font-size: 15px; font-weight: 600; color: #fff; background: #0b5cab;
         white-space: nowrap; }
button:hover { filter: brightness(1.06); }
button.masuk { background: linear-gradient(180deg, #149152 0%, #117a3d 100%);
               box-shadow: 0 2px 6px rgba(17, 122, 61, .28); }
button.keluar { background: linear-gradient(180deg, #c9342b 0%, #b3261e 100%);
                box-shadow: 0 2px 6px rgba(179, 38, 30, .26); }
button.netral { background: #5f6368; }
button.kecil { padding: 6px 12px; font-size: 13px; font-weight: 500; }
/* ---------- Header dashboard ---------- */
.topbar { display: flex; align-items: center; justify-content: space-between;
  gap: 14px; flex-wrap: wrap; margin-bottom: 18px; padding: 20px 24px;
  border-radius: 16px; color: #fff;
  background: linear-gradient(135deg, #0b5cab 0%, #09457f 55%, #06335f 100%);
  box-shadow: 0 10px 28px rgba(9, 56, 105, .26); }
.topbar .merek { display: flex; align-items: center; gap: 13px; }
.topbar .logo-kotak { width: 42px; height: 42px; border-radius: 12px;
  background: rgba(255,255,255,.17); display: flex; align-items: center;
  justify-content: center; flex: 0 0 auto; }
.topbar .nama { font-size: 20px; font-weight: 700; line-height: 1.25; }
.topbar .user { color: rgba(255,255,255,.72); font-size: 13px; }
button.ghost { background: rgba(255,255,255,.14); color: #fff;
  border: 1px solid rgba(255,255,255,.34); }
button.ghost:hover { background: rgba(255,255,255,.24); }

/* ---------- Kartu ringkasan ---------- */
.ringkasan { display: flex; gap: 14px; flex-wrap: wrap; margin-bottom: 18px; }
.kartu-saldo { flex: 1 1 290px; padding: 22px 24px; border-radius: 16px;
  color: #fff; background: linear-gradient(140deg, #0f7a4b 0%, #0a5c38 100%);
  box-shadow: 0 10px 26px rgba(10, 92, 56, .25); }
.kartu-saldo .label { font-size: 13px; color: rgba(255,255,255,.8);
  text-transform: uppercase; letter-spacing: .07em; }
.kartu-saldo .saldo { font-size: 34px; font-weight: 700; letter-spacing: -.02em;
  margin-top: 4px; font-variant-numeric: tabular-nums; }
.kartu-saldo .catatan { font-size: 13px; color: rgba(255,255,255,.78);
  margin-top: 6px; }
.stat { flex: 1 1 170px; background: #fff; border: 1px solid #e6e8ec;
  border-radius: 16px; padding: 20px; display: flex; flex-direction: column;
  justify-content: center; box-shadow: 0 2px 8px rgba(16,24,40,.05); }
.stat .label { font-size: 12px; color: #5f6368; text-transform: uppercase;
  letter-spacing: .06em; }
.stat .nilai-masuk { font-size: 21px; font-weight: 700; color: #117a3d;
  margin-top: 5px; font-variant-numeric: tabular-nums; }
.stat .nilai-keluar { font-size: 21px; font-weight: 700; color: #b3261e;
  margin-top: 5px; font-variant-numeric: tabular-nums; }

/* ---------- Lencana jenis transaksi ---------- */
.badge { display: inline-block; padding: 3px 11px; border-radius: 999px;
  font-size: 12px; font-weight: 600; }
.badge.masuk { background: #e6f4ea; color: #10652f; }
.badge.keluar { background: #fce8e6; color: #8c1d18; }
.baris-form { display: flex; gap: 12px; flex-wrap: wrap; align-items: flex-end; }
.baris-form > div { flex: 1 1 150px; }
.baris-form label { margin-top: 0; }
.tombol-aksi { flex: 0 0 auto; display: flex; gap: 8px; }
.tabel-bungkus { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
th, td { text-align: left; padding: 12px 10px; border-bottom: 1px solid #eef0f3;
         white-space: nowrap; }
th { font-size: 11px; text-transform: uppercase; letter-spacing: .07em;
     color: #80868b; font-weight: 600; }
tbody tr:last-child td { border-bottom: 0; }
tbody tr:hover td { background: #f8f9fb; }
td.keterangan { white-space: normal; color: #3c4043; }
td.aksi { text-align: right; }
td.jumlah { text-align: right; font-variant-numeric: tabular-nums;
            font-weight: 600; }
tr.masuk td.jumlah { color: #117a3d; }
tr.keluar td.jumlah { color: #b3261e; }
.filter { display: flex; gap: 6px; margin-bottom: 14px; background: #eef0f3;
          padding: 4px; border-radius: 11px; width: fit-content; }
.filter a { padding: 6px 15px; border-radius: 8px; text-decoration: none;
            color: #5f6368; font-size: 13px; font-weight: 600;
            transition: background .15s, color .15s; }
.filter a:hover { color: #1b1b1f; }
.filter a.aktif { background: #fff; color: #0b5cab;
                  box-shadow: 0 1px 3px rgba(16, 24, 40, .14); }
button.hapus { background: transparent; color: #80868b; font-weight: 500;
               border: 1px solid #e0e2e6; }
button.hapus:hover { background: #fce8e6; color: #b3261e;
                     border-color: #f3c2bd; }
.pesan { padding: 11px 14px; border-radius: 8px; margin-bottom: 16px;
         font-size: 14px; }
.pesan.ok { background: #e6f4ea; color: #10652f; border: 1px solid #b7dfc3; }
.pesan.galat { background: #fce8e6; color: #8c1d18; border: 1px solid #f3c2bd; }
.kosong { color: #80868b; padding: 16px 0; }
.bantuan { font-size: 12px; color: #80868b; margin-top: 8px; }

/* ---------- Halaman login & daftar ---------- */
body.auth-page { background: #0a3c70;
  background-image:
    radial-gradient(900px 480px at 12% -10%, #1769bd 0%, rgba(23,105,189,0) 60%),
    radial-gradient(700px 420px at 100% 110%, #0f7a4b 0%, rgba(15,122,75,0) 55%),
    linear-gradient(150deg, #0b4b8a 0%, #072c52 100%); }
/* 100dvh, bukan 100vh: di HP, 100vh dihitung seolah bilah alamat selalu
   tersembunyi, sehingga halaman jadi lebih tinggi dari layar dan ikut
   bergeser saat bilah itu muncul-hilang. 100vh ditulis dulu sebagai
   cadangan untuk browser lama. */
body.auth-page .wadah { max-width: 880px; min-height: 100vh;
  min-height: 100dvh; display: flex;
  align-items: center; justify-content: center;
  padding: max(32px, env(safe-area-inset-top)) max(20px, env(safe-area-inset-right))
           max(32px, env(safe-area-inset-bottom)) max(20px, env(safe-area-inset-left)); }
.auth-kotak { display: flex; width: 100%; background: #fff; border-radius: 20px;
  overflow: hidden; box-shadow: 0 24px 60px rgba(4, 22, 44, .35);
  border: 1px solid rgba(255,255,255,.14); }

/* gap:0 penting. Dengan gap, sisa ruang di panel tidak terbagi rata oleh
   margin auto di .kami, dan isinya terlihat ketarik ke atas. */
.auth-brand { flex: 1 1 45%; padding: 36px 30px; color: #fff; display: flex;
  flex-direction: column; gap: 0;
  background: linear-gradient(160deg, #0b5cab 0%, #09457f 48%, #06335f 100%); }
/* Dipusatkan supaya satu sumbu dengan blok foto di bawahnya. Rata kiri
   membuat panelnya terasa miring karena isi lainnya di tengah. */
.auth-brand .logo { display: flex; align-items: center; justify-content: center;
  gap: 11px; font-size: 18px; font-weight: 700; letter-spacing: .01em; }
.auth-brand .logo-kotak { width: 40px; height: 40px; border-radius: 11px;
  background: rgba(255,255,255,.16); display: flex; align-items: center;
  justify-content: center; }
/* margin auto di atas dan bawah: sisa ruang panel terbagi rata, jadi blok
   foto duduk di tengah berapa pun tinggi kolom form di sebelahnya. */
.auth-brand .kami { margin: auto 0; display: flex; flex-direction: column;
  align-items: center; gap: 15px; text-align: center; }
.auth-brand .bingkai-foto { position: relative; display: flex;
  justify-content: center; width: 100%; }
/* Cahaya lembut di belakang foto, supaya fotonya tidak terasa ditempel
   begitu saja di atas bidang biru. */
.auth-brand .bingkai-foto::before { content: ''; position: absolute;
  left: 50%; top: 52%; transform: translate(-50%, -50%);
  width: 250px; height: 250px; border-radius: 50%;
  background: radial-gradient(circle, rgba(255,255,255,.22) 0%,
    rgba(255,255,255,0) 68%); }
/* height:auto wajib: atribut height='480' pada <img> dihitung browser
   sebagai height: 480px, dan itu mengalahkan aspect-ratio sehingga fotonya
   jadi memanjang. Atributnya tetap dipasang supaya tata letak tidak
   melompat sebelum gambarnya termuat. */
.auth-brand .foto-kami { position: relative; width: 100%; max-width: 206px;
  height: auto; aspect-ratio: 1 / 1;
  object-fit: cover; display: block; border-radius: 22px;
  border: 1px solid rgba(255,255,255,.3);
  box-shadow: 0 16px 36px rgba(3, 18, 36, .42),
              0 0 0 6px rgba(255,255,255,.07); }
.auth-brand .nama-kami { font-size: 18px; font-weight: 700;
  letter-spacing: .005em; line-height: 1.3; }
.auth-brand .sub-kami { margin-top: 5px; font-size: 13px;
  color: rgba(255,255,255,.62); letter-spacing: .02em; }

.auth-form { flex: 1 1 55%; padding: 34px 38px 36px; }
.auth-form h1 { font-size: 22px; margin: 0 0 4px; letter-spacing: -.01em; }
.auth-form .sub-form { margin: 0 0 20px; color: #5f6368; font-size: 14px; }

.tab-radio { position: absolute; opacity: 0; pointer-events: none; }
.tabs { display: flex; gap: 4px; background: #eef0f3; padding: 4px;
  border-radius: 11px; margin-bottom: 20px; }
.tabs label { flex: 1; margin: 0; text-align: center; padding: 9px 8px;
  border-radius: 8px; font-size: 14px; font-weight: 600; color: #5f6368;
  cursor: pointer; transition: background .15s, color .15s; }
.tabs label:hover { color: #1b1b1f; }
.panel { display: none; }
#tab-login:checked ~ .panel-login,
#tab-daftar:checked ~ .panel-daftar { display: block; }
#tab-login:checked ~ .tabs label[for=tab-login],
#tab-daftar:checked ~ .tabs label[for=tab-daftar] {
  background: #fff; color: #0b5cab; box-shadow: 0 1px 3px rgba(16,24,40,.14); }

.auth-form label { font-size: 13px; font-weight: 600; color: #3c4043;
  margin: 14px 0 6px; }
.auth-form input[type=text], .auth-form input[type=password] {
  padding: 11px 12px; border-radius: 10px; border: 1px solid #d3d6db;
  background: #fbfbfc; transition: border-color .15s, box-shadow .15s; }
.auth-form input[type=text]:focus, .auth-form input[type=password]:focus {
  outline: none; border-color: #0b5cab; background: #fff;
  box-shadow: 0 0 0 3px rgba(11,92,171,.16); }
.auth-form button[type=submit] { width: 100%; margin-top: 20px; padding: 12px;
  font-size: 15px; border-radius: 10px;
  background: linear-gradient(180deg, #0f6ac4 0%, #0b5cab 100%);
  box-shadow: 0 2px 6px rgba(11,92,171,.3); }
.auth-form button[type=submit]:hover { filter: brightness(1.06); }
.auth-form .bantuan { margin-top: 10px; line-height: 1.45; }
.auth-form .bantuan.tengah { text-align: center; margin-top: 16px;
  font-size: 13px; }
.auth-form .bantuan a { color: #0b5cab; text-decoration: none; font-weight: 600; }
.auth-form .bantuan a:hover { text-decoration: underline; }
.opsional { font-weight: 400; color: #80868b; }
.dua-kolom { display: flex; gap: 12px; }
.dua-kolom > div { flex: 1; }
.dua-kolom label { margin-top: 14px; }

/* Tombol mata untuk melihat isi kolom password. Pembungkus dan tombolnya
   dibuat oleh JavaScript di akhir halaman, bukan ditulis di HTML: kalau
   JavaScript mati, kolom passwordnya tetap tampil normal dan form tetap
   bisa dikirim, cuma tanpa tombol itu. */
.bungkus-password { position: relative; display: block; }
.bungkus-password input[type=text],
.bungkus-password input[type=password] { padding-right: 46px; }
button.lihat-password {
  position: absolute; right: 5px; top: 50%; transform: translateY(-50%);
  background: none; color: #80868b; padding: 7px; border-radius: 8px;
  display: flex; align-items: center; justify-content: center; }
button.lihat-password:hover { background: #eef3fb; color: #0b5cab;
  filter: none; }
button.lihat-password:focus-visible { outline: 2px solid #0b5cab;
  outline-offset: 1px; }

/* --- Layar sentuh (HP dan tablet, Android maupun iOS) -------------------
   Dipilih berdasarkan jenis penunjuknya, bukan lebar layar: iPad dalam
   posisi tegak lebarnya 768px, lebih lebar dari breakpoint mana pun di
   bawah, tapi tetap perlu perlakuan yang sama. */
@media (pointer: coarse) {
  /* 16px itu angka ajaib di Safari iOS: kolom isian dengan font di
     bawahnya membuat halaman otomatis di-zoom begitu kolomnya disentuh,
     dan tidak pernah kembali seperti semula. */
  input[type=text], input[type=password], input[type=date], select
    { font-size: 16px; }

  /* Area sentuh minimal: 44px anjuran Apple, 48px anjuran Android. */
  .tabs label { padding: 13px 8px; }
  button { min-height: 44px; }
  button.kecil { min-height: 40px; }
  button.lihat-password { min-height: 44px; min-width: 44px; padding: 10px; }
  .auth-form .bantuan.tengah a { display: inline-block; padding: 10px 14px; }
  .filter a { padding: 12px 15px; }
}

@media (max-width: 540px) {
  /* Riwayat berhenti berbentuk tabel dan jadi tumpukan kartu. Sebagai
     tabel, lebarnya 474px di layar 375px: kolom keterangan terpotong dan
     tombol Hapus sama sekali di luar layar sampai digeser ke samping. */
  .tabel-bungkus { overflow-x: visible; }
  table, tbody { display: block; width: 100%; }
  thead { display: none; }
  tbody tr { display: grid; grid-template-columns: 1fr auto;
    grid-template-areas: "jenis jumlah" "ket ket" "tanggal aksi";
    gap: 5px 10px; align-items: center;
    padding: 14px 0; border-bottom: 1px solid #eef0f3; }
  tbody tr:last-child { border-bottom: 0; padding-bottom: 2px; }
  tbody tr td { display: block; border: 0; padding: 0; white-space: normal; }
  tbody tr:hover td { background: transparent; }
  td.jenis-sel { grid-area: jenis; }
  td.jumlah { grid-area: jumlah; text-align: right; font-size: 16px; }
  td.keterangan { grid-area: ket; color: #3c4043; }
  td.tanggal { grid-area: tanggal; color: #5f6368; font-size: 13px; }
  td.aksi { grid-area: aksi; text-align: right; }

  .wadah { padding: 16px 14px 44px; }
  .topbar { padding: 16px 18px; gap: 10px; flex-wrap: nowrap; }
  .topbar .merek { gap: 10px; min-width: 0; }
  .topbar .logo-kotak { width: 36px; height: 36px; border-radius: 10px; }
  .topbar .nama { font-size: 16px; }
  .topbar .user { font-size: 12px; }
  .topbar button.ghost { padding: 8px 12px; font-size: 13px; }
  .kartu { padding: 18px; }
  .kartu-saldo { padding: 18px 20px; }
  .kartu-saldo .saldo { font-size: 28px; }
  .stat .nilai-masuk, .stat .nilai-keluar { font-size: 19px; }
}

@media (max-width: 720px) {
  .auth-kotak { flex-direction: column; }
  .auth-brand { padding: 24px 24px 22px; gap: 16px; }
  /* Di layar sempit panelnya menumpuk di atas form, jadi fotonya dikecilkan
     supaya kolom login tidak terdorong jauh ke bawah layar. */
  .auth-brand .kami { flex-direction: row; gap: 14px; text-align: left;
    justify-content: center; }
  /* width:auto wajib di sini: pembungkus fotonya lebar penuh seperti di
     layar lebar akan menghimpit nama sampai terpotong jadi dua baris. */
  .auth-brand .bingkai-foto { width: auto; flex: 0 0 auto; }
  .auth-brand .bingkai-foto::before { display: none; }
  .auth-brand .foto-kami { max-width: 60px; border-radius: 14px;
    box-shadow: 0 6px 16px rgba(3, 18, 36, .34); }
  .auth-brand .nama-kami { font-size: 16px; white-space: nowrap; }
  .auth-brand .sub-kami { margin-top: 2px; font-size: 12px; }
  .auth-form { padding: 26px 24px 30px; }
  .dua-kolom { flex-direction: column; gap: 0; }
  body.auth-page .wadah { padding: 18px 14px; }
}
"""


def esc(nilai):
    return html.escape("" if nilai is None else str(nilai))


# Satu-satunya JavaScript di aplikasi ini. Tugasnya menambahkan tombol mata di
# setiap kolom password supaya isinya bisa diintip saat diketik — password 12
# karakter susah diketik sambil buta, apalagi harus dua kali saat mendaftar.
#
# Sengaja tidak ditulis langsung di HTML melainkan dipasang dari sini, supaya
# kalau JavaScript dimatikan halamannya tidak menyisakan tombol yang tidak
# berfungsi: kolom passwordnya tetap normal dan form tetap bisa dikirim.
#
# Isi password tidak pernah disalin ke mana pun — yang berubah cuma atribut
# type pada kolom yang sama, dari "password" ke "text" dan sebaliknya.
SKRIP_LIHAT_PASSWORD = """
(function () {
  var MATA = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" \
stroke="currentColor" stroke-width="2" stroke-linecap="round" \
stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/>\
<circle cx="12" cy="12" r="3"/></svg>';
  var MATA_CORET = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" \
stroke="currentColor" stroke-width="2" stroke-linecap="round" \
stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8\
a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 \
0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/>\
<line x1="1" y1="1" x2="23" y2="23"/></svg>';

  var kolom = document.querySelectorAll('input[type=password]');
  for (var i = 0; i < kolom.length; i++) {
    pasang(kolom[i]);
  }

  function pasang(input) {
    var bungkus = document.createElement('span');
    bungkus.className = 'bungkus-password';
    input.parentNode.insertBefore(bungkus, input);
    bungkus.appendChild(input);

    var tombol = document.createElement('button');
    tombol.type = 'button';
    tombol.className = 'lihat-password';
    tombol.innerHTML = MATA;
    tombol.title = 'Tampilkan password';
    tombol.setAttribute('aria-label', 'Tampilkan password');
    tombol.setAttribute('tabindex', '-1');

    tombol.addEventListener('click', function () {
      var disembunyikan = input.type === 'password';
      input.type = disembunyikan ? 'text' : 'password';
      tombol.innerHTML = disembunyikan ? MATA_CORET : MATA;
      var teks = disembunyikan ? 'Sembunyikan password' : 'Tampilkan password';
      tombol.title = teks;
      tombol.setAttribute('aria-label', teks);
      input.focus();
    });

    bungkus.appendChild(tombol);
  }
})();
"""


def kerangka(judul, isi, kelas_body=""):
    # Catatan: template ini dipakai dengan .format(), jadi CSS dan skrip
    # dikirim sebagai argumen. Kalau ditempel langsung ke dalam string,
    # kurung kurawal di dalamnya akan dikira penanda format dan meledak.
    return (
        "<!DOCTYPE html><html lang='id'><head><meta charset='utf-8'>"
        # viewport-fit=cover: di iPhone berponi, halaman boleh memakai
        # seluruh layar, dan CSS yang mengatur jarak ke tepi lewat
        # env(safe-area-inset-*). Zoom cubit sengaja tidak dimatikan.
        "<meta name='viewport' content='width=device-width, initial-scale=1, "
        "viewport-fit=cover'>"
        # Mewarnai bilah alamat Chrome Android mengikuti warna aplikasi.
        "<meta name='theme-color' content='#0b5cab'>"
        "<meta name='color-scheme' content='light'>"
        "<title>{judul}</title>{ikon}<style>{css}</style></head>"
        "<body class='{kelas}'><div class='wadah'>{isi}</div>"
        "<script>{skrip}</script></body></html>"
    ).format(judul=esc(judul), css=CSS, isi=isi, kelas=kelas_body,
             skrip=SKRIP_LIHAT_PASSWORD, ikon=_tautan_ikon())


def _tautan_ikon():
    """Satu tautan ikon saja: foto kalau ada, kalau tidak logo bawaan.

    Sengaja bukan dua-duanya sekaligus, supaya tidak ada permintaan ke
    berkas yang tidak ada (404) di setiap kali halaman dibuka.
    """
    if favicon_foto_ada():
        # apple-touch-icon dipakai iOS kalau halamannya ditambahkan ke Layar
        # Utama. Tanpa ini iOS memakai potongan tangkapan layar halaman.
        return ("<link rel='icon' type='image/png' href='/favicon.png'>"
                "<link rel='apple-touch-icon' href='/favicon.png'>")
    return "<link rel='icon' type='image/svg+xml' href='/favicon.svg'>"


def blok_pesan(pesan, galat):
    keluaran = ""
    if galat:
        keluaran += "<div class='pesan galat'>{}</div>".format(esc(galat))
    if pesan:
        keluaran += "<div class='pesan ok'>{}</div>".format(esc(pesan))
    return keluaran


# Ikon kecil yang muncul di tab browser. Tanpa ini Chrome memakai ikon bola
# dunia bawaannya. Dibuat sebagai SVG, bukan berkas gambar, supaya tidak ada
# berkas biner yang perlu ikut di-commit.
#
# Mau menggantinya dengan foto? Taruh fotonya sebagai berkas PNG persegi di
# tabungan/statis/favicon.png lalu nyalakan ulang servernya. Kalau berkas itu
# ada, dia yang dipakai dan SVG di bawah ini diabaikan.
FAVICON_SVG = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'>"
    "<rect width='64' height='64' rx='14' fill='#0b5cab'/>"
    "<g fill='none' stroke='#fff' stroke-width='4' stroke-linecap='round' "
    "stroke-linejoin='round' transform='translate(8 8) scale(2)'>"
    "<path d='M20 8V6.6A1.6 1.6 0 0 0 18.4 5H5.2A2.2 2.2 0 0 0 3 7.2v9.6"
    "A2.2 2.2 0 0 0 5.2 19h13.2a1.6 1.6 0 0 0 1.6-1.6V16'/>"
    "<path d='M21.5 8.5h-5a3.5 3.5 0 0 0 0 7h5a.5.5 0 0 0 .5-.5v-6"
    "a.5.5 0 0 0-.5-.5Z'/></g></svg>"
)

# Folder berkas statis. Satu-satunya isinya untuk saat ini adalah favicon
# pengganti kalau pemiliknya mau memakai fotonya sendiri.
FOLDER_STATIS = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "statis")
BERKAS_FAVICON_FOTO = os.path.join(FOLDER_STATIS, "favicon.png")
BERKAS_FOTO_PANEL = os.path.join(FOLDER_STATIS, "foto.png")

# Berkas yang boleh diminta lewat URL, dipetakan dari jalurnya. Sengaja
# daftar tertutup, bukan "apa pun yang ada di folder statis": jalur dari
# luar tidak pernah dipakai untuk menyusun nama berkas.
BERKAS_STATIS = {
    "/favicon.png": (BERKAS_FAVICON_FOTO, "image/png"),
    "/foto.png": (BERKAS_FOTO_PANEL, "image/png"),
}


def favicon_foto_ada():
    """True bila pemiliknya menaruh ikon fotonya di tabungan/statis/."""
    return os.path.isfile(BERKAS_FAVICON_FOTO)


def foto_panel_ada():
    """True bila ada foto untuk panel kiri halaman login."""
    return os.path.isfile(BERKAS_FOTO_PANEL)


LOGO_SVG = (
    "<svg width='21' height='21' viewBox='0 0 24 24' fill='none' stroke='#fff' "
    "stroke-width='1.9' stroke-linecap='round' stroke-linejoin='round'>"
    "<path d='M20 8V6.6A1.6 1.6 0 0 0 18.4 5H5.2A2.2 2.2 0 0 0 3 7.2v9.6"
    "A2.2 2.2 0 0 0 5.2 19h13.2a1.6 1.6 0 0 0 1.6-1.6V16'/>"
    "<path d='M21.5 8.5h-5a3.5 3.5 0 0 0 0 7h5a.5.5 0 0 0 .5-.5v-6"
    "a.5.5 0 0 0-.5-.5Z'/><path d='M16.8 12h.01'/></svg>"
)

# Nama yang tampil di panel kiri halaman login. Ganti di sini saja.
NAMA_PEMILIK = "Nadila dan Dendy"


def _panel_merek():
    """Panel biru di sisi kiri halaman login/daftar/lupa password.

    Sengaja dibuat sederhana: nama aplikasi, foto pemiliknya, dan namanya.
    Dulu di sini ada judul besar dan daftar keunggulan, tapi itu bahasa
    halaman jualan — aplikasi ini cuma dipakai pemiliknya sendiri.
    """
    isi_kami = ""
    if foto_panel_ada():
        isi_kami = (
            "<div class='bingkai-foto'>"
            "<img class='foto-kami' src='/foto.png' width='480' height='480' "
            "alt='Foto {nama}'></div>"
        ).format(nama=esc(NAMA_PEMILIK))
    isi_kami += (
        "<div><div class='nama-kami'>{nama}</div>"
        "<div class='sub-kami'>Tabungan bersama</div></div>"
    ).format(nama=esc(NAMA_PEMILIK))

    return (
        "<aside class='auth-brand'>"
        "<div class='logo'><span class='logo-kotak'>{logo}</span>"
        "Aplikasi Tabungan</div>"
        "<div class='kami'>{kami}</div>"
        "</aside>"
    ).format(logo=LOGO_SVG, kami=isi_kami)


def _kerangka_auth(judul, isi_panel, pesan=None, galat=None):
    """Kerangka halaman satu panel (lupa password, atur ulang, pesan)."""
    return kerangka(
        judul,
        "<div class='auth-kotak'>{merek}<section class='auth-form'>"
        "{pesan_blok}{isi}</section></div>".format(
            merek=_panel_merek(),
            pesan_blok=blok_pesan(pesan, galat),
            isi=isi_panel,
        ),
        kelas_body="auth-page",
    )


def halaman_login(pesan=None, galat=None, nilai=None, tab="login"):
    """Halaman login + daftar. `tab` menentukan panel mana yang terbuka."""
    nilai = nilai or {}
    daftar_aktif = (tab == "daftar")

    return kerangka(
        "Login - Aplikasi Tabungan",
        "<div class='auth-kotak'>"
        "{merek}"
        "<section class='auth-form'>"
        "{pesan_blok}"
        "<input class='tab-radio' type='radio' name='tab' id='tab-login'{cl}>"
        "<input class='tab-radio' type='radio' name='tab' id='tab-daftar'{cd}>"
        "<div class='tabs'>"
        "<label for='tab-login'>Login</label>"
        "<label for='tab-daftar'>Daftar Akun</label>"
        "</div>"
        # --- panel login ---
        "<div class='panel panel-login'>"
        "<h1>Selamat datang kembali</h1>"
        "<p class='sub-form'>Masuk untuk melihat saldo tabunganmu.</p>"
        "<form method='post' action='/login'>"
        "<label for='lu'>Username</label>"
        "<input id='lu' type='text' name='username' value='{u}' "
        "autocapitalize='none' autocorrect='off' spellcheck='false' "
        "placeholder='username kamu' autocomplete='username'{fokus_login}>"
        "<label for='lp'>Password</label>"
        "<input id='lp' type='password' name='password' placeholder='&bull;&bull;&bull;"
        "&bull;&bull;&bull;&bull;&bull;' autocomplete='current-password'>"
        "<button type='submit'>Login</button>"
        "<p class='bantuan tengah'><a href='/lupa-password'>Lupa password?</a></p>"
        "</form></div>"
        # --- panel daftar ---
        "<div class='panel panel-daftar'>"
        "<h1>Buat akun baru</h1>"
        "<p class='sub-form'>Gratis, dan datanya tersimpan di komputermu sendiri.</p>"
        "<form method='post' action='/daftar'>"
        "<label for='dn'>Nama lengkap</label>"
        "<input id='dn' type='text' name='nama' value='{n}' "
        "placeholder='Nama lengkap kamu'{fokus_daftar}>"
        "<label for='du'>Username</label>"
        "<input id='du' type='text' name='username' value='{du}' "
        "autocapitalize='none' autocorrect='off' spellcheck='false' "
        "placeholder='misal: nadila' autocomplete='username'>"
        "<label for='de'>Email <span class='opsional'>(opsional)</span></label>"
        "<input id='de' type='text' name='email' value='{de}' "
        "inputmode='email' autocapitalize='none' autocorrect='off' "
        "placeholder='nama@contoh.com' autocomplete='email'>"
        "<div class='dua-kolom'>"
        "<div><label for='dp'>Password</label>"
        "<input id='dp' type='password' name='password' "
        "autocomplete='new-password'></div>"
        "<div><label for='dp2'>Ulangi password</label>"
        "<input id='dp2' type='password' name='password2' "
        "autocomplete='new-password'></div>"
        "</div>"
        "<p class='bantuan'>Username 3-30 karakter. Password minimal "
        "{min_pw} karakter &mdash; paling aman beberapa kata yang disambung. "
        "Email dipakai kalau lupa password.</p>"
        "<button type='submit'>Daftar &amp; Login</button>"
        "</form></div>"
        "</section></div>".format(
            merek=_panel_merek(),
            pesan_blok=blok_pesan(pesan, galat),
            cl="" if daftar_aktif else " checked",
            cd=" checked" if daftar_aktif else "",
            min_pw=PANJANG_PASSWORD_MIN,
            fokus_login="" if daftar_aktif else " autofocus",
            fokus_daftar=" autofocus" if daftar_aktif else "",
            u=esc(nilai.get("username")),
            n=esc(nilai.get("nama")),
            du=esc(nilai.get("daftar_username")),
            de=esc(nilai.get("email")),
        ),
        kelas_body="auth-page",
    )


def _baris_tabel(daftar_trx, csrf):
    if not daftar_trx:
        return "<p class='kosong'>Belum ada transaksi. Catat yang pertama di atas.</p>"

    baris = []
    for b in daftar_trx:
        tanda = "+" if b["jenis"] == trx.JENIS_MASUK else "-"
        baris.append(
            "<tr class='{jenis}'><td class='tanggal'>{tanggal}</td>"
            "<td class='jenis-sel'><span class='badge {jenis}'>{label}</span></td>"
            "<td class='jumlah'>{tanda}{jumlah}</td>"
            "<td class='keterangan'>{ket}</td>"
            "<td class='aksi'><form method='post' action='/hapus' "
            "onsubmit=\"return confirm('Hapus transaksi ini?')\">"
            "<input type='hidden' name='csrf' value='{csrf}'>"
            "<input type='hidden' name='id' value='{id}'>"
            "<button class='hapus kecil' type='submit'>Hapus</button>"
            "</form></td></tr>".format(
                jenis=esc(b["jenis"]),
                tanggal=esc(b["tanggal"]),
                label=esc(b["jenis"].capitalize()),
                tanda=tanda,
                jumlah=esc(format_uang(b["jumlah"])),
                ket=esc(b["keterangan"] or "-"),
                csrf=esc(csrf),
                id=int(b["id"]),
            )
        )
    return (
        "<div class='tabel-bungkus'><table><thead><tr><th>Tanggal</th><th>Jenis</th>"
        "<th style='text-align:right'>Jumlah</th><th>Keterangan</th><th></th>"
        "</tr></thead><tbody>" + "".join(baris) + "</tbody></table></div>"
    )


def halaman_dashboard(user, info, daftar_trx, filter_aktif, csrf, hari_ini,
                      pesan=None, galat=None):
    tombol_filter = []
    for kode, label in (("semua", "Semua"), ("masuk", "Masuk"), ("keluar", "Keluar")):
        kelas = " class='aktif'" if kode == filter_aktif else ""
        tombol_filter.append(
            "<a href='/?filter={}'{}>{}</a>".format(kode, kelas, label)
        )

    return kerangka(
        "Tabungan Bersama",
        # Satu template utuh: jangan gabung dengan '+' lalu .format(), karena
        # .format() hanya akan mengenai potongan string terakhir.
        "<div class='topbar'>"
        "<div class='merek'><span class='logo-kotak'>{logo}</span>"
        "<div><div class='nama'>Halo, {nama}</div>"
        "<div class='user'>@{username}</div></div></div>"
        "<form method='post' action='/logout'>"
        "<input type='hidden' name='csrf' value='{csrf}'>"
        "<button class='ghost' type='submit'>Logout</button></form></div>"
        "{pesan_blok}"
        "<h2 class='judul-bagian'>Ringkasan Tabungan</h2>"
        "<div class='ringkasan'>"
        "<div class='kartu-saldo'><div class='label'>Saldo</div>"
        "<div class='saldo'>{saldo}</div>"
        "<div class='catatan'>{n} transaksi tercatat</div></div>"
        "<div class='stat'><div class='label'>Total uang masuk</div>"
        "<div class='nilai-masuk'>{masuk}</div></div>"
        "<div class='stat'><div class='label'>Total uang keluar</div>"
        "<div class='nilai-keluar'>{keluar}</div></div>"
        "</div>"
        "<div class='kartu'><h2>Catat Transaksi</h2>"
        "<form method='post' action='/transaksi'>"
        "<input type='hidden' name='csrf' value='{csrf}'>"
        "<div class='baris-form'>"
        "<div><label for='j'>Jumlah (Rp)</label>"
        "<input id='j' type='text' name='jumlah' placeholder='50.000' "
        "inputmode='decimal' autofocus></div>"
        "<div style='flex:2 1 240px'><label for='k'>Keterangan</label>"
        "<input id='k' type='text' name='keterangan'>"
        "</div>"
        "<div><label for='t'>Tanggal</label>"
        "<input id='t' type='date' name='tanggal' value='{hari_ini}'></div>"
        "<div class='tombol-aksi'>"
        "<button class='masuk' type='submit' name='jenis' value='masuk'>"
        "+ Uang Masuk</button>"
        "<button class='keluar' type='submit' name='jenis' value='keluar'>"
        "- Uang Keluar</button></div>"
        "</div></form></div>"
        "<div class='kartu'><h2>Riwayat Transaksi</h2>"
        "<div class='filter'>{filter}</div>{tabel}</div>".format(
            logo=LOGO_SVG,
            nama=esc(user["nama"]),
            username=esc(user["username"]),
            csrf=esc(csrf),
            pesan_blok=blok_pesan(pesan, galat),
            saldo=esc(format_uang(info["saldo"])),
            masuk=esc(format_uang(info["total_masuk"])),
            keluar=esc(format_uang(info["total_keluar"])),
            n=info["jumlah_transaksi"],
            hari_ini=esc(hari_ini),
            filter="".join(tombol_filter),
            tabel=_baris_tabel(daftar_trx, csrf),
        ),
    )


def halaman_konfirmasi_minus(pesan_galat, data, csrf):
    return kerangka(
        "Saldo tidak cukup",
        "<h1 class='judul-app'>Saldo tidak cukup</h1>"
        "<div class='kartu'>"
        "<div class='pesan galat'>{pesan}</div>"
        "<p>Tetap catat transaksi ini? Saldo tabungan akan menjadi minus.</p>"
        "<div style='display:flex; gap:10px'>"
        "<form method='post' action='/transaksi'>"
        "<input type='hidden' name='csrf' value='{csrf}'>"
        "<input type='hidden' name='jenis' value='keluar'>"
        "<input type='hidden' name='jumlah' value='{jumlah}'>"
        "<input type='hidden' name='keterangan' value='{ket}'>"
        "<input type='hidden' name='tanggal' value='{tanggal}'>"
        "<input type='hidden' name='paksa' value='1'>"
        "<button class='keluar' type='submit'>Ya, tetap catat</button></form>"
        "<form method='get' action='/'>"
        "<button class='netral' type='submit'>Batal</button></form>"
        "</div></div>".format(
            pesan=esc(pesan_galat),
            csrf=esc(csrf),
            jumlah=esc(data.get("jumlah")),
            ket=esc(data.get("keterangan")),
            tanggal=esc(data.get("tanggal")),
        ),
    )


# --------------------------------------------------------------------------
# Lupa password
# --------------------------------------------------------------------------
def halaman_lupa_password(pesan=None, galat=None, nilai=None):
    nilai = nilai or {}
    return _kerangka_auth(
        "Lupa password - Aplikasi Tabungan",
        "<h1>Lupa password</h1>"
        "<p class='sub-form'>Masukkan username atau email akunmu. Kalau akunnya "
        "ada dan punya email, kami kirim tautan untuk membuat password baru.</p>"
        "<form method='post' action='/lupa-password'>"
        "<label for='fi'>Username atau email</label>"
        "<input id='fi' type='text' name='identitas' value='{id}' "
        "autocapitalize='none' autocorrect='off' spellcheck='false' "
        "placeholder='username atau nama@contoh.com' autofocus>"
        "<button type='submit'>Kirim tautan reset</button>"
        "<p class='bantuan tengah'><a href='/login'>Kembali ke login</a></p>"
        "</form>".format(id=esc(nilai.get("identitas"))),
        pesan, galat,
    )


def halaman_reset_password(token, pesan=None, galat=None):
    return _kerangka_auth(
        "Buat password baru - Aplikasi Tabungan",
        "<h1>Buat password baru</h1>"
        "<p class='sub-form'>Masukkan password barumu. Setelah ini kamu akan "
        "logout dari semua perangkat.</p>"
        "<form method='post' action='/reset-password'>"
        "<input type='hidden' name='token' value='{token}'>"
        "<label for='np'>Password baru</label>"
        "<input id='np' type='password' name='password' "
        "autocomplete='new-password' autofocus>"
        "<label for='np2'>Ulangi password baru</label>"
        "<input id='np2' type='password' name='password2' "
        "autocomplete='new-password'>"
        "<p class='bantuan'>Password minimal {min_pw} karakter.</p>"
        "<button type='submit'>Simpan password baru</button>"
        "</form>".format(token=esc(token), min_pw=PANJANG_PASSWORD_MIN),
        pesan, galat,
    )


def halaman_pesan_auth(judul, teks, tautan="/login",
                       tautan_teks="Kembali ke login", galat=False):
    """Halaman info satu paragraf: tautan terkirim, token kedaluwarsa, dsb."""
    kelas = "pesan galat" if galat else "pesan ok"
    return _kerangka_auth(
        "{} - Aplikasi Tabungan".format(judul),
        "<h1>{judul}</h1>"
        "<div class='{kelas}'>{teks}</div>"
        "<p class='bantuan tengah'><a href='{tautan}'>{tautan_teks}</a></p>".format(
            judul=esc(judul), kelas=kelas, teks=esc(teks),
            tautan=esc(tautan), tautan_teks=esc(tautan_teks),
        ),
    )
