import streamlit as st
import sqlite3
from datetime import datetime, timezone, timedelta
import pandas as pd
import hashlib
import os
import shutil
import base64
import calendar
import streamlit.components.v1 as components

try:
    from zoneinfo import ZoneInfo
    ZONA_MASA_MY = ZoneInfo("Asia/Kuala_Lumpur")
except Exception:
    ZONA_MASA_MY = timezone(timedelta(hours=8))

# Coding Versi 1.2 (Fail Penuh - Modul Imam/Bilal + Kalendar Hijrah)
# Tarikh: 03/12/2026

st.set_page_config(
    page_title="Sistem Kewangan Surau",
    page_icon="🕌",
    layout="wide",
    initial_sidebar_state="expanded"
)

UPLOAD_DIR_TUNTUTAN = "lampiran_tuntutan"
os.makedirs(UPLOAD_DIR_TUNTUTAN, exist_ok=True)

# =========================================================================
# 1. MASA TEMPATAN (UTC+8) & KALENDAR HIJRAH (MASIHI + HIJRAH)
# =========================================================================
def masa_sekarang():
    return datetime.now(ZONA_MASA_MY)

NAMA_BULAN_HIJRAH_MY = {
    1: "Muharam", 2: "Safar", 3: "Rabiulawal", 4: "Rabiulakhir",
    5: "Jamadilawal", 6: "Jamadilakhir", 7: "Rejab", 8: "Syaaban",
    9: "Ramadan", 10: "Syawal", 11: "Zulkaedah", 12: "Zulhijjah",
}

def tukar_masihi_ke_hijrah(tarikh_obj, anjakan_hari=0):
    if tarikh_obj is None:
        return None
    if isinstance(tarikh_obj, str):
        try:
            tarikh_obj = datetime.strptime(tarikh_obj.strip()[:10], "%Y-%m-%d").date()
        except Exception:
            return None
    elif isinstance(tarikh_obj, datetime):
        tarikh_obj = tarikh_obj.date()

    d_laras = tarikh_obj + timedelta(days=int(anjakan_hari or 0))
    try:
        from hijridate import Gregorian
        h = Gregorian(d_laras.year, d_laras.month, d_laras.day).to_hijri()
        return int(h.year), int(h.month), int(h.day), NAMA_BULAN_HIJRAH_MY.get(int(h.month), str(h.month))
    except Exception:
        jd = d_laras.toordinal() + 1721425
        l_val = jd - 1948440 + 10632
        n_val = (l_val - 1) // 10631
        l_val = l_val - 10631 * n_val + 354
        j_val = ((10985 - l_val) // 5316) * ((50 * l_val) // 17719) + (l_val // 5670) * ((43 * l_val) // 15238)
        l_val = l_val - ((30 - j_val) // 15) * ((17719 * j_val) // 50) - (j_val // 16) * ((15238 * j_val) // 43) + 29
        bh = int((24 * l_val) // 709)
        hh = int(l_val - ((709 * bh) // 24))
        th = int(30 * n_val + j_val - 30)
        return th, bh, hh, NAMA_BULAN_HIJRAH_MY.get(bh, str(bh))

def format_tarikh_dwikalendar(tarikh_obj, anjakan_hari=0):
    if not tarikh_obj:
        return "-"
    if isinstance(tarikh_obj, str):
        s_str = tarikh_obj.strip()[:10]
        try:
            d_obj = datetime.strptime(s_str, "%Y-%m-%d").date()
        except Exception:
            return tarikh_obj
    elif isinstance(tarikh_obj, datetime):
        d_obj = tarikh_obj.date()
        s_str = d_obj.strftime("%Y-%m-%d")
    else:
        d_obj = tarikh_obj
        s_str = d_obj.strftime("%Y-%m-%d")

    info_h = tukar_masihi_ke_hijrah(d_obj, anjakan_hari=anjakan_hari)
    if not info_h:
        return s_str
    th, _, hh, nama_bh = info_h
    return f"{s_str} ({hh:02d} {nama_bh} {th}H)"

def _senarai_tarikh_bulan(tahun_int, bulan_int):
    _, bil_hari = calendar.monthrange(int(tahun_int), int(bulan_int))
    return [f"{int(tahun_int):04d}-{int(bulan_int):02d}-{hari:02d}" for hari in range(1, bil_hari + 1)]

def hash_password(password):
    return hashlib.sha256(password.encode('utf-8')).hexdigest()

# =========================================================================
# 2. PANGKALAN DATA SQLITE & INISIALISASI
# =========================================================================
def get_db_connection():
    conn = sqlite3.connect('sistem_surau.db', timeout=30.0, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn

def init_db_imam_bilal():
    conn = get_db_connection()
    c = conn.cursor()

    c.execute("""CREATE TABLE IF NOT EXISTS waktu_solat_tetapan (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kod_waktu TEXT UNIQUE NOT NULL,
        nama_waktu TEXT NOT NULL,
        kadar_lalai_rm REAL NOT NULL DEFAULT 0.0,
        hanya_ramadhan INTEGER NOT NULL DEFAULT 0,
        urutan INTEGER NOT NULL DEFAULT 1,
        aktif INTEGER NOT NULL DEFAULT 1
    )""")

    default_waktu = [
        ("SUBUH", "Solat Subuh", 20.0, 0, 1, 1),
        ("ZOHOR", "Solat Zohor", 15.0, 0, 2, 1),
        ("ASAR", "Solat Asar", 15.0, 0, 3, 1),
        ("MAGHRIB", "Solat Maghrib", 20.0, 0, 4, 1),
        ("ISYAK", "Solat Isyak", 20.0, 0, 5, 1),
        ("JUMAAT", "Solat Jumaat", 50.0, 0, 6, 1),
        ("TARAWIH", "Solat Tarawih (Ramadhan)", 30.0, 1, 7, 1),
        ("BILAL_TARAWIH", "Tugas Bilal Tarawih (Ramadhan)", 20.0, 1, 8, 1),
    ]
    for kod, nama, kadar, ramadhan_flag, urt, akt in default_waktu:
        c.execute("""INSERT OR IGNORE INTO waktu_solat_tetapan
                     (kod_waktu, nama_waktu, kadar_lalai_rm, hanya_ramadhan, urutan, aktif)
                     VALUES (?, ?, ?, ?, ?, ?)""", (kod, nama, kadar, ramadhan_flag, urt, akt))

    c.execute("""CREATE TABLE IF NOT EXISTS imam_profil (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nama_imam TEXT NOT NULL,
        peranan_utama TEXT NOT NULL DEFAULT 'Imam',
        no_telefon TEXT,
        nama_bank TEXT,
        no_akaun_bank TEXT,
        catatan TEXT,
        aktif INTEGER NOT NULL DEFAULT 1,
        dicipta_pada TEXT
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS imam_penugasan_kadar (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        imam_id INTEGER NOT NULL,
        waktu_solat_id INTEGER NOT NULL,
        dibenarkan INTEGER NOT NULL DEFAULT 1,
        kadar_rm REAL NOT NULL DEFAULT 0.0,
        dikemaskini_pada TEXT,
        UNIQUE(imam_id, waktu_solat_id),
        FOREIGN KEY(imam_id) REFERENCES imam_profil(id),
        FOREIGN KEY(waktu_solat_id) REFERENCES waktu_solat_tetapan(id)
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS rekod_kehadiran_imam (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tahun INTEGER NOT NULL,
        bulan INTEGER NOT NULL,
        tarikh_solat TEXT NOT NULL,
        imam_id INTEGER NOT NULL,
        waktu_solat_id INTEGER NOT NULL,
        hadir INTEGER NOT NULL DEFAULT 0,
        kadar_digunakan REAL NOT NULL DEFAULT 0.0,
        jumlah_rm REAL NOT NULL DEFAULT 0.0,
        status_kiraan TEXT NOT NULL DEFAULT 'Draf',
        no_baucar_pv TEXT,
        dikemaskini_oleh TEXT,
        dikemaskini_pada TEXT,
        UNIQUE(tarikh_solat, imam_id, waktu_solat_id),
        FOREIGN KEY(imam_id) REFERENCES imam_profil(id),
        FOREIGN KEY(waktu_solat_id) REFERENCES waktu_solat_tetapan(id)
    )""")

    conn.commit()
    conn.close()

def sync_penugasan_imam(conn, imam_id):
    c = conn.cursor()
    c.execute("SELECT id, kadar_lalai_rm FROM waktu_solat_tetapan")
    senarai_waktu = c.fetchall()
    kini = masa_sekarang().strftime("%Y-%m-%d %H:%M:%S")
    for ws_id, kadar_lalai in senarai_waktu:
        c.execute("""INSERT OR IGNORE INTO imam_penugasan_kadar
                     (imam_id, waktu_solat_id, dibenarkan, kadar_rm, dikemaskini_pada)
                     VALUES (?, ?, 0, ?, ?)""", (imam_id, ws_id, float(kadar_lalai or 0.0), kini))
    conn.commit()

def init_db():
    conn = get_db_connection()
    c = conn.cursor()

    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        nama_penuh TEXT NOT NULL,
        no_telefon TEXT,
        peranan TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Aktif'
    )""")

    c.execute("PRAGMA table_info(users)")
    cols = [col[1] for col in c.fetchall()]
    if 'no_telefon' not in cols:
        c.execute("ALTER TABLE users ADD COLUMN no_telefon TEXT")
    if 'status' not in cols:
        c.execute("ALTER TABLE users ADD COLUMN status TEXT NOT NULL DEFAULT 'Aktif'")
        c.execute("UPDATE users SET status = 'Aktif' WHERE status IS NULL OR TRIM(status) = ''")

    c.execute("""CREATE TABLE IF NOT EXISTS jawatan (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nama_jawatan TEXT UNIQUE NOT NULL,
        boleh_ubah_data INTEGER NOT NULL DEFAULT 0,
        keterangan TEXT
    )""")

    default_roles = [
        ('Admin', 1, 'Akses Penuh Sistem, Pengurusan Pengguna, Jawatan & Database'),
        ('Pengerusi', 0, 'Pengesahan Baucar & Tuntutan, Kebenaran Pindaan & Semakan Penyata'),
        ('Timbalan Pengerusi', 0, 'Pengesahan Baucar & Tuntutan, Kebenaran Pindaan & Semakan Penyata'),
        ('Auditor1', 1, 'Mengaudit Urusniaga Kewangan, Semakan Dana Tuntutan & Baucar Bayaran'),
        ('Bendahari', 1, 'Perekodan Urusniaga Kewangan, Semakan Dana Tuntutan & Baucar Bayaran'),
        ('Timbalan Bendahari', 1, 'Perekodan Urusniaga Kewangan, Semakan Dana Tuntutan & Baucar Bayaran'),
        ('AJK', 0, 'Paparan Sahaja & Permohonan Tuntutan Perbelanjaan')
    ]
    for r_name, r_mod, r_desc in default_roles:
        c.execute("INSERT OR IGNORE INTO jawatan (nama_jawatan, boleh_ubah_data, keterangan) VALUES (?, ?, ?)",
                  (r_name, r_mod, r_desc))

    default_users = [
        ('admin', 'admin123', 'Pentadbir Sistem Utama', 'XXX-XXX XXXX', 'Admin', 'Aktif'),
        ('pengerusi', 'pengerusi123', 'Encik Izzad', 'XXX-XXX XXXX', 'Pengerusi', 'Aktif'),
        ('timbalan', 'timbalan123', 'Encik Hafifi Halin', 'XXX-XXX XXXX', 'Timbalan Pengerusi', 'Aktif'),
        ('auditor1', 'audit1123', 'Encik Yasser Rashid', 'XXX-XXX XXXX', 'Auditor', 'Aktif'),
        ('auditor2', 'audit1123', 'Encik Faiz', 'XXX-XXX XXXX', 'Auditor', 'Aktif'),
        ('bendahari', 'benda123', 'Encik Taufiq', 'XXX-XXX XXXX', 'Bendahari', 'Aktif'),
        ('ajk1', 'ajk123', '', 'XXX-XXX XXXX', 'AJK', 'Tidak Aktif')
    ]
    for u_name, u_pass, u_full, u_tel, u_role, u_stat in default_users:
        c.execute("SELECT id FROM users WHERE LOWER(TRIM(username)) = LOWER(?)", (u_name.strip(),))
        if not c.fetchone():
            c.execute(
                """INSERT OR IGNORE INTO users
                   (username, password_hash, nama_penuh, no_telefon, peranan, status)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (u_name.strip(), hash_password(u_pass), u_full, u_tel, u_role, u_stat)
            )
    conn.commit()

    c.execute("""CREATE TABLE IF NOT EXISTS tetapan (
        id INTEGER PRIMARY KEY,
        nama_surau TEXT NOT NULL,
        alamat_surau TEXT,
        bg_image_path TEXT
    )""")
    c.execute("PRAGMA table_info(tetapan)")
    t_cols = [col[1] for col in c.fetchall()]
    if 'bg_image_path' not in t_cols:
        c.execute("ALTER TABLE tetapan ADD COLUMN bg_image_path TEXT")

    c.execute("SELECT * FROM tetapan WHERE id = 1")
    if not c.fetchone():
        c.execute("INSERT INTO tetapan (id, nama_surau, alamat_surau) VALUES (1, 'Surau An Najdah', 'Komuniti Perumahan')")

    c.execute("""CREATE TABLE IF NOT EXISTS tahun_kewangan (
        tahun TEXT PRIMARY KEY,
        status TEXT NOT NULL DEFAULT 'Buka',
        ditutup_oleh TEXT,
        ditutup_pada TEXT
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS kategori (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        jenis TEXT NOT NULL,
        nama TEXT NOT NULL UNIQUE
    )""")
    c.execute("SELECT COUNT(*) FROM kategori")
    if c.fetchone()[0] == 0:
        default_incomes = [
            "Kutipan Solat Jumaat", "Tabung Harian / Sedekah", "Sumbangan Khas Penduduk",
            "Sumbangan Syarikat / Korporat", "Tajaan Majlis & Jamuan", "Sewa Fasiliti Surau", "Lain-lain Penerimaan"
        ]
        default_expenses = [
            "Bil Elektrik & Air", "Bil Internet / Telekomunikasi", "Saguhati Imam / Bilal / Siak",
            "Saguhati Penceramah (Kuliah)", "Penyelenggaraan & Pembaikan", "Program / Jamuan / Aktiviti",
            "Pembelian Barang Keperluan", "Kebersihan & Pelupusan Sampah", "Lain-lain Perbelanjaan"
        ]
        for inc in default_incomes:
            c.execute("INSERT INTO kategori (jenis, nama) VALUES ('Penerimaan (Masuk)', ?)", (inc,))
        for exp in default_expenses:
            c.execute("INSERT INTO kategori (jenis, nama) VALUES ('Perbelanjaan (Keluar)', ?)", (exp,))

    c.execute("""CREATE TABLE IF NOT EXISTS urusniaga (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tarikh TEXT NOT NULL,
        bulan_tahun TEXT NOT NULL,
        jenis TEXT NOT NULL,
        kategori TEXT NOT NULL,
        butiran TEXT NOT NULL,
        amaun REAL NOT NULL,
        no_baucar TEXT,
        dicipta_oleh TEXT NOT NULL,
        dicipta_pada TEXT NOT NULL,
        dikemaskini_oleh TEXT,
        dikemaskini_pada TEXT,
        nota_kemaskini_admin TEXT
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS payment_vouchers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        no_baucar TEXT UNIQUE NOT NULL,
        tarikh_baucar TEXT NOT NULL,
        nama_penerima TEXT NOT NULL,
        no_rujukan TEXT,
        kategori TEXT NOT NULL,
        butiran TEXT NOT NULL,
        amaun REAL NOT NULL,
        kaedah_bayaran TEXT NOT NULL DEFAULT 'Tunai',
        status TEXT NOT NULL DEFAULT 'Menunggu Kelulusan',
        dicipta_oleh TEXT NOT NULL,
        dicipta_pada TEXT NOT NULL,
        disahkan_oleh TEXT,
        jawatan_pengesah TEXT,
        disahkan_pada TEXT,
        catatan_pengesah TEXT,
        sebab_mohon_edit TEXT,
        dimohon_edit_oleh TEXT,
        dimohon_edit_pada TEXT,
        kebenaran_edit_oleh TEXT,
        kebenaran_edit_pada TEXT,
        dikemaskini_oleh TEXT,
        dikemaskini_pada TEXT,
        urusniaga_id INTEGER
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS tuntutan (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        no_tuntutan TEXT UNIQUE NOT NULL,
        tarikh_tuntutan TEXT NOT NULL,
        tarikh_resit TEXT NOT NULL,
        nama_penuntut TEXT NOT NULL,
        username_penuntut TEXT NOT NULL,
        no_resit_kedai TEXT,
        kategori TEXT NOT NULL,
        butiran TEXT NOT NULL,
        amaun REAL NOT NULL,
        kaedah_bayaran_balik TEXT NOT NULL DEFAULT 'Tunai',
        maklumat_akaun_bank TEXT,
        lampiran_path TEXT,
        status TEXT NOT NULL DEFAULT 'Menunggu Semakan Bendahari',
        dicipta_oleh TEXT NOT NULL,
        dicipta_pada TEXT NOT NULL,
        disemak_oleh TEXT,
        disemak_pada TEXT,
        status_dana TEXT,
        catatan_bendahari TEXT,
        disahkan_oleh TEXT,
        jawatan_pengesah TEXT,
        disahkan_pada TEXT,
        catatan_pengesah TEXT,
        sebab_mohon_edit TEXT,
        dimohon_edit_oleh TEXT,
        dimohon_edit_pada TEXT,
        kebenaran_edit_oleh TEXT,
        kebenaran_edit_pada TEXT,
        dikemaskini_oleh TEXT,
        dikemaskini_pada TEXT,
        no_baucar_pv TEXT,
        urusniaga_id INTEGER
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tarikh_masa TEXT NOT NULL,
        pengguna TEXT NOT NULL,
        tindakan TEXT NOT NULL,
        butiran TEXT NOT NULL
    )""")

    conn.commit()
    conn.close()

def log_audit(pengguna, tindakan, butiran):
    conn = get_db_connection()
    c = conn.cursor()
    kini = masa_sekarang().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("INSERT INTO audit_log (tarikh_masa, pengguna, tindakan, butiran) VALUES (?, ?, ?, ?)",
              (kini, pengguna, tindakan, butiran))
    conn.commit()
    conn.close()

def check_boleh_ubah_data(peranan):
    if peranan == 'Admin':
        return True
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT boleh_ubah_data FROM jawatan WHERE nama_jawatan = ?", (peranan,))
    row = c.fetchone()
    conn.close()
    return bool(row[0] == 1) if row is not None else (peranan in ['Admin', 'Bendahari'])

def check_boleh_semak_tuntutan(peranan):
    return peranan in ['Bendahari', 'Admin']

def check_boleh_sahkan_baucar(peranan):
    return peranan in ['Pengerusi', 'Timbalan Pengerusi']

def get_tahun_status(tahun):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT status FROM tahun_kewangan WHERE tahun = ?", (str(tahun),))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 'Buka'

def get_nama_surau():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT nama_surau FROM tetapan WHERE id = 1")
    row = c.fetchone()
    conn.close()
    return row[0] if row else "Surau An Najdah"

def get_maklumat_surau():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT nama_surau, alamat_surau FROM tetapan WHERE id = 1")
    row = c.fetchone()
    conn.close()
    return (row[0], row[1] or "") if row else ("Surau An Najdah", "")

def jana_no_baucar_seterusnya(tahun_str=None):
    if not tahun_str:
        tahun_str = masa_sekarang().strftime("%Y")
    conn = get_db_connection()
    c = conn.cursor()
    prefix = f"PV-{tahun_str}-"
    c.execute("SELECT no_baucar FROM payment_vouchers WHERE no_baucar LIKE ?", (f"{prefix}%",))
    rows = c.fetchall()
    conn.close()
    max_seq = 0
    for (nb,) in rows:
        try:
            seq = int(nb.replace(prefix, ""))
            if seq > max_seq:
                max_seq = seq
        except ValueError:
            pass
    return f"{prefix}{max_seq + 1:04d}"

def reset_database_kecuali_pengguna(jadual_pengguna="users"):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT nama_surau, alamat_surau FROM tetapan WHERE id = 1")
    row_tetapan = c.fetchone()
    nama_surau_asal = row_tetapan[0] if row_tetapan and row_tetapan[0] else "Surau An Najdah"
    alamat_surau_asal = row_tetapan[1] if row_tetapan and row_tetapan[1] else ""

    c.execute("SELECT name FROM sqlite_master WHERE type='table';")
    semua_jadual = [row[0] for row in c.fetchall()]
    for jadual in semua_jadual:
        if jadual not in (jadual_pengguna, "sqlite_sequence"):
            c.execute(f"DELETE FROM {jadual};")
            if "sqlite_sequence" in semua_jadual:
                c.execute("DELETE FROM sqlite_sequence WHERE name = ?;", (jadual,))
    conn.commit()
    conn.close()

    init_db()
    init_db_imam_bilal()

    conn = get_db_connection()
    c = conn.cursor()
    c.execute("UPDATE tetapan SET nama_surau = ?, alamat_surau = ? WHERE id = 1", (nama_surau_asal, alamat_surau_asal))
    conn.commit()
    conn.close()

    if os.path.isdir(UPLOAD_DIR_TUNTUTAN):
        for nama_fail in os.listdir(UPLOAD_DIR_TUNTUTAN):
            laluan_fail = os.path.join(UPLOAD_DIR_TUNTUTAN, nama_fail)
            if os.path.isfile(laluan_fail):
                os.remove(laluan_fail)

init_db()
init_db_imam_bilal()

if 'logged_in' not in st.session_state:
    st.session_state['logged_in'] = False
if 'user_info' not in st.session_state:
    st.session_state['user_info'] = None

# =========================================================================
# 3. CETAKAN HTML (DWIKALENDAR MASIHI + HIJRAH) & PV INDIVIDU IMAM/BILAL
# =========================================================================
def show_printable_html(html_content, file_name="dokumen.html", button_label="🖨️ Cetak / Muat Turun Dokumen"):
    b64 = base64.b64encode(html_content.encode('utf-8')).decode('utf-8')
    href = f'''<a href="data:text/html;base64,{b64}" target="_blank" download="{file_name}" style="text-decoration: none;">
        <button style="background-color: #1E4C2B; color: white; border: none; padding: 10px 20px; font-size: 14px; font-weight: bold; border-radius: 5px; cursor: pointer; margin-bottom: 12px;">
            {button_label}
        </button>
    </a>'''
    st.markdown(href, unsafe_allow_html=True)
    with st.expander("👁️ Pratonton Dokumen (Skrin)", expanded=True):
        components.html(html_content, height=620, scrolling=True)

def build_slip_elaun_html(nama_imam, peranan_utama, tempoh_label, pecahan_list, jumlah_besar_rm, nama_surau, alamat_surau="", no_pv_list=None):
    rows_html = ""
    for item in pecahan_list:
        rows_html += (
            f"<tr><td>{item['Waktu Solat / Tugas']}</td>"
            f"<td style='text-align:center;'>{item['Bil. Hadir']}</td>"
            f"<td style='text-align:right;'>RM {item['Kadar Semasa (RM)']:,.2f}</td>"
            f"<td style='text-align:right;'>RM {item['Jumlah Elaun (RM)']:,.2f}</td></tr>"
        )
    cap_masa_slip = f"{format_tarikh_dwikalendar(masa_sekarang())} {masa_sekarang().strftime('%H:%M')}"
    pv_text = ", ".join(sorted(set(no_pv_list))) if no_pv_list else "Belum Dijana PV"
    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Slip Elaun {nama_imam} - {tempoh_label}</title>
    <style>
        body {{ font-family: 'Segoe UI', Arial, sans-serif; padding: 25px; background: #fff; color: #222; }}
        .box {{ max-width: 780px; margin: 0 auto; border: 2px solid #1E4C2B; padding: 28px; }}
        .header {{ text-align: center; border-bottom: 3px double #1E4C2B; padding-bottom: 12px; margin-bottom: 18px; }}
        .header h1 {{ margin: 0; font-size: 22px; color: #1E4C2B; text-transform: uppercase; }}
        table {{ width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 13.5px; }}
        th, td {{ border: 1px solid #ccc; padding: 8px 10px; }}
        th {{ background: #1E4C2B; color: #fff; text-align: left; }}
        .total-box {{ background: #f0f7f2; border: 1.5px solid #1E4C2B; padding: 12px 16px; font-size: 18px; font-weight: bold; color: #1E4C2B; }}
        @media print {{ .btn {{ display: none; }} body {{ padding: 0; }} }}
    </style>
</head>
<body>
    <button class="btn" onclick="window.print()" style="background:#1E4C2B;color:#fff;padding:9px 16px;border:none;cursor:pointer;border-radius:4px;margin-bottom:14px;font-weight:bold;">🖨️ Cetak / Simpan PDF</button>
    <div class="box">
        <div class="header">
            <h1>{nama_surau}</h1>
            {f"<p style='margin:4px 0;font-size:12.5px;color:#555;'>{alamat_surau}</p>" if alamat_surau else ""}
            <h3 style="margin:6px 0 0 0;">PENYATA / SLIP KIRAAN ELAUN BULANAN ({peranan_utama.upper()})</h3>
        </div>
        <p><strong>Nama:</strong> {nama_imam} &nbsp;|&nbsp; <strong>Peranan:</strong> {peranan_utama} &nbsp;|&nbsp; <strong>Bulan:</strong> {tempoh_label}</p>
        <p><strong>Rujukan Baucar (PV):</strong> {pv_text}</p>
        <table>
            <tr><th>Waktu Solat / Tugasan</th><th style="text-align:center;">Bil. Hadir</th><th style="text-align:right;">Kadar (RM)</th><th style="text-align:right;">Jumlah (RM)</th></tr>
            {rows_html if rows_html else "<tr><td colspan='4'>Tiada kehadiran direkodkan.</td></tr>"}
        </table>
        <div class="total-box">JUMLAH ELAUN BULANAN: RM {jumlah_besar_rm:,.2f}</div>
        <div style="margin-top:20px;font-size:11.5px;color:#666;">Tarikh Cetakan: {cap_masa_slip}</div>
    </div>
</body>
</html>"""

def jana_pv_individu_imam_bilal(conn, tahun_int, bulan_int, imam_id, pengguna_nama):
    c = conn.cursor()
    if get_tahun_status(str(tahun_int)) == "Tutup":
        return False, f"Tahun kewangan {tahun_int} telah DITUTUP. Baucar PV tidak dapat dijana.", None

    c.execute("SELECT nama_imam, peranan_utama, nama_bank, no_akaun_bank FROM imam_profil WHERE id = ?", (int(imam_id),))
    prof = c.fetchone()
    if not prof:
        return False, "Profil Imam / Bilal tidak dijumpai.", None

    nama_imam, peranan_utama, nama_bank, no_akaun_bank = prof

    c.execute("""SELECT r.id, w.nama_waktu, r.hadir, r.kadar_digunakan, r.jumlah_rm
               FROM rekod_kehadiran_imam r
               JOIN waktu_solat_tetapan w ON r.waktu_solat_id = w.id
               WHERE r.tahun = ? AND r.bulan = ? AND r.imam_id = ?
                 AND COALESCE(r.hadir, 0) = 1
                 AND COALESCE(r.status_kiraan, 'Draf') != 'Dijana PV'
                 AND (r.no_baucar_pv IS NULL OR TRIM(r.no_baucar_pv) = '')
               ORDER BY w.urutan ASC, r.tarikh_solat ASC""", (int(tahun_int), int(bulan_int), int(imam_id)))
    baris_hadir = c.fetchall()
    if not baris_hadir:
        return False, f"Tiada rekod kehadiran baharu (belum dijana PV) bagi {nama_imam} pada {int(tahun_int):04d}-{int(bulan_int):02d}.", None

    jumlah_pv = 0.0
    kiraan_waktu = {}
    id_baris_list = []

    for r_id, nama_ws, hdr, kdr_dig, jml_rm in baris_hadir:
        id_baris_list.append(int(r_id))
        amt_baris = float(jml_rm if jml_rm is not None else (float(kdr_dig or 0.0) if int(hdr or 0) == 1 else 0.0))
        jumlah_pv += amt_baris
        kiraan_waktu[nama_ws] = kiraan_waktu.get(nama_ws, 0) + 1

    jumlah_pv = round(jumlah_pv, 2)
    if jumlah_pv <= 0:
        return False, f"Jumlah elaun bagi {nama_imam} adalah RM 0.00.", None

    pecahan_teks = ", ".join([f"{ws}: {bil}x" for ws, bil in kiraan_waktu.items()])
    tempoh_label = f"{int(tahun_int):04d}-{int(bulan_int):02d}"
    info_bank = f" | Akaun: {nama_bank or '-'} {no_akaun_bank or ''}".strip()
    butiran_pv = f"Elaun {peranan_utama} ({tempoh_label}) - {pecahan_teks}{info_bank}"
    no_rujukan_pv = f"ELAUN-{tempoh_label}-IM{int(imam_id):03d}"

    tarikh_baucar_str = masa_sekarang().strftime("%Y-%m-%d")
    kini_str = masa_sekarang().strftime("%Y-%m-%d %H:%M:%S")
    thn_baucar = masa_sekarang().strftime("%Y")
    no_pv_baru = jana_no_baucar_seterusnya(thn_baucar)

    inserted_pv = False
    for _ in range(5):
        try:
            c.execute("""INSERT INTO payment_vouchers
                       (no_baucar, tarikh_baucar, nama_penerima, no_rujukan, kategori,
                        butiran, amaun, kaedah_bayaran, status, dicipta_oleh, dicipta_pada)
                       VALUES (?, ?, ?, ?, 'Saguhati Imam / Bilal / Siak', ?, ?, 'Pindahan Bank (Online)', 'Menunggu Kelulusan', ?, ?)""",
                      (no_pv_baru, tarikh_baucar_str, nama_imam.strip(), no_rujukan_pv,
                       butiran_pv, jumlah_pv, pengguna_nama, kini_str))
            inserted_pv = True
            break
        except sqlite3.IntegrityError:
            prefix = f"PV-{thn_baucar}-"
            try:
                seq_next = int(no_pv_baru.replace(prefix, "")) + 1
            except ValueError:
                seq_next = 1
            no_pv_baru = f"{prefix}{seq_next:04d}"

    if not inserted_pv:
        return False, "Gagal menjana nombor siri Baucar Bayaran (PV) unik.", None

    placeholders = ",".join(["?"] * len(id_baris_list))
    c.execute(f"""UPDATE rekod_kehadiran_imam
                SET status_kiraan = 'Dijana PV',
                    no_baucar_pv = ?,
                    dikemaskini_oleh = ?,
                    dikemaskini_pada = ?
                WHERE id IN ({placeholders})""", [no_pv_baru, pengguna_nama, kini_str] + id_baris_list)
    conn.commit()

    log_audit(pengguna_nama, "JANA PV ELAUN IMAM/BILAL", f"{no_pv_baru} | {nama_imam} ({tempoh_label}) | RM{jumlah_pv:,.2f} | {pecahan_teks}")
    return True, f"✅ Baucar Bayaran individu **{no_pv_baru}** (RM {jumlah_pv:,.2f}) berjaya dijana untuk **{nama_imam}**!", no_pv_baru

# =========================================================================
# 4. UI MODUL KIRAAN ELAUN IMAM & BILAL
# =========================================================================
def paparan_modul_elaun_imam_bilal(user, nama_surau, alamat_surau):
    st.subheader("🕌 Kiraan Elaun Imam & Bilal (Matriks Bulanan)")
    st.caption("Urus profil Imam & Bilal, tanda *tick/untick* waktu solat, tetapkan kadar dinamik, aktifkan **Mod Ramadan**, dan jana PV individu.")

    conn = get_db_connection()
    try:
        init_db_imam_bilal()
        c = conn.cursor()

        tab_matriks, tab_kadar, tab_tetapan = st.tabs([
            "🗓️ Matriks Kehadiran Bulanan",
            "💰 Profil Imam/Bilal, Tick Waktu & Kadar Dinamik",
            "⚙️ Tetapan Waktu Solat & Mod Ramadan"
        ])

        with tab_matriks:
            df_imam_aktif = pd.read_sql_query(
                "SELECT id, nama_imam, peranan_utama FROM imam_profil WHERE aktif = 1 ORDER BY id ASC", conn
            )
            if df_imam_aktif.empty:
                st.warning("Belum ada profil Imam atau Bilal yang aktif. Sila tambah di tab **💰 Profil Imam/Bilal, Tick Waktu & Kadar Dinamik**.")
            else:
                kini_my = masa_sekarang()
                pil_c1, pil_c2, pil_c3, pil_c4 = st.columns([1, 1.2, 2.2, 1.6])
                tahun_pil = pil_c1.selectbox("Tahun", [kini_my.year - 1, kini_my.year, kini_my.year + 1], index=1, key="matriks_tahun_sel")
                nama_bulan_my = {
                    1: "01 - Januari", 2: "02 - Februari", 3: "03 - Mac", 4: "04 - April",
                    5: "05 - Mei", 6: "06 - Jun", 7: "07 - Julai", 8: "08 - Ogos",
                    9: "09 - September", 10: "10 - Oktober", 11: "11 - November", 12: "12 - Disember"
                }
                bulan_pil = pil_c2.selectbox("Bulan", list(nama_bulan_my.keys()), index=kini_my.month - 1,
                                            format_func=lambda b: nama_bulan_my[b], key="matriks_bulan_sel")
                imam_map = {f"{r['nama_imam']} ({r['peranan_utama']})": (int(r["id"]), r["nama_imam"], r["peranan_utama"])
                            for _, r in df_imam_aktif.iterrows()}
                imam_lbl = pil_c3.selectbox("Pilih Imam / Bilal", list(imam_map.keys()), key="matriks_imam_sel")
                imam_id_pil, nama_imam_pil, peranan_imam_pil = imam_map[imam_lbl]

                info_h_awal = tukar_masihi_ke_hijrah(f"{int(tahun_pil):04d}-{int(bulan_pil):02d}-01")
                ramadhan_auto = bool(info_h_awal and info_h_awal[1] == 9)
                mod_ramadhan = pil_c4.checkbox("🌙 Mod Ramadan (Solat Tarawih)", value=ramadhan_auto,
                                               key=f"chk_ramadhan_{tahun_pil}_{bulan_pil}_{imam_id_pil}")

                sync_penugasan_imam(conn, imam_id_pil)
                sql_ws = """SELECT w.id, w.nama_waktu, w.hanya_ramadhan, k.kadar_rm
                            FROM imam_penugasan_kadar k
                            JOIN waktu_solat_tetapan w ON k.waktu_solat_id = w.id
                            WHERE k.imam_id = ? AND k.dibenarkan = 1 AND w.aktif = 1"""
                params_ws = [imam_id_pil]
                if not mod_ramadhan:
                    sql_ws += " AND COALESCE(w.hanya_ramadhan, 0) = 0"
                sql_ws += " ORDER BY w.urutan ASC, w.id ASC"
                df_ws_aktif = pd.read_sql_query(sql_ws, conn, params=params_ws)

                if df_ws_aktif.empty:
                    st.info("Tiada waktu solat yang di-tick untuk profil ini" + (" (cuba aktifkan Mod Ramadan)." if not mod_ramadhan else "."))
                else:
                    senarai_hari = _senarai_tarikh_bulan(tahun_pil, bulan_pil)
                    c.execute("""SELECT tarikh_solat, waktu_solat_id, hadir, status_kiraan, no_baucar_pv
                               FROM rekod_kehadiran_imam
                               WHERE tahun = ? AND bulan = ? AND imam_id = ?""",
                              (int(tahun_pil), int(bulan_pil), imam_id_pil))
                    rekod_db = {}
                    status_bulan = "Draf"
                    pv_terikat_list = []
                    for dt_s, ws_s, hdr_s, st_s, pv_s in c.fetchall():
                        rekod_db[(dt_s, int(ws_s))] = int(hdr_s or 0) == 1
                        if pv_s:
                            pv_terikat_list.append(pv_s)
                        if st_s == "Dijana PV":
                            status_bulan = "Dijana PV"

                    pv_terikat_str = ", ".join(sorted(set(pv_terikat_list)))
                    st.markdown(f"**Tempoh:** `{format_tarikh_dwikalendar(senarai_hari[0])}` hingga `{format_tarikh_dwikalendar(senarai_hari[-1])}` | **Status:** `{status_bulan}`" + (f" (`{pv_terikat_str}`)" if pv_terikat_str else ""))

                    rows_matriks = []
                    for dt_str in senarai_hari:
                        d_obj = datetime.strptime(dt_str, "%Y-%m-%d").date()
                        hari_my = ["Isn", "Sel", "Rab", "Kha", "Jum", "Sab", "Aha"][d_obj.weekday()]
                        dwi_txt = format_tarikh_dwikalendar(dt_str)
                        hijrah_part = dwi_txt.split("(", 1)[-1].rstrip(")") if "(" in dwi_txt else "-"
                        row_dict = {"Tarikh": dt_str, "Hari": hari_my, "Hijrah": hijrah_part}
                        for _, w_row in df_ws_aktif.iterrows():
                            col_lbl = f"{w_row['nama_waktu']} (RM{float(w_row['kadar_rm']):.0f})"
                            row_dict[col_lbl] = bool(rekod_db.get((dt_str, int(w_row["id"])), False))
                        rows_matriks.append(row_dict)

                    kol_waktu_labels = [f"{w_row['nama_waktu']} (RM{float(w_row['kadar_rm']):.0f})" for _, w_row in df_ws_aktif.iterrows()]
                    dikunci = (status_bulan == "Dijana PV") and (not user.get("is_admin", False))

                    edited_df = st.data_editor(
                        pd.DataFrame(rows_matriks),
                        use_container_width=True, hide_index=True, height=400,
                        disabled=["Tarikh", "Hari", "Hijrah"] + (kol_waktu_labels if dikunci else []),
                        column_config={col_lbl: st.column_config.CheckboxColumn(col_lbl, default=False) for col_lbl in kol_waktu_labels},
                        key=f"editor_matriks_{tahun_pil}_{bulan_pil}_{imam_id_pil}_{int(mod_ramadhan)}_{status_bulan}"
                    )

                    jumlah_besar_rm = 0.0
                    pecahan_ringkasan = []
                    for _, w_row in df_ws_aktif.iterrows():
                        col_lbl = f"{w_row['nama_waktu']} (RM{float(w_row['kadar_rm']):.0f})"
                        bil_hadir = int(edited_df[col_lbl].fillna(False).astype(bool).sum())
                        kdr_val = float(w_row["kadar_rm"] or 0.0)
                        sub_rm = bil_hadir * kdr_val
                        jumlah_besar_rm += sub_rm
                        pecahan_ringkasan.append({
                            "Waktu Solat / Tugas": w_row["nama_waktu"],
                            "Bil. Hadir": bil_hadir,
                            "Kadar Semasa (RM)": kdr_val,
                            "Jumlah Elaun (RM)": sub_rm
                        })

                    st.dataframe(pd.DataFrame(pecahan_ringkasan).style.format({"Kadar Semasa (RM)": "RM {:,.2f}", "Jumlah Elaun (RM)": "RM {:,.2f}"}),
                                 use_container_width=True, hide_index=True)
                    st.metric("💵 Jumlah Elaun Bulanan", f"RM {jumlah_besar_rm:,.2f}")

                    if user.get("can_modify", False) or user.get("is_admin", False):
                        if st.button("💾 Simpan Matriks Kehadiran", type="primary", use_container_width=True,
                                     key=f"btn_simpan_matriks_{tahun_pil}_{bulan_pil}_{imam_id_pil}"):
                            kini_str = masa_sekarang().strftime("%Y-%m-%d %H:%M:%S")
                            for _, m_row in edited_df.iterrows():
                                dt_str = str(m_row["Tarikh"])
                                for _, w_row in df_ws_aktif.iterrows():
                                    ws_id = int(w_row["id"])
                                    col_lbl = f"{w_row['nama_waktu']} (RM{float(w_row['kadar_rm']):.0f})"
                                    is_hadir = 1 if bool(m_row[col_lbl]) else 0
                                    kdr_pakai = float(w_row["kadar_rm"] or 0.0)
                                    c.execute("""INSERT INTO rekod_kehadiran_imam
                                               (tahun, bulan, tarikh_solat, imam_id, waktu_solat_id, hadir,
                                                kadar_digunakan, jumlah_rm, status_kiraan, dikemaskini_oleh, dikemaskini_pada)
                                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Draf', ?, ?)
                                               ON CONFLICT(tarikh_solat, imam_id, waktu_solat_id) DO UPDATE SET
                                                   hadir = excluded.hadir,
                                                   kadar_digunakan = excluded.kadar_digunakan,
                                                   jumlah_rm = excluded.jumlah_rm,
                                                   status_kiraan = CASE WHEN rekod_kehadiran_imam.status_kiraan = 'Dijana PV' THEN 'Dijana PV' ELSE 'Draf' END,
                                                   dikemaskini_oleh = excluded.dikemaskini_oleh,
                                                   dikemaskini_pada = excluded.dikemaskini_pada""",
                                              (int(tahun_pil), int(bulan_pil), dt_str, imam_id_pil, ws_id,
                                               is_hadir, kdr_pakai, round(is_hadir * kdr_pakai, 2), user["nama_penuh"], kini_str))
                            conn.commit()
                            log_audit(user["nama_penuh"], "SIMPAN MATRIKS ELAUN IMAM/BILAL", f"{imam_lbl} | {int(tahun_pil):04d}-{int(bulan_pil):02d} | RM{jumlah_besar_rm:,.2f}")
                            st.success("✅ Matriks kehadiran berjaya disimpan!")
                            st.rerun()

                    c.execute("""SELECT COALESCE(SUM(jumlah_rm), 0.0), COUNT(*)
                               FROM rekod_kehadiran_imam
                               WHERE tahun = ? AND bulan = ? AND imam_id = ?
                                 AND COALESCE(hadir, 0) = 1
                                 AND COALESCE(status_kiraan, 'Draf') != 'Dijana PV'
                                 AND (no_baucar_pv IS NULL OR TRIM(no_baucar_pv) = '')""",
                              (int(tahun_pil), int(bulan_pil), imam_id_pil))
                    sedia_amaun, sedia_bil = c.fetchone()
                    sedia_amaun, sedia_bil = float(sedia_amaun or 0.0), int(sedia_bil or 0)

                    st.divider()
                    st.caption(f"Rekod Tersimpan Sedia Dijana PV: **{sedia_bil} sesi (RM {sedia_amaun:,.2f})**")
                    c_pv1, c_pv2 = st.columns([1.4, 1.2])
                    if (user.get("can_modify", False) or user.get("is_admin", False)) and c_pv1.button(
                        f"🧾 Jana PV Individu untuk {nama_imam_pil}", type="primary",
                        disabled=(sedia_bil <= 0 or sedia_amaun <= 0), use_container_width=True,
                        key=f"btn_jana_pv_imam_{tahun_pil}_{bulan_pil}_{imam_id_pil}"
                    ):
                        ok_pv, msg_pv, _ = jana_pv_individu_imam_bilal(conn, int(tahun_pil), int(bulan_pil), imam_id_pil, user["nama_penuh"])
                        (st.success if ok_pv else st.warning)(msg_pv)
                        if ok_pv:
                            st.rerun()

                    if c_pv2.checkbox("🖨️ Cetak Slip Elaun", key=f"chk_slip_imam_{tahun_pil}_{bulan_pil}_{imam_id_pil}"):
                        tempoh_str = f"{int(tahun_pil):04d}-{int(bulan_pil):02d}"
                        show_printable_html(
                            build_slip_elaun_html(nama_imam_pil, peranan_imam_pil, tempoh_str, pecahan_ringkasan, jumlah_besar_rm, nama_surau, alamat_surau, pv_terikat_list),
                            f"Slip_Elaun_{nama_imam_pil}_{tempoh_str}.html", "🖨️ Muat Turun / Cetak Slip"
                        )

        with tab_kadar:
            with st.form("form_tambah_imam_bilal", clear_on_submit=True):
                pi1, pi2, pi3 = st.columns(3)
                nama_imam_baru = pi1.text_input("Nama Penuh Imam / Bilal *")
                peranan_baru = pi2.selectbox("Peranan Utama", ["Imam", "Bilal", "Imam & Bilal"])
                tel_imam_baru = pi3.text_input("No. Telefon")
                pi4, pi5, pi6 = st.columns(3)
                bank_imam_baru = pi4.text_input("Nama Bank")
                akaun_imam_baru = pi5.text_input("No. Akaun Bank")
                catatan_imam_baru = pi6.text_input("Catatan Tugas")
                if st.form_submit_button("💾 Daftar Profil", type="primary") and nama_imam_baru.strip():
                    c.execute("""INSERT INTO imam_profil (nama_imam, peranan_utama, no_telefon, nama_bank, no_akaun_bank, catatan, aktif, dicipta_pada)
                               VALUES (?, ?, ?, ?, ?, ?, 1, ?)""",
                              (nama_imam_baru.strip(), peranan_baru, tel_imam_baru.strip(), bank_imam_baru.strip(),
                               akaun_imam_baru.strip(), catatan_imam_baru.strip(), masa_sekarang().strftime("%Y-%m-%d %H:%M:%S")))
                    sync_penugasan_imam(conn, c.lastrowid)
                    conn.commit()
                    log_audit(user["nama_penuh"], "TAMBAH PROFIL IMAM/BILAL", f"{nama_imam_baru.strip()} ({peranan_baru})")
                    st.success("✅ Profil berjaya ditambah!")
                    st.rerun()

            df_semua_imam = pd.read_sql_query("SELECT id, nama_imam, peranan_utama, aktif FROM imam_profil ORDER BY id ASC", conn)
            if not df_semua_imam.empty:
                map_im = {f"#{r['id']} - {r['nama_imam']} [{r['peranan_utama']}]": int(r["id"]) for _, r in df_semua_imam.iterrows()}
                lbl_im_k = st.selectbox("Pilih Imam / Bilal:", list(map_im.keys()), key="sel_imam_kadar")
                id_im_k = map_im[lbl_im_k]
                sync_penugasan_imam(conn, id_im_k)

                df_k = pd.read_sql_query("""SELECT w.id AS waktu_solat_id, w.nama_waktu, w.hanya_ramadhan, k.dibenarkan, k.kadar_rm
                                          FROM waktu_solat_tetapan w
                                          LEFT JOIN imam_penugasan_kadar k ON k.waktu_solat_id = w.id AND k.imam_id = ?
                                          WHERE w.aktif = 1 ORDER BY w.urutan ASC, w.id ASC""", conn, params=(id_im_k,))
                df_k_edit = pd.DataFrame({
                    "waktu_solat_id": df_k["waktu_solat_id"].astype(int),
                    "Waktu Solat / Tugas": df_k["nama_waktu"],
                    "Mod": df_k["hanya_ramadhan"].apply(lambda x: "Ramadan Sahaja" if int(x or 0) == 1 else "Sepanjang Tahun"),
                    "Tick Bertugas": df_k["dibenarkan"].fillna(0).astype(int) == 1,
                    "Kadar Setiap Kali Hadir (RM)": df_k["kadar_rm"].fillna(0.0).astype(float)
                })
                hasil_k = st.data_editor(
                    df_k_edit, use_container_width=True, hide_index=True,
                    disabled=["waktu_solat_id", "Waktu Solat / Tugas", "Mod"],
                    column_config={
                        "waktu_solat_id": None,
                        "Tick Bertugas": st.column_config.CheckboxColumn("Tick Bertugas"),
                        "Kadar Setiap Kali Hadir (RM)": st.column_config.NumberColumn("Kadar Setiap Kali Hadir (RM)", min_value=0.0, step=5.0, format="%.2f")
                    },
                    key=f"editor_kadar_imam_{id_im_k}"
                )
                if st.button("💾 Simpan Tick & Kadar", type="primary", key=f"btn_save_kadar_{id_im_k}"):
                    kini_str = masa_sekarang().strftime("%Y-%m-%d %H:%M:%S")
                    for _, r_k in hasil_k.iterrows():
                        c.execute("""INSERT INTO imam_penugasan_kadar (imam_id, waktu_solat_id, dibenarkan, kadar_rm, dikemaskini_pada)
                                   VALUES (?, ?, ?, ?, ?)
                                   ON CONFLICT(imam_id, waktu_solat_id) DO UPDATE SET
                                       dibenarkan = excluded.dibenarkan, kadar_rm = excluded.kadar_rm, dikemaskini_pada = excluded.dikemaskini_pada""",
                                  (id_im_k, int(r_k["waktu_solat_id"]), 1 if bool(r_k["Tick Bertugas"]) else 0,
                                   float(r_k["Kadar Setiap Kali Hadir (RM)"] or 0.0), kini_str))
                    conn.commit()
                    log_audit(user["nama_penuh"], "KEMASKINI KADAR & WAKTU IMAM/BILAL", lbl_im_k)
                    st.success("✅ Tick waktu solat & kadar disimpan!")
                    st.rerun()

        with tab_tetapan:
            df_ws_all = pd.read_sql_query("SELECT id, kod_waktu, nama_waktu, kadar_lalai_rm, hanya_ramadhan, urutan, aktif FROM waktu_solat_tetapan ORDER BY urutan ASC, id ASC", conn)
            st.dataframe(df_ws_all.style.format({"kadar_lalai_rm": "RM {:,.2f}"}), use_container_width=True, hide_index=True)
            if user.get("is_admin", False):
                with st.form("form_tambah_waktu_solat", clear_on_submit=True):
                    ws1, ws2, ws3 = st.columns(3)
                    kod_ws = ws1.text_input("Kod Unik *").strip().upper()
                    nama_ws = ws2.text_input("Nama Waktu / Tugasan *").strip()
                    kadar_ws = ws3.number_input("Kadar Lalai (RM)", min_value=0.0, value=20.0, step=5.0, format="%.2f")
                    ws4, ws5 = st.columns(2)
                    ramadhan_ws = ws4.checkbox("Khusus Mod Ramadan")
                    urutan_ws = ws5.number_input("Susunan", min_value=1, value=10, step=1)
                    if st.form_submit_button("💾 Tambah Waktu Solat", type="primary") and kod_ws and nama_ws:
                        try:
                            c.execute("""INSERT INTO waktu_solat_tetapan (kod_waktu, nama_waktu, kadar_lalai_rm, hanya_ramadhan, urutan, aktif)
                                       VALUES (?, ?, ?, ?, ?, 1)""", (kod_ws, nama_ws, float(kadar_ws), 1 if ramadhan_ws else 0, int(urutan_ws)))
                            new_ws_id = c.lastrowid
                            kini_str = masa_sekarang().strftime("%Y-%m-%d %H:%M:%S")
                            c.execute("SELECT id FROM imam_profil")
                            for (im_id,) in c.fetchall():
                                c.execute("INSERT OR IGNORE INTO imam_penugasan_kadar (imam_id, waktu_solat_id, dibenarkan, kadar_rm, dikemaskini_pada) VALUES (?, ?, 0, ?, ?)",
                                          (int(im_id), int(new_ws_id), float(kadar_ws), kini_str))
                            conn.commit()
                            log_audit(user["nama_penuh"], "TAMBAH WAKTU SOLAT IMAM/BILAL", f"{kod_ws} - {nama_ws}")
                            st.success("✅ Waktu solat baharu ditambah!")
                            st.rerun()
                        except sqlite3.IntegrityError:
                            st.error("Kod waktu solat sudah wujud.")
    finally:
        conn.close()

# =========================================================================
# 5. LOG MASUK & MAIN APP
# =========================================================================
def login_page():
    st.markdown("""
        <style>
        .stApp { background: linear-gradient(135deg, #0e2716 0%, #1E4C2B 50%, #14341E 100%) !important; }
        div[data-testid="stForm"] { background-color: #ffffff !important; padding: 32px 28px !important; border-radius: 14px !important; }
        </style>
    """, unsafe_allow_html=True)

    _, col2, _ = st.columns([1, 1.2, 1])
    with col2:
        with st.form("login_form"):
            st.markdown(f"<h3 style='text-align:center;color:#1E4C2B;margin:0;'>🕌 {get_nama_surau().upper()}</h3>", unsafe_allow_html=True)
            st.markdown("<p style='text-align:center;color:#555;font-size:13px;'>Sistem Pengurusan Kewangan Surau</p>", unsafe_allow_html=True)
            username = st.text_input("Nama Pengguna (Username)")
            password = st.text_input("Kata Laluan (Password)", type="password")
            if st.form_submit_button("🔓 LOG MASUK SEKARANG", use_container_width=True, type="primary"):
                conn = get_db_connection()
                c = conn.cursor()
                c.execute("SELECT id, username, password_hash, nama_penuh, no_telefon, peranan, status FROM users WHERE username = ?", (username.strip(),))
                row = c.fetchone()
                conn.close()
                if row and row[2] == hash_password(password):
                    if row[6] == "Tidak Aktif":
                        st.error("⛔ Akaun anda berstatus 'Tidak Aktif'.")
                    else:
                        st.session_state['logged_in'] = True
                        st.session_state['user_info'] = {
                            "id": row[0], "username": row[1], "nama_penuh": row[3],
                            "no_telefon": row[4] or "Tiada No. Tel", "peranan": row[5], "status": row[6],
                            "can_modify": check_boleh_ubah_data(row[5]),
                            "can_review_tnt": check_boleh_semak_tuntutan(row[5]),
                            "can_approve_pv": check_boleh_sahkan_baucar(row[5]),
                            "is_admin": (row[5] == 'Admin')
                        }
                        log_audit(row[3], "LOG MASUK", f"Pengguna '{username}' ({row[5]}) log masuk.")
                        st.rerun()
                else:
                    st.error("Nama pengguna atau kata laluan tidak sah!")

def main_app():
    user = st.session_state['user_info']
    nama_surau, alamat_surau = get_maklumat_surau()
    st.sidebar.markdown(f"## 🕌 {nama_surau}")
    st.sidebar.info(f"👤 **{user['nama_penuh']}**\n\n🎭 **Jawatan:** {user['peranan']}")

    menu = [
        "🕌 Kiraan Elaun Imam & Bilal",
        "📊 Papan Pemuka & Carta",
        "🧾 Baucar Bayaran (PV)",
        "💸 Tuntutan Perbelanjaan",
        "📝 Rekod & Lejar Urusniaga",
        "🖨️ Cetak Penyata Mesyuarat",
        "⚙️ Pengurusan Kategori",
        "🔒 Log Audit & Integriti",
    ]
    if user['is_admin']:
        menu.append("🛡️ Pentadbiran Sistem")

    pilihan = st.sidebar.radio("Navigasi Menu", menu)
    if st.sidebar.button("🚪 Log Keluar", use_container_width=True):
        st.session_state['logged_in'] = False
        st.session_state['user_info'] = None
        st.rerun()

    if pilihan == "🕌 Kiraan Elaun Imam & Bilal":
        paparan_modul_elaun_imam_bilal(user, nama_surau, alamat_surau)
    else:
        st.info(f"Modul **{pilihan}** sedia disambungkan daripada blok asal sistem anda.")

if st.session_state['logged_in']:
    main_app()
else:
    login_page()
