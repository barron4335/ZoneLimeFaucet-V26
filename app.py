"""
LimeFaucet Otomasyon API v7 (Bulk fix + Device edit + Debug)
"""
import os
import hashlib
import sys
import json
from functools import wraps
from flask import Flask, request, jsonify, Response, session, redirect
from flask_cors import CORS
import time
os.environ['TZ'] = 'Europe/Istanbul'
try:
    time.tzset()
except AttributeError:
    pass

from database import (
    init_db, get_device_status, set_device_status,
    get_next_available_account, mark_account_used,
    add_account, add_accounts_bulk, list_accounts, count_by_status, total_accounts,
    reset_assigned_accounts, reset_used_accounts,
    delete_account, update_account, delete_device, update_device, list_devices,
    add_points, get_earnings_summary, get_sol_rate, set_sol_rate,
    get_chart_earnings, get_hourly_earnings,
    get_monthly_for_year, get_daily_for_month, build_charts,
    add_task_log, list_task_logs, task_log_stats,
    get_api_key_hash, set_api_key_hash,
    get_admin_user, get_admin_pass_hash, set_admin_credentials,
    add_fingerprint, list_fingerprints, get_fingerprint,
    update_fingerprint, delete_fingerprint,
    assign_fingerprint_to_account, get_fingerprint_for_account,
)

app = Flask(__name__)
app.secret_key = os.environ.get("LF_SECRET_KEY", "limefaucet-super-secret-2024-CHANGE-ME-abc123xyz")

try:
    app.json.ensure_ascii = False
except Exception:
    pass

CORS(app, resources={r"/*": {"origins": "*"}},
     methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
     allow_headers=["Content-Type", "X-API-Key", "ngrok-skip-browser-warning"])

init_db()


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("logged_in"):
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "auth required"}), 401
            return redirect("/login")
        return f(*args, **kwargs)
    return wrapper


def api_key_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        stored = get_api_key_hash()
        if stored:
            provided = (request.headers.get("X-API-Key") or "").strip()
            if not provided:
                data = request.get_json(force=True, silent=True) or {}
                provided = (data.get("api_key") or "").strip()
            if hashlib.sha256(provided.encode("utf-8")).hexdigest() != stored:
                return jsonify({"ok": False, "error": "Geçersiz API key"}), 401
        return f(*args, **kwargs)
    return wrapper


# ============================================================
# LOGIN
# ============================================================
LOGIN_HTML = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LimeFaucet · Giriş</title>
<style>
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
     background:radial-gradient(ellipse at center,#1e293b 0,#0f172a 100%);
     font-family:system-ui,sans-serif;color:#e2e8f0;padding:20px}
.card{background:#1e293b;border-radius:18px;padding:40px 32px;width:100%;max-width:380px;
      box-shadow:0 20px 60px rgba(0,0,0,.5);border:1px solid #334155}
h1{text-align:center;margin:0 0 8px;color:#38bdf8;font-size:1.8rem}
.sub{text-align:center;color:#94a3b8;font-size:.9rem;margin-bottom:26px}
label{display:block;font-size:.8rem;color:#94a3b8;margin:14px 0 6px}
input{width:100%;padding:12px 14px;background:#0f172a;border:1px solid #334155;
      border-radius:10px;color:#e2e8f0;font-size:1rem}
input:focus{outline:none;border-color:#38bdf8}
button{width:100%;margin-top:24px;padding:12px;background:#38bdf8;color:#0f172a;
       border:none;border-radius:10px;font-size:1rem;font-weight:700;cursor:pointer}
button:hover{background:#0ea5e9}
.error{margin-top:16px;padding:10px;background:#7f1d1d;color:#fca5a5;border-radius:8px;
       font-size:.85rem;text-align:center}
</style>
</head>
<body>
<div class="card">
  <h1>🍋 LimeFaucet</h1>
  <div class="sub">Admin Paneli</div>
  <form method="POST" action="/login">
    <label>Kullanıcı Adı</label>
    <input name="username" placeholder="Admin" required autofocus autocomplete="username">
    <label>Şifre</label>
    <input name="password" type="password" placeholder="Şifre" required autocomplete="current-password">
    <button type="submit">Giriş Yap</button>
  </form>
  __ERROR__
</div>
</body>
</html>
"""


@app.route("/login", methods=["GET", "POST"])
def login_page():
    if session.get("logged_in"):
        return redirect("/")
    error_html = ""
    if request.method == "POST":
        u = (request.form.get("username") or "").strip()
        p = request.form.get("password") or ""
        expected_user = get_admin_user()
        expected_hash = get_admin_pass_hash()
        provided_hash = hashlib.sha256(p.encode("utf-8")).hexdigest()
        if u == expected_user and provided_hash == expected_hash:
            session["logged_in"] = True
            session["username"] = u
            return redirect("/")
        error_html = '<div class="error">Kullanıcı adı veya şifre hatalı</div>'
    html = LOGIN_HTML.replace("__ERROR__", error_html)
    return Response(html, mimetype="text/html; charset=utf-8")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


# ============================================================
# DASHBOARD
# ============================================================
DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LimeFaucet · Panel</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
:root{--bg:#0f172a;--panel:#1e293b;--panel2:#0b1220;--border:#334155;
      --text:#e2e8f0;--muted:#94a3b8;--accent:#38bdf8;
      --green:#4ade80;--red:#f87171;--amber:#fbbf24}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,sans-serif}
a{color:inherit}
.sidebar{width:240px;background:var(--panel2);border-right:1px solid var(--border);
         padding:24px 0;position:fixed;height:100vh;overflow-y:auto;
         transition:transform .25s ease;z-index:100}
.sidebar .logo{padding:0 24px 24px;font-size:1.3rem;font-weight:700;color:var(--accent)}
.sidebar nav a{display:flex;align-items:center;gap:10px;padding:12px 24px;color:var(--muted);
               text-decoration:none;cursor:pointer;border-left:3px solid transparent;
               font-size:.95rem;transition:all .15s}
.sidebar nav a:hover{background:var(--panel);color:var(--text)}
.sidebar nav a.active{background:var(--panel);color:var(--accent);border-left-color:var(--accent)}
.sidebar .user{padding:16px 24px 0;font-size:.8rem;color:var(--muted)}
.sidebar .logout-btn{margin:12px 24px 0;padding:10px;width:calc(100% - 48px);
                     background:#dc2626;color:#fff;border:none;border-radius:8px;
                     cursor:pointer;font-weight:600}
.sidebar .logout-btn:hover{background:#b91c1c}
.mobile-header{display:none;position:fixed;top:0;left:0;right:0;height:56px;
               background:var(--panel2);border-bottom:1px solid var(--border);
               align-items:center;padding:0 16px;z-index:50}
.menu-toggle{background:transparent;border:none;color:var(--text);font-size:24px;
             cursor:pointer;margin-right:12px}
.mobile-title{font-weight:600;color:var(--accent)}
.content{margin-left:240px;padding:24px;min-height:100vh}
.view{display:none}
.view.active{display:block}
h1.page-title{color:var(--accent);margin:0 0 8px;font-size:1.6rem}
.page-sub{color:var(--muted);margin:0 0 24px;font-size:.9rem}
.card{background:var(--panel);border-radius:14px;padding:20px;margin-bottom:20px;
      border:1px solid var(--border)}
.card h2{color:var(--accent);font-size:1.05rem;margin:0 0 14px}
input,textarea,select,button{font-size:14px;padding:9px 12px;border-radius:8px;
                             border:1px solid var(--border);background:var(--bg);
                             color:var(--text);font-family:inherit}
input:focus,textarea:focus,select:focus{outline:none;border-color:var(--accent)}
button{background:var(--accent);border:none;cursor:pointer;font-weight:600;
       color:#0f172a;transition:background .15s}
button:hover{background:#0ea5e9}
button.danger{background:#ef4444;color:#fff}
button.danger:hover{background:#dc2626}
button.warn{background:#f59e0b;color:#fff}
button.warn:hover{background:#d97706}
button.success{background:#10b981;color:#fff}
button.success:hover{background:#059669}
button.sm{padding:5px 10px;font-size:12px}
button.ghost{background:transparent;border:1px solid var(--border);color:var(--text)}
button.ghost:hover{background:var(--panel)}
.stats-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));
            gap:14px;margin-bottom:20px}
.stat-card{background:var(--panel);border:1px solid var(--border);border-radius:12px;
           padding:18px;text-align:center}
.stat-card .label{font-size:.75rem;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
.stat-card .value{font-size:1.8rem;font-weight:700;margin-top:6px}
.stat-card.available .value{color:var(--green)}
.stat-card.assigned .value{color:var(--amber)}
.stat-card.used .value{color:var(--muted)}
.stat-card.total .value{color:var(--accent)}
.earnings-list{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px}
.earn-item{background:var(--bg);padding:12px 14px;border-radius:10px;border:1px solid var(--border)}
.earn-item .lbl{font-size:.75rem;color:var(--muted)}
.earn-item .val{font-size:1rem;color:var(--accent);font-weight:600;margin-top:4px}
.earn-item .sub{font-size:.75rem;color:var(--muted);margin-top:2px}
.chart-title{font-size:.9rem;color:var(--muted);margin:22px 0 8px;font-weight:600}
.chart-container{position:relative;height:240px;width:100%}
.table-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:10px 8px;border-bottom:1px solid var(--border);white-space:nowrap}
th{color:var(--muted);font-weight:600;font-size:.8rem;text-transform:uppercase;letter-spacing:.03em}
td.email-cell{max-width:240px;overflow:hidden;text-overflow:ellipsis}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:11px;
       font-weight:600;text-transform:uppercase}
.badge.available{background:#064e3b;color:var(--green)}
.badge.assigned{background:#78350f;color:var(--amber)}
.badge.used{background:#334155;color:var(--muted)}
.badge.completed{background:#064e3b;color:var(--green)}
.badge.failed{background:#7f1d1d;color:var(--red)}
.badge.ok{background:#064e3b;color:var(--green)}
.badge.err{background:#7f1d1d;color:var(--red)}
.badge.type-ads{background:#1e40af;color:#93c5fd}
.badge.type-like{background:#7e22ce;color:#d8b4fe}
.badge.type-sub{background:#9f1239;color:#fda4af}
.modal-bg{display:none;position:fixed;inset:0;background:rgba(0,0,0,.7);z-index:1000;
          align-items:center;justify-content:center;padding:16px}
.modal-bg.show{display:flex}
.modal{background:var(--panel);border-radius:14px;padding:24px;width:min(440px,100%);
       border:1px solid var(--border);max-height:90vh;overflow-y:auto}
.modal h3{margin:0 0 16px;color:var(--accent)}
.modal label{display:block;font-size:12px;color:var(--muted);margin:12px 0 4px}
.modal input,.modal select{width:100%}
.modal-actions{margin-top:20px;display:flex;gap:8px;justify-content:flex-end}
.error-msg{color:var(--red);font-size:.85rem}
.bulk-result{margin-top:10px;font-size:.9rem;line-height:1.5;word-break:break-word}
.bulk-result .ok{color:var(--green)}
.bulk-result .warn{color:var(--amber)}
.bulk-result .err{color:var(--red)}
.bulk-result details{margin-top:6px;font-size:.82rem;color:var(--muted)}
.bulk-result summary{cursor:pointer;color:var(--accent)}
.row-flex{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.filter-row{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px}
@media (max-width:768px){
  .sidebar{transform:translateX(-100%)}
  .sidebar.open{transform:translateX(0);box-shadow:4px 0 20px rgba(0,0,0,.5)}
  .content{margin-left:0;padding:76px 14px 24px}
  .mobile-header{display:flex}
  h1.page-title{font-size:1.3rem}
  .chart-container{height:200px}
  .stat-card .value{font-size:1.4rem}
}
</style>
</head>
<body>

<aside class="sidebar" id="sidebar">
  <div class="logo">🍋 LimeFaucet</div>
  <nav>
    <a data-view="dashboard" class="active">📊 Ana Sayfa</a>
    <a data-view="accounts">📧 Gmailler</a>
    <a data-view="fingerprints">📱 Cihaz Profilleri</a>
    <a data-view="devices">📡 Cihaz Durumları</a>
    <a data-view="logs">📝 API Logları</a>
    <a data-view="settings">⚙️ Ayarlar</a>
  </nav>
  <div class="user">Kullanıcı: <b>__USERNAME__</b></div>
  <button class="logout-btn" onclick="doLogout()">Çıkış Yap</button>
</aside>

<header class="mobile-header">
  <button class="menu-toggle" onclick="toggleSidebar()">☰</button>
  <span class="mobile-title">LimeFaucet</span>
</header>

<main class="content">

  <!-- DASHBOARD -->
  <div id="view-dashboard" class="view active">
    <h1 class="page-title">Ana Sayfa</h1>
    <p class="page-sub">Sistem durumu, kazanç özeti ve grafikler</p>
    <div class="stats-grid">
      <div class="stat-card available"><div class="label">Müsait</div><div class="value" id="statAvailable">-</div></div>
      <div class="stat-card assigned"><div class="label">Atanmış</div><div class="value" id="statAssigned">-</div></div>
      <div class="stat-card used"><div class="label">Kullanılmış</div><div class="value" id="statUsed">-</div></div>
      <div class="stat-card total"><div class="label">Toplam Hesap</div><div class="value" id="statTotal">-</div></div>
    </div>
    <div class="stats-grid">
      <div class="stat-card total"><div class="label">Toplam Görev</div><div class="value" id="statTaskTotal">-</div></div>
      <div class="stat-card available"><div class="label">Tamamlanan</div><div class="value" id="statTaskCompleted">-</div></div>
      <div class="stat-card used"><div class="label">Başarısız</div><div class="value" id="statTaskFailed">-</div></div>
    </div>
    <div class="card">
      <h2>Kazanç Özeti</h2>
      <div id="earningsList" class="earnings-list">Yükleniyor...</div>
    </div>
    <div class="card">
      <h2>Detaylı Grafikler</h2>

      <div class="chart-title">
        <span id="hourlyTitleText">Saatlik (Bugün)</span>
        <button id="resetHourlyView"
                style="display:none;font-size:11px;padding:3px 10px;margin-left:10px;vertical-align:middle;font-weight:500"
                class="ghost"
                onclick="earningsState.day = null; loadEarnings();">← Bugüne Dön</button>
      </div>
      <div class="chart-container"><canvas id="chartHourly"></canvas></div>

      <div class="chart-title">
        <span id="dailyTitleText">Günlük (Bu Ay)</span>
        <button id="resetDailyView"
                style="display:none;font-size:11px;padding:3px 10px;margin-left:10px;vertical-align:middle;font-weight:500"
                class="ghost"
                onclick="earningsState.month = null; earningsState.day = null; loadEarnings();">← Bu Aya Dön</button>
      </div>
      <div class="chart-container"><canvas id="chartDaily"></canvas></div>

      <div class="chart-title">
        <span id="monthlyTitleText">Aylık (Bu Yıl)</span>
        <button id="resetMonthlyView"
                style="display:none;font-size:11px;padding:3px 10px;margin-left:10px;vertical-align:middle;font-weight:500"
                class="ghost"
                onclick="earningsState.year = null; earningsState.month = null; earningsState.day = null; loadEarnings();">← Bu Yıla Dön</button>
      </div>
      <div class="chart-container"><canvas id="chartMonthly"></canvas></div>

      <div class="chart-title">Yıllık</div>
      <div class="chart-container"><canvas id="chartYearly"></canvas></div>
    </div>
  </div>
  <!-- ^^^ view-dashboard BURADA KAPATILDI (kritik düzeltme) ^^^ -->

  <!-- ACCOUNTS -->
  <div id="view-accounts" class="view">
    <h1 class="page-title">Gmailler</h1>
    <p class="page-sub">Hesap listesi, toplu ekleme ve cihaz profili atama</p>
    <div class="card">
      <h2>Toplu Gmail Ekle</h2>
      <p style="color:var(--muted);font-size:.82rem;margin:0 0 8px">
        Her satıra bir e-posta veya virgülle ayrılmış liste yapıştırın.
      </p>
      <textarea id="bulkEmails" rows="5" style="width:100%" placeholder="ornek1@gmail.com&#10;ornek2@gmail.com"></textarea>
      <div class="row-flex" style="margin-top:10px">
        <button onclick="addBulk()">Ekle</button>
        <span id="bulkResult" class="bulk-result"></span>
      </div>
    </div>
    <div class="card">
      <h2>Hesap Listesi</h2>
      <div class="filter-row">
        <button class="warn" onclick="resetAssigned()">Assigned Hesapları Kurtar</button>
        <button class="success" onclick="resetUsed()">Used Hesapları Başa Döndür</button>
      </div>
      <div id="accountsTable">Yükleniyor...</div>
    </div>
  </div>

  <!-- FINGERPRINTS -->
  <div id="view-fingerprints" class="view">
    <h1 class="page-title">Cihaz Profilleri (Fingerprints)</h1>
    <p class="page-sub">Her Gmail hesabına özel mobil cihaz parmak izi</p>
    <div class="card">
      <div class="row-flex" style="justify-content:space-between">
        <h2>Profil Listesi</h2>
        <button onclick="openFpModal()">+ Yeni Profil Ekle</button>
      </div>
      <div id="fingerprintsTable">Yükleniyor...</div>
    </div>
  </div>

  <!-- DEVICES -->
  <div id="view-devices" class="view">
    <h1 class="page-title">Cihaz Durumları</h1>
    <p class="page-sub">Aktif botların anlık durumu</p>
    <div class="card"><div id="devicesTable">Yükleniyor...</div></div>
  </div>

  <!-- LOGS -->
  <div id="view-logs" class="view">
    <h1 class="page-title">API Logları</h1>
    <p class="page-sub">Görev kayıtları</p>
    <div class="card">
      <div class="filter-row">
        <input id="filterEmail" placeholder="E-posta" style="min-width:200px">
        <input id="filterDevice" placeholder="Cihaz adı" style="min-width:160px">
        <button onclick="loadLogs()">Uygula</button>
        <button class="ghost" onclick="clearFilters()">Temizle</button>
      </div>
    </div>
    <div class="card"><div id="logsTable">Yükleniyor...</div></div>
  </div>

  <!-- SETTINGS -->
  <div id="view-settings" class="view">
    <h1 class="page-title">Ayarlar</h1>
    <div class="card">
      <h2>Admin Şifresi</h2>
      <div class="row-flex">
        <input type="text" id="newAdminUser" placeholder="Kullanıcı adı" style="min-width:160px">
        <input type="password" id="newAdminPass" placeholder="Yeni şifre" style="min-width:200px">
        <button onclick="saveAdminCreds()">Kaydet</button>
        <span id="adminCredsResult" style="font-size:.9rem"></span>
      </div>
    </div>
    <div class="card">
      <h2>Solana Oranı (10 Puan = ? SOL)</h2>
      <div class="row-flex">
        <input type="text" id="solRateInput" placeholder="0.00000000" style="width:200px">
        <button onclick="saveSolRate()">Kaydet</button>
        <span id="solRateResult" style="font-size:.9rem;color:var(--green)"></span>
      </div>
    </div>
    <div class="card">
      <h2>API Anahtarı</h2>
      <div style="margin-bottom:10px">Durum: <span id="apiKeyStatus" class="badge err">...</span></div>
      <div class="row-flex">
        <input type="password" id="apiKeyInput" placeholder="Yeni API anahtarı" style="min-width:220px">
        <button onclick="saveApiKey()">Kaydet</button>
        <button class="ghost" onclick="clearApiKey()">Kaldır</button>
      </div>
    </div>
  </div>

</main>

<!-- MODAL: Account Edit -->
<div class="modal-bg" id="accountModal">
  <div class="modal">
    <h3>Hesap Düzenle</h3>
    <input type="hidden" id="editAccId">
    <label>E-posta</label><input type="text" id="editAccEmail">
    <label>Durum</label>
    <select id="editAccStatus">
      <option value="available">available</option>
      <option value="assigned">assigned</option>
      <option value="used">used</option>
    </select>
    <label>Cihaz Profili (Fingerprint)</label>
    <select id="editAccFingerprint"><option value="">-- Seçin --</option></select>
    <label>Puan</label><input type="number" step="0.01" min="0" id="editAccPoints">
    <label>Not</label><input type="text" id="editAccNotes">
    <div class="modal-actions">
      <button class="ghost" onclick="closeAccountModal()">İptal</button>
      <button onclick="saveAccount()">Kaydet</button>
    </div>
  </div>
</div>

<!-- MODAL: Fingerprint Edit -->
<div class="modal-bg" id="fpModal">
  <div class="modal">
    <h3 id="fpModalTitle">Yeni Cihaz Profili</h3>
    <input type="hidden" id="editFpId">
    <label>Cihaz Adı / Model</label><input type="text" id="fpName" placeholder="Samsung Galaxy S23">
    <label>Şehir</label><input type="text" id="fpCity" placeholder="İstanbul">
    <label>CPU Çekirdek</label><input type="number" id="fpCpuCores" value="8">
    <label>RAM (GB)</label><input type="number" id="fpMemory" value="8">
    <label>GPU</label><input type="text" id="fpGpu" placeholder="Adreno 740">
    <label>Ekran (CSS px)</label><input type="text" id="fpScreen" placeholder="360x780">
    <label>Enlem (Latitude)</label><input type="text" id="fpLat" placeholder="41.0082">
    <label>Boylam (Longitude)</label><input type="text" id="fpLon" placeholder="28.9784">
    <label>Timezone Offset (dk)</label><input type="number" id="fpTzOffset" value="-180">
    <div class="modal-actions">
      <button class="ghost" onclick="closeFpModal()">İptal</button>
      <button onclick="saveFp()">Kaydet</button>
    </div>
  </div>
</div>

<!-- MODAL: Device Edit -->
<div class="modal-bg" id="deviceModal">
  <div class="modal">
    <h3>Cihaz Düzenle</h3>
    <input type="hidden" id="editDeviceName">
    <label>Cihaz Adı</label><input type="text" id="devNameInput" disabled>
    <label>Durum</label><input type="text" id="devStatusInput" placeholder="idle, çalışıyor...">
    <label>Mesaj</label><input type="text" id="devMessageInput" placeholder="Ek bilgi">
    <label>Son Kullanıcı E-postası</label>
    <input type="text" id="devLastUserInput" placeholder="ornek@gmail.com">
    <div class="row-flex" style="margin-top:8px">
      <label style="display:flex;align-items:center;gap:6px;color:var(--muted);font-size:12px">
        <input type="checkbox" id="devClearLastUser" style="width:auto">
        Son kullanıcıyı temizle
      </label>
    </div>
    <div class="modal-actions">
      <button class="ghost" onclick="closeDeviceModal()">İptal</button>
      <button onclick="saveDevice()">Kaydet</button>
    </div>
  </div>
</div>

<script>
let SOL_RATE = 0.0;
let ALL_FINGERPRINTS = [];
const charts = {hourly:null,daily:null,monthly:null,yearly:null};
let earningsState = { year: null, month: null, day: null };

async function apiFetch(path, opts){
  opts = opts || {};
  opts.headers = Object.assign({'ngrok-skip-browser-warning':'1'}, opts.headers||{});
  const r = await fetch(path, opts);
  if (r.status === 401 && !path.includes('/login')) { window.location.href='/login'; throw new Error('Oturum'); }
  const text = await r.text();
  let data = null;
  try{ data = JSON.parse(text); }catch(e){ data = null; }
  if (data === null) throw new Error('API JSON döndürmedi: ' + text.slice(0,120));
  return {ok:r.ok, status:r.status, data};
}
function esc(s){
  return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;')
    .replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
}
function toggleSidebar(){ document.getElementById('sidebar').classList.toggle('open'); }
function closeSidebar(){ if(window.innerWidth<=768) document.getElementById('sidebar').classList.remove('open'); }
function doLogout(){ if(confirm('Çıkış yapmak istiyor musunuz?')) window.location.href='/logout'; }

document.querySelectorAll('.sidebar nav a').forEach(a=>{
  a.addEventListener('click', ()=>{
    const view = a.dataset.view;
    document.querySelectorAll('.view').forEach(v=>v.classList.remove('active'));
    document.getElementById('view-'+view).classList.add('active');
    document.querySelectorAll('.sidebar nav a').forEach(x=>x.classList.remove('active'));
    a.classList.add('active');
    closeSidebar();
    if(view==='dashboard'){
      earningsState = { year: null, month: null, day: null };
      loadStats();
      loadEarnings();
    }
    if(view==='accounts'){ loadAccounts(); loadFingerprintsForDropdown(); }
    if(view==='fingerprints'){ loadFingerprints(); }
    if(view==='devices') loadDevices();
    if(view==='logs') loadLogs();
    if(view==='settings') loadSettings();
  });
});

// === STATS ===
async function loadStats(){
  try{
    const [s,t] = await Promise.all([apiFetch('/api/stats'), apiFetch('/api/task_log_stats')]);
    const d = s.data||{}, ts = t.data||{};
    document.getElementById('statAvailable').textContent = d.available||0;
    document.getElementById('statAssigned').textContent = d.assigned||0;
    document.getElementById('statUsed').textContent = d.used||0;
    const total = (typeof d.total === 'number')
      ? d.total
      : (d.available||0)+(d.assigned||0)+(d.used||0);
    document.getElementById('statTotal').textContent = total;
    document.getElementById('statTaskTotal').textContent = ts.total||0;
    document.getElementById('statTaskCompleted').textContent = ts.completed||0;
    document.getElementById('statTaskFailed').textContent = ts.failed||0;
  }catch(e){ console.warn(e); }
}

// === EARNINGS ===
function renderChart(key, id, data, label, color, onClickFn){
  const canvas = document.getElementById(id);
  if(!canvas){
    console.error('[renderChart] Canvas bulunamadı → id =', id);
    return;
  }

  const baseOptions = {
    responsive:true, maintainAspectRatio:false,
    plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>c.parsed.y.toFixed(8)+' SOL'}}},
    scales:{
      y:{beginAtZero:true,ticks:{color:'#94a3b8'},grid:{color:'#334155'}},
      x:{ticks:{color:'#94a3b8',maxRotation:45,minRotation:45},grid:{display:false}}
    }
  };
  if(onClickFn){
    baseOptions.onClick = onClickFn;
    baseOptions.onHover = (evt, elements) => {
      const t = (evt && evt.native && evt.native.target) || (evt && evt.target);
      if(t && t.style) t.style.cursor = elements.length ? 'pointer' : 'default';
    };
  }

  if(charts[key]){
    charts[key].data.labels = data.labels;
    charts[key].data.datasets[0].data = data.sol;
    charts[key].options.onClick = onClickFn || null;
    charts[key].options.onHover = onClickFn ? baseOptions.onHover : null;
    charts[key].update();
    return;
  }
  const ctx = canvas.getContext('2d');
  charts[key] = new Chart(ctx, {
    type:'bar',
    data:{labels:data.labels, datasets:[{label:label,data:data.sol,backgroundColor:color,
          borderColor:color,borderWidth:1,borderRadius:4}]},
    options: baseOptions
  });
}

async function loadEarnings(){
  const el = document.getElementById('earningsList');
  updateResetButtons();

  const params = new URLSearchParams();
  if(earningsState.year)  params.set('year',  earningsState.year);
  if(earningsState.month) params.set('month', earningsState.month);
  if(earningsState.day)   params.set('date',  earningsState.day);
  const url = '/api/earnings' + (params.toString() ? ('?' + params.toString()) : '');

  try{
    const res = await apiFetch(url);
    const d = res.data||{};
    const accCount = Number(d.account_count || 0);
    const fmt = v => Number(v || 0).toFixed(8);
    const accLine = per => accCount > 0
        ? `/ ${accCount} Hesap = ${fmt(per)} SOL/hesap`
        : `Hesap yok`;

    el.innerHTML = `
      <div class="earn-item">
        <div class="lbl">Saatlik</div>
        <div class="val">${fmt(d.hourly_sol)} SOL</div>
        <div class="sub">${(d.hourly_points||0).toFixed(2)} Pts</div>
        <div class="sub" style="color:var(--accent);font-weight:600;margin-top:6px">
          ${accLine(d.hourly_sol_per_account)}
        </div>
      </div>
      <div class="earn-item">
        <div class="lbl">Günlük</div>
        <div class="val">${fmt(d.daily_sol)} SOL</div>
        <div class="sub">${(d.daily_points||0).toFixed(2)} Pts</div>
        <div class="sub" style="color:var(--accent);font-weight:600;margin-top:6px">
          ${accLine(d.daily_sol_per_account)}
        </div>
      </div>
      <div class="earn-item">
        <div class="lbl">Aylık</div>
        <div class="val">${fmt(d.monthly_sol)} SOL</div>
        <div class="sub">${(d.monthly_points||0).toFixed(2)} Pts</div>
        <div class="sub" style="color:var(--accent);font-weight:600;margin-top:6px">
          ${accLine(d.monthly_sol_per_account)}
        </div>
      </div>
      <div class="earn-item">
        <div class="lbl">Toplam</div>
        <div class="val">${fmt(d.total_sol)} SOL</div>
        <div class="sub">${(d.total_points||0).toFixed(2)} Pts</div>
        <div class="sub" style="color:var(--accent);font-weight:600;margin-top:6px">
          ${accLine(d.total_sol_per_account)}
        </div>
      </div>
      <div class="earn-item">
        <div class="lbl">Oran (10 Pt)</div>
        <div class="val">${fmt(d.sol_per_10_points)} SOL</div>
        <div class="sub">${accCount} Hesap</div>
      </div>
    `;

    if(d.charts){
      if(d.charts.hourly)  renderChart('hourly','chartHourly',d.charts.hourly,'Saatlik','#38bdf8');
      if(d.charts.daily)   renderChart('daily','chartDaily',d.charts.daily,'Günlük','#10b981', handleDailyClick);
      if(d.charts.monthly) renderChart('monthly','chartMonthly',d.charts.monthly,'Aylık','#f59e0b', handleMonthlyClick);
      if(d.charts.yearly)  renderChart('yearly','chartYearly',d.charts.yearly,'Yıllık','#8b5cf6', handleYearlyClick);
      updateChartTitlesFromData(d.charts);
    }
  }catch(e){
    el.innerHTML = '<span class="error-msg">'+esc(e.message)+'</span>';
  }
}

// === DRILL-DOWN YARDIMCILARI ===
function updateResetButtons(){
  const h = document.getElementById('resetHourlyView');
  const d = document.getElementById('resetDailyView');
  const m = document.getElementById('resetMonthlyView');
  if(h) h.style.display = earningsState.day   ? 'inline-block' : 'none';
  if(d) d.style.display = earningsState.month ? 'inline-block' : 'none';
  if(m) m.style.display = earningsState.year  ? 'inline-block' : 'none';
}

function updateChartTitlesFromData(charts){
  const mNames = ["Ocak","Şubat","Mart","Nisan","Mayıs","Haziran",
                  "Temmuz","Ağustos","Eylül","Ekim","Kasım","Aralık"];

  // Saatlik: gün seçiliyse tarih, değilse "Bugün"
  const hEl = document.getElementById('hourlyTitleText');
  if(hEl){
    if(earningsState.day){
      const p = earningsState.day.split('-');
      hEl.textContent = `Saatlik (${p[2]}.${p[1]}.${p[0]})`;
    } else {
      hEl.textContent = 'Saatlik (Bugün)';
    }
  }

  // Günlük
  const dEl = document.getElementById('dailyTitleText');
  if(dEl && charts.daily && charts.daily.year && charts.daily.month){
    dEl.textContent = `Günlük (${mNames[charts.daily.month-1]} ${charts.daily.year})`;
  }

  // Aylık
  const mEl = document.getElementById('monthlyTitleText');
  if(mEl && charts.monthly && charts.monthly.year){
    mEl.textContent = `Aylık (${charts.monthly.year})`;
  }
}

function handleYearlyClick(evt, elements, chart){
  if(!elements || !elements.length || !chart) return;
  const idx = elements[0].index;
  const year = parseInt(chart.data.labels[idx]);
  if(!year) return;
  earningsState.year  = year;
  earningsState.month = null;
  earningsState.day   = null;
  loadEarnings();
}

function handleMonthlyClick(evt, elements, chart){
  if(!elements || !elements.length || !chart) return;
  const idx = elements[0].index;
  const month = idx + 1;
  const now = new Date();
  const year = earningsState.year || now.getFullYear();
  earningsState.year  = year;
  earningsState.month = month;
  earningsState.day   = null;
  loadEarnings();
}

// TEK handleDailyClick — eski kopya silindi
function handleDailyClick(evt, elements, chart){
  if(!elements || !elements.length || !chart) return;
  const idx = elements[0].index;
  const dayLabel = chart.data.labels[idx];   // "01".."31"
  if(!dayLabel) return;
  const now = new Date();
  const year  = earningsState.year  || now.getFullYear();
  const month = earningsState.month || (now.getMonth() + 1);
  earningsState.year  = year;
  earningsState.month = month;
  earningsState.day   = `${year}-${String(month).padStart(2,'0')}-${dayLabel}`;
  loadEarnings();
}

// === ACCOUNTS ===
async function loadAccounts(){
  const el = document.getElementById('accountsTable');
  try{
    const res = await apiFetch('/api/accounts?limit=500');
    const list = res.data;
    if(!Array.isArray(list)||!list.length){ el.innerHTML='<span style="color:var(--muted)">Hesap yok</span>'; return; }
    let html='<div class="table-wrap"><table><thead><tr><th>ID</th><th>E-posta</th><th>Durum</th><th>Cihaz Profili</th><th>Şehir</th><th>Atanan</th><th>İşlem</th></tr></thead><tbody>';
    list.forEach(a=>{
      const fpName = a.fp_name || '-';
      const fpCity = a.fp_city || '-';
      const payload=encodeURIComponent(JSON.stringify(a));
      html+=`<tr><td>${a.id}</td><td class="email-cell">${esc(a.email)}</td>
        <td><span class="badge ${esc(a.status)}">${esc(a.status)}</span></td>
        <td>${esc(fpName)}</td><td>${esc(fpCity)}</td>
        <td>${esc(a.assigned_to||'-')}</td>
        <td><button class="sm" data-action="edit-account" data-payload="${payload}">Düzenle</button>
        <button class="sm danger" data-action="delete-account" data-id="${a.id}" data-email="${esc(a.email)}">Sil</button></td></tr>`;
    });
    html+='</tbody></table></div>';
    el.innerHTML=html;
  }catch(e){ el.innerHTML='<span class="error-msg">'+esc(e.message)+'</span>'; }
}
async function loadFingerprintsForDropdown(){
  try{
    const res = await apiFetch('/api/fingerprints');
    ALL_FINGERPRINTS = res.data || [];
    const sel = document.getElementById('editAccFingerprint');
    sel.innerHTML = '<option value="">-- Seçin --</option>' + ALL_FINGERPRINTS.map(f =>
      `<option value="${f.id}">${esc(f.name)} (${esc(f.city)})</option>`
    ).join('');
  }catch(e){ console.warn(e); }
}

async function addBulk(){
  const text = document.getElementById('bulkEmails').value;
  if(!text.trim()){ alert('Boş'); return; }
  try{
    const res = await apiFetch('/api/accounts/bulk', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({emails:text})
    });
    const d = res.data || {};
    let html = '';

    if(typeof d.added === 'number'){
      html += `<div class="ok">✓ ${d.added} hesap eklendi</div>`;
    }
    if(typeof d.skipped === 'number' && d.skipped > 0){
      html += `<div class="warn">⚠ ${d.skipped} atlandı</div>`;
    }
    if(typeof d.total_in_db === 'number'){
      html += `<div style="color:var(--muted);font-size:.82rem">DB toplam: ${d.total_in_db}</div>`;
    }
    if(d.skipped_details && d.skipped_details.length){
      html += '<details><summary>Atlananların detayı</summary><ul style="margin:6px 0;padding-left:18px">';
      d.skipped_details.forEach(s=>{
        html += `<li><b>${esc(s.email)}</b> — ${esc(s.reason)}</li>`;
      });
      html += '</ul></details>';
    }
    if(!html) html = esc(d.message || 'Tamam');

    document.getElementById('bulkResult').innerHTML = html;
    document.getElementById('bulkEmails').value = '';
    loadAccounts(); loadStats();
  }catch(e){
    document.getElementById('bulkResult').innerHTML =
      '<span class="err">'+esc(e.message)+'</span>';
  }
}
async function resetAssigned(){
  if(!confirm("Tüm 'assigned' hesaplar 'available' yapılacak. Onay?")) return;
  try{ const r = await apiFetch('/api/reset_assigned',{method:'POST'}); alert((r.data&&r.data.message)||'Tamam'); loadAccounts(); loadStats(); }
  catch(e){ alert('Hata: '+e.message); }
}
async function resetUsed(){
  if(!confirm("Tüm 'used' hesaplar 'available' yapılacak. Onay?")) return;
  try{ const r = await apiFetch('/api/reset_used',{method:'POST'}); alert((r.data&&r.data.message)||'Tamam'); loadAccounts(); loadStats(); }
  catch(e){ alert('Hata: '+e.message); }
}
function openAccountEdit(a){
  document.getElementById('editAccId').value=a.id;
  document.getElementById('editAccEmail').value=a.email||'';
  document.getElementById('editAccStatus').value=a.status||'available';
  document.getElementById('editAccPoints').value=a.points||0;
  document.getElementById('editAccNotes').value=a.notes||'';
  const fpSel = document.getElementById('editAccFingerprint');
  if(a.fingerprint_id) fpSel.value = a.fingerprint_id;
  else fpSel.value = '';
  document.getElementById('accountModal').classList.add('show');
}
function closeAccountModal(){ document.getElementById('accountModal').classList.remove('show'); }
async function saveAccount(){
  const id = document.getElementById('editAccId').value;
  const fpId = document.getElementById('editAccFingerprint').value;
  const body = {
    email: document.getElementById('editAccEmail').value.trim(),
    status: document.getElementById('editAccStatus').value,
    points: document.getElementById('editAccPoints').value,
    notes: document.getElementById('editAccNotes').value.trim(),
  };
  try{
    const res = await apiFetch('/api/accounts/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(!res.ok||!res.data.ok){ alert(res.data.error||'Hata'); return; }
    if(fpId){
      await apiFetch('/api/accounts/'+id+'/fingerprint',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({fingerprint_id:parseInt(fpId)})});
    } else {
      await apiFetch('/api/accounts/'+id+'/fingerprint',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({fingerprint_id:null})});
    }
    closeAccountModal(); loadAccounts(); loadStats();
  }catch(e){ alert('Hata: '+e.message); }
}
async function deleteAccount(id,email){
  if(!confirm('Silinsin mi?\n'+email)) return;
  try{ const r = await apiFetch('/api/accounts/'+id,{method:'DELETE'}); if(!r.ok){ alert(r.data.error||'Hata'); return; } loadAccounts(); loadStats(); }
  catch(e){ alert('Hata: '+e.message); }
}

// === FINGERPRINTS ===
async function loadFingerprints(){
  const el = document.getElementById('fingerprintsTable');
  try{
    const res = await apiFetch('/api/fingerprints');
    const list = res.data;
    if(!Array.isArray(list)||!list.length){ el.innerHTML='<span style="color:var(--muted)">Henüz profil yok</span>'; return; }
    let html='<div class="table-wrap"><table><thead><tr><th>ID</th><th>Ad</th><th>Şehir</th><th>GPU</th><th>Ekran</th><th>RAM</th><th>CPU</th><th>Lat/Lon</th><th>İşlem</th></tr></thead><tbody>';
    list.forEach(f=>{
      const payload=encodeURIComponent(JSON.stringify(f));
      html+=`<tr><td>${f.id}</td><td>${esc(f.name)}</td><td>${esc(f.city)}</td>
        <td>${esc(f.gpu||'-')}</td><td>${esc(f.screen||'-')}</td><td>${f.memory||'-'}</td><td>${f.cpu_cores||'-'}</td>
        <td>${f.latitude?Number(f.latitude).toFixed(4):'-'}, ${f.longitude?Number(f.longitude).toFixed(4):'-'}</td>
        <td><button class="sm" data-action="edit-fp" data-payload="${payload}">Düzenle</button>
        <button class="sm danger" data-action="delete-fp" data-id="${f.id}" data-name="${esc(f.name)}">Sil</button></td></tr>`;
    });
    html+='</tbody></table></div>';
    el.innerHTML=html;
  }catch(e){ el.innerHTML='<span class="error-msg">'+esc(e.message)+'</span>'; }
}
function openFpModal(data){
  document.getElementById('fpModalTitle').textContent = data ? 'Cihaz Profilini Düzenle' : 'Yeni Cihaz Profili';
  document.getElementById('editFpId').value = data ? data.id : '';
  document.getElementById('fpName').value = data ? data.name : '';
  document.getElementById('fpCity').value = data ? data.city : '';
  document.getElementById('fpCpuCores').value = data ? data.cpu_cores : 8;
  document.getElementById('fpMemory').value = data ? data.memory : 8;
  document.getElementById('fpGpu').value = data ? data.gpu : '';
  document.getElementById('fpScreen').value = data ? data.screen : '360x780';
  document.getElementById('fpLat').value = data ? data.latitude : '41.0082';
  document.getElementById('fpLon').value = data ? data.longitude : '28.9784';
  document.getElementById('fpTzOffset').value = data ? data.timezone_offset : -180;
  document.getElementById('fpModal').classList.add('show');
}
function closeFpModal(){ document.getElementById('fpModal').classList.remove('show'); }
async function saveFp(){
  const id = document.getElementById('editFpId').value;
  const body = {
    name: document.getElementById('fpName').value.trim(),
    city: document.getElementById('fpCity').value.trim(),
    cpu_cores: parseInt(document.getElementById('fpCpuCores').value)||8,
    memory: parseInt(document.getElementById('fpMemory').value)||8,
    gpu: document.getElementById('fpGpu').value.trim(),
    screen: document.getElementById('fpScreen').value.trim(),
    latitude: parseFloat(document.getElementById('fpLat').value)||41.0082,
    longitude: parseFloat(document.getElementById('fpLon').value)||28.9784,
    timezone_offset: parseInt(document.getElementById('fpTzOffset').value)||-180,
  };
  if(!body.name){ alert('Cihaz adı gerekli'); return; }
  try{
    let res;
    if(id){
      res = await apiFetch('/api/fingerprints/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    } else {
      res = await apiFetch('/api/fingerprints',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    }
    if(!res.ok){ alert(res.data.error||'Hata'); return; }
    closeFpModal(); loadFingerprints();
  }catch(e){ alert('Hata: '+e.message); }
}

// === DEVICES ===
async function loadDevices(){
  const el = document.getElementById('devicesTable');
  try{
    const res = await apiFetch('/api/devices');
    const list = res.data;
    if(!Array.isArray(list)||!list.length){ el.innerHTML='<span style="color:var(--muted)">Henüz cihaz yok</span>'; return; }
    let html='<div class="table-wrap"><table><thead><tr><th>Cihaz</th><th>Durum</th><th>Mesaj</th><th>Son Kullanıcı</th><th>Güncelleme</th><th>İşlem</th></tr></thead><tbody>';
    list.forEach(d=>{
      const payload=encodeURIComponent(JSON.stringify(d));
      html+=`<tr><td><b>${esc(d.device_name)}</b></td><td>${esc(d.status)}</td>
        <td>${esc(d.message||'')}</td><td class="email-cell">${esc(d.last_user_email||'-')}</td>
        <td>${esc((d.updated_at||'').slice(0,19))}</td>
        <td><button class="sm" data-action="edit-device" data-payload="${payload}">Düzenle</button>
        <button class="sm danger" data-action="delete-device" data-name="${esc(d.device_name)}">Sil</button></td></tr>`;
    });
    html+='</tbody></table></div>';
    el.innerHTML=html;
  }catch(e){ el.innerHTML='<span class="error-msg">'+esc(e.message)+'</span>'; }
}
function openDeviceEdit(d){
  document.getElementById('editDeviceName').value = d.device_name || '';
  document.getElementById('devNameInput').value = d.device_name || '';
  document.getElementById('devStatusInput').value = d.status || '';
  document.getElementById('devMessageInput').value = d.message || '';
  document.getElementById('devLastUserInput').value = d.last_user_email || '';
  document.getElementById('devClearLastUser').checked = false;
  document.getElementById('deviceModal').classList.add('show');
}
function closeDeviceModal(){ document.getElementById('deviceModal').classList.remove('show'); }
async function saveDevice(){
  const name = document.getElementById('editDeviceName').value;
  if(!name){ alert('Cihaz adı yok'); return; }
  const clear = document.getElementById('devClearLastUser').checked;
  const body = {
    status: document.getElementById('devStatusInput').value.trim(),
    message: document.getElementById('devMessageInput').value.trim(),
  };
  if(clear){
    body.clear_last_user = true;
  } else {
    body.last_user_email = document.getElementById('devLastUserInput').value.trim();
  }
  try{
    const res = await apiFetch('/api/devices/'+encodeURIComponent(name),{
      method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
    });
    if(!res.ok){ alert(res.data.error||'Hata'); return; }
    closeDeviceModal(); loadDevices();
  }catch(e){ alert('Hata: '+e.message); }
}
async function deleteDevice(name){
  if(!confirm('Cihaz silinsin mi?\n'+name)) return;
  try{
    const r = await apiFetch('/api/devices/'+encodeURIComponent(name),{method:'DELETE'});
    if(!r.ok){ alert(r.data.error||'Hata'); return; }
    loadDevices();
  }catch(e){ alert('Hata: '+e.message); }
}

// === LOGS ===
async function loadLogs(){
  const el = document.getElementById('logsTable');
  const email = document.getElementById('filterEmail').value.trim();
  const device = document.getElementById('filterDevice').value.trim();
  const params = new URLSearchParams({limit:300});
  if(email) params.set('email',email);
  if(device) params.set('device_name',device);
  try{
    const res = await apiFetch('/api/task_logs?'+params.toString());
    const list = res.data;
    if(!Array.isArray(list)||!list.length){ el.innerHTML='<span style="color:var(--muted)">Kayıt yok</span>'; return; }
    let html='<div class="table-wrap"><table><thead><tr><th>Tarih</th><th>Cihaz</th><th>E-posta</th><th>Tip</th><th>Task ID</th><th>Amount</th><th>Süre</th><th>Durum</th><th>Puan</th></tr></thead><tbody>';
    list.forEach(l=>{
      const dur=l.duration!=null?Number(l.duration).toFixed(1):'-';
      const amt=l.amount!=null?Number(l.amount).toFixed(2):'-';
      const pts=l.points!=null?Number(l.points).toFixed(2):'-';
      html+=`<tr><td>${esc((l.created_at||'').slice(0,19))}</td><td>${esc(l.device_name||'')}</td>
        <td class="email-cell">${esc(l.email||'')}</td>
        <td><span class="badge type-${esc(l.task_type||'')}">${esc(l.task_type||'')}</span></td>
        <td>${esc(l.task_id||'')}</td><td>${amt}</td><td>${dur}</td>
        <td><span class="badge ${esc(l.status||'')}">${esc(l.status||'')}</span></td><td>${pts}</td></tr>`;
    });
    html+='</tbody></table></div>';
    el.innerHTML=html;
  }catch(e){ el.innerHTML='<span class="error-msg">'+esc(e.message)+'</span>'; }
}
function clearFilters(){ document.getElementById('filterEmail').value=''; document.getElementById('filterDevice').value=''; loadLogs(); }

// === SETTINGS ===
async function loadSettings(){
  try{
    const res = await apiFetch('/api/settings');
    const d = res.data||{};
    SOL_RATE = Number(d.sol_per_10_points||0);
    document.getElementById('solRateInput').value = d.sol_per_10_points_str||'0.00000000';
    document.getElementById('newAdminUser').value = d.admin_user || 'Admin';
    const badge = document.getElementById('apiKeyStatus');
    if(d.api_key_set){ badge.className='badge ok'; badge.textContent='✓ Tanımlı'; }
    else{ badge.className='badge err'; badge.textContent='Tanımsız'; }
  }catch(e){}
}
async function saveAdminCreds(){
  const u = document.getElementById('newAdminUser').value.trim();
  const p = document.getElementById('newAdminPass').value;
  if(!u || !p){ alert('Kullanıcı adı ve şifre gerekli'); return; }
  try{
    const r = await apiFetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({admin_user:u, admin_password:p})});
    if(!r.ok){ alert(r.data.error||'Hata'); return; }
    document.getElementById('newAdminPass').value = '';
    document.getElementById('adminCredsResult').innerHTML = '<span style="color:var(--green)">✓ Kaydedildi</span>';
  }catch(e){ alert('Hata: '+e.message); }
}
async function saveSolRate(){
  const val = document.getElementById('solRateInput').value.trim();
  if(!val){ alert('Oran girin'); return; }
  try{
    const r = await apiFetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sol_per_10_points:val})});
    if(!r.ok){ alert(r.data.error||'Hata'); return; }
    document.getElementById('solRateResult').textContent='✓ Kaydedildi';
    setTimeout(()=>document.getElementById('solRateResult').textContent='',2500);
    loadSettings(); loadEarnings(); loadAccounts();
  }catch(e){ alert('Hata: '+e.message); }
}
async function saveApiKey(){
  const key = document.getElementById('apiKeyInput').value.trim();
  if(!key || key.length < 6){ alert('En az 6 karakter'); return; }
  try{
    const r = await apiFetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({api_key:key})});
    if(!r.ok){ alert(r.data.error||'Hata'); return; }
    document.getElementById('apiKeyInput').value='';
    loadSettings();
  }catch(e){ alert('Hata: '+e.message); }
}
async function clearApiKey(){
  if(!confirm('API anahtarı kaldırılsın mı?')) return;
  try{
    const r = await apiFetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({api_key:''})});
    if(!r.ok){ alert(r.data.error||'Hata'); return; }
    loadSettings();
  }catch(e){ alert('Hata: '+e.message); }
}

// === DELEGATED ACTIONS ===
document.body.addEventListener('click', ev=>{
  const btn = ev.target.closest('button[data-action]');
  if(!btn) return;
  const action = btn.getAttribute('data-action');
  if(action==='edit-account') openAccountEdit(JSON.parse(decodeURIComponent(btn.getAttribute('data-payload'))));
  else if(action==='delete-account') deleteAccount(Number(btn.getAttribute('data-id')), btn.getAttribute('data-email')||'');
  else if(action==='edit-fp') openFpModal(JSON.parse(decodeURIComponent(btn.getAttribute('data-payload'))));
  else if(action==='delete-fp'){
    const id = Number(btn.getAttribute('data-id'));
    const name = btn.getAttribute('data-name');
    if(confirm('Profil silinsin mi?\n'+name)){
      apiFetch('/api/fingerprints/'+id,{method:'DELETE'}).then(()=>{ loadFingerprints(); loadAccounts(); });
    }
  }
  else if(action==='edit-device') openDeviceEdit(JSON.parse(decodeURIComponent(btn.getAttribute('data-payload'))));
  else if(action==='delete-device') deleteDevice(btn.getAttribute('data-name')||'');
});
['accountModal','fpModal','deviceModal'].forEach(id=>{
  const el = document.getElementById(id);
  if(el) el.addEventListener('click', e=>{ if(e.target.id===id) el.classList.remove('show'); });
});

(async function init(){ await loadSettings(); loadStats(); loadEarnings(); })();
setInterval(()=>{
  if(document.getElementById('view-dashboard').classList.contains('active')){ loadStats(); loadEarnings(); }
  if(document.getElementById('view-devices').classList.contains('active')) loadDevices();
  if(document.getElementById('view-logs').classList.contains('active')) loadLogs();
}, 10000);
</script>
</body>
</html>
"""


@app.route("/")
@login_required
def dashboard():
    username = session.get("username", "Admin")
    html = DASHBOARD_HTML.replace("__USERNAME__", username)
    return Response(html, mimetype="text/html; charset=utf-8")


# ============================================================
# FINGERPRINT API
# ============================================================
@app.route("/api/fingerprints", methods=["GET"])
@login_required
def fingerprints_list():
    return jsonify(list_fingerprints())

@app.route("/api/fingerprints", methods=["POST"])
@login_required
def fingerprints_add():
    data = request.get_json(force=True, silent=True) or {}
    if not data.get("name"):
        return jsonify({"ok": False, "error": "name gerekli"}), 400
    fp_id = add_fingerprint(data)
    return jsonify({"ok": True, "id": fp_id})

@app.route("/api/fingerprints/<int:fp_id>", methods=["PUT"])
@login_required
def fingerprints_update(fp_id):
    data = request.get_json(force=True, silent=True) or {}
    if not update_fingerprint(fp_id, data):
        return jsonify({"ok": False, "error": "Profil bulunamadı veya güncellenecek alan yok"}), 404
    return jsonify({"ok": True})

@app.route("/api/fingerprints/<int:fp_id>", methods=["DELETE"])
@login_required
def fingerprints_delete(fp_id):
    n = delete_fingerprint(fp_id)
    if n == 0:
        return jsonify({"ok": False, "error": "Profil bulunamadı"}), 404
    return jsonify({"ok": True, "message": "Profil silindi"})

@app.route("/api/accounts/<int:account_id>/fingerprint", methods=["PUT"])
@login_required
def assign_fingerprint(account_id):
    data = request.get_json(force=True, silent=True) or {}
    fp_id = data.get("fingerprint_id")
    if fp_id is not None:
        fp_id = int(fp_id)
        if not get_fingerprint(fp_id):
            return jsonify({"ok": False, "error": "Fingerprint bulunamadı"}), 404
    if not assign_fingerprint_to_account(account_id, fp_id):
        return jsonify({"ok": False, "error": "Hesap bulunamadı"}), 404
    return jsonify({"ok": True})


# ============================================================
# GENEL API
# ============================================================
@app.route("/api/health")
def health():
    return jsonify({"ok": True, "service": "limefaucet-api"})

@app.route("/api/stats")
@login_required
def stats():
    return jsonify(count_by_status())

@app.route("/api/debug/db")
@login_required
def debug_db():
    from database import db_session
    with db_session() as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM accounts GROUP BY status"
        ).fetchall()
        by_status = {r["status"]: r["cnt"] for r in rows}
        total = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        weird = conn.execute(
            "SELECT id, email, status FROM accounts "
            "WHERE status IS NULL OR status NOT IN ('available','assigned','used')"
        ).fetchall()
        sample = conn.execute(
            "SELECT id, email, status FROM accounts ORDER BY id DESC LIMIT 25"
        ).fetchall()
    return jsonify({
        "total_in_db": total,
        "by_status": by_status,
        "problematic_accounts": [dict(r) for r in weird],
        "latest_25": [dict(r) for r in sample],
    })

@app.route("/api/task_log_stats")
@login_required
def task_log_stats_endpoint():
    return jsonify(task_log_stats())

@app.route("/api/accounts")
@login_required
def accounts_list():
    return jsonify(list_accounts(request.args.get("limit", 500, type=int)))

@app.route("/api/accounts", methods=["POST"])
@login_required
def accounts_add():
    data = request.get_json(force=True, silent=True) or {}
    email = (data.get("email") or "").strip()
    if not email:
        return jsonify({"ok": False, "error": "email gerekli"}), 400
    try:
        ok = add_account(email, data.get("notes", ""))
        if ok:
            return jsonify({"ok": True, "message": f"{email} eklendi"})
        return jsonify({"ok": False, "error": "Bu e-posta zaten var"}), 409
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400

@app.route("/api/accounts/bulk", methods=["POST"])
@login_required
def accounts_bulk():
    data = request.get_json(force=True, silent=True) or {}
    raw = data.get("emails") or ""

    if isinstance(raw, list):
        emails = [str(x) for x in raw]
    else:
        emails = []
        for line in str(raw).splitlines():
            for part in line.replace(";", ",").split(","):
                part = part.strip()
                if part:
                    emails.append(part)

    result = add_accounts_bulk(emails)
    added_count = len(result["added"])
    skipped_count = len(result["skipped"])

    msg = f"{added_count} hesap eklendi"
    if skipped_count:
        msg += f", {skipped_count} atlandı"

    return jsonify({
        "ok": True,
        "message": msg,
        "added": added_count,
        "skipped": skipped_count,
        "added_emails": result["added"],
        "skipped_details": result["skipped"],
        "total_input": result["total_input"],
        "total_in_db": total_accounts(),
    })

@app.route("/api/accounts/<int:account_id>", methods=["PUT"])
@login_required
def accounts_update(account_id):
    data = request.get_json(force=True, silent=True) or {}
    status = data.get("status"); notes = data.get("notes"); email = data.get("email")
    rp = data.get("points"); points = None
    if rp is not None:
        try:
            points = float(rp) if rp != "" else 0.0
        except (ValueError, TypeError):
            return jsonify({"ok": False, "error": "geçersiz points"}), 400
    if status is not None and status not in ("available", "assigned", "used"):
        return jsonify({"ok": False, "error": "status available|assigned|used"}), 400
    if not update_account(account_id, status=status, notes=notes, email=email, points=points):
        return jsonify({"ok": False, "error": "Hesap bulunamadı"}), 404
    return jsonify({"ok": True, "message": f"Hesap #{account_id} güncellendi"})

@app.route("/api/accounts/<int:account_id>", methods=["DELETE"])
@login_required
def accounts_delete(account_id):
    if delete_account(account_id) == 0:
        return jsonify({"ok": False, "error": "Hesap bulunamadı"}), 404
    return jsonify({"ok": True, "message": f"Hesap #{account_id} silindi"})

@app.route("/api/devices")
@login_required
def devices_list():
    return jsonify(list_devices())

@app.route("/api/devices/<path:device_name>", methods=["PUT"])
@login_required
def devices_update(device_name):
    data = request.get_json(force=True, silent=True) or {}
    if not update_device(device_name,
        status=data.get("status"), message=data.get("message"),
        last_user_email=data.get("last_user_email"),
        clear_last_user=bool(data.get("clear_last_user"))):
        return jsonify({"ok": False, "error": "Cihaz bulunamadı"}), 404
    return jsonify({"ok": True, "message": f"{device_name} güncellendi"})

@app.route("/api/devices/<path:device_name>", methods=["DELETE"])
@login_required
def devices_delete(device_name):
    if delete_device(device_name) == 0:
        return jsonify({"ok": False, "error": "Cihaz bulunamadı"}), 404
    return jsonify({"ok": True, "message": f"{device_name} silindi"})

@app.route("/api/reset_assigned", methods=["POST"])
@login_required
def reset_assigned():
    n = reset_assigned_accounts()
    return jsonify({"ok": True, "message": f"{n} adet takılı hesap kurtarıldı"})

@app.route("/api/reset_used", methods=["POST"])
@login_required
def reset_used():
    n = reset_used_accounts()
    return jsonify({"ok": True, "message": f"{n} adet kullanılmış hesap başa döndürüldü"})

@app.route("/api/settings", methods=["GET"])
@login_required
def settings_get():
    rate = get_sol_rate()
    return jsonify({
        "ok": True,
        "sol_per_10_points": rate,
        "sol_per_10_points_str": f"{rate:.8f}",
        "api_key_set": bool(get_api_key_hash()),
        "admin_user": get_admin_user(),
    })

@app.route("/api/settings", methods=["POST"])
@login_required
def settings_set():
    data = request.get_json(force=True, silent=True) or {}
    if "sol_per_10_points" in data:
        try:
            set_sol_rate(data["sol_per_10_points"])
        except ValueError as e:
            return jsonify({"ok": False, "error": str(e)}), 400
    if "api_key" in data:
        new_key = (data["api_key"] or "").strip()
        if new_key:
            set_api_key_hash(hashlib.sha256(new_key.encode("utf-8")).hexdigest())
        else:
            set_api_key_hash("")
    new_user = data.get("admin_user")
    new_pass = data.get("admin_password")
    if new_user is not None or new_pass is not None:
        user_to_set = (new_user or "").strip() or None
        hash_to_set = None
        if new_pass:
            if len(new_pass) < 4:
                return jsonify({"ok": False, "error": "Admin şifresi en az 4 karakter olmalı"}), 400
            hash_to_set = hashlib.sha256(new_pass.encode("utf-8")).hexdigest()
        set_admin_credentials(username=user_to_set, password_hash=hash_to_set)
    return jsonify({
        "ok": True,
        "sol_per_10_points": get_sol_rate(),
        "api_key_set": bool(get_api_key_hash()),
        "admin_user": get_admin_user(),
    })

@app.route("/api/earnings")
@login_required
def api_earnings():
    year    = request.args.get("year", type=int)
    month   = request.args.get("month", type=int)
    day_str = (request.args.get("date") or "").strip() or None

    summary = get_earnings_summary(day_str)
    summary["charts"] = build_charts(year, month, day_str)
    return jsonify(summary)

@app.route("/api/task_logs", methods=["GET"])
@login_required
def task_logs_list():
    return jsonify(list_task_logs(
        limit=request.args.get("limit", 200, type=int),
        device_name=request.args.get("device_name"),
        email=request.args.get("email"),
    ))

# ============================================================
# BOT ENDPOINT'LERİ
# ============================================================
@app.route("/api/status/<path:device_name>", methods=["GET"])
@api_key_required
def status_get(device_name):
    st = get_device_status(device_name)
    if not st or not st.get("status"):
        set_device_status(device_name, "idle", message="otomatik_olusturuldu")
        st = get_device_status(device_name)
    simple = st.get("status") or "idle"
    return jsonify({"device_name": device_name, "status": simple,
                    "message": st.get("message") or "",
                    "last_user_email": st.get("last_user_email"),
                    "updated_at": st.get("updated_at"), "text": simple})

@app.route("/api/status/<path:device_name>", methods=["POST"])
@api_key_required
def status_set(device_name):
    data = request.get_json(force=True, silent=True) or {}
    status = (data.get("status") or data.get("text") or "").strip()
    if not status:
        status = (request.form.get("status") or request.form.get("text") or "").strip()
    if not status:
        return jsonify({"ok": False, "error": "status gerekli"}), 400
    email = data.get("email")
    set_device_status(device_name, status, message=data.get("message", ""), last_user_email=email)

    if status.lower().startswith("görevler bitti"):
        st = get_device_status(device_name)
        last_email = st.get("last_user_email")
        if last_email:
            try:
                mark_account_used(last_email, device_name)
                next_acc = get_next_available_account(device_name)
                if next_acc:
                    set_device_status(device_name, "görevler bitti",
                                      message="görevler bitti, sıradaki atandı",
                                      last_user_email=next_acc["email"])
                else:
                    set_device_status(device_name, "görevler bitti",
                                      message="görevler bitti, müsait hesap yok")
            except Exception as e:
                print(f"[API] assign next err: {e}")
    return jsonify({"ok": True, "device_name": device_name, "status": status})

@app.route("/api/next_user/<path:device_name>", methods=["GET"])
@api_key_required
def next_user(device_name):
    acc = get_next_available_account(device_name)
    if not acc:
        return jsonify({"ok": False, "error": "Müsait hesap kalmadı"}), 404
    set_device_status(device_name, "kullanıcı atandı", last_user_email=acc["email"])
    fp = get_fingerprint_for_account(acc["id"])
    return jsonify({"ok": True, "email": acc["email"], "id": acc["id"], "fingerprint": fp})

@app.route("/api/mark_used", methods=["POST"])
@api_key_required
def mark_used():
    data = request.get_json(force=True, silent=True) or {}
    email = (data.get("email") or "").strip()
    device = (data.get("device_name") or "").strip()
    if not email:
        return jsonify({"ok": False, "error": "email gerekli"}), 400
    mark_account_used(email, device or "unknown")
    return jsonify({"ok": True})

@app.route("/api/points", methods=["POST"])
@api_key_required
def points_add():
    data = request.get_json(force=True, silent=True) or {}
    email = (data.get("email") or "").strip()
    device = (data.get("device_name") or "").strip()
    try:
        points = float(data.get("points", 0))
    except (ValueError, TypeError):
        return jsonify({"ok": False, "error": "geçersiz points"}), 400
    if not email:
        return jsonify({"ok": False, "error": "email gerekli"}), 400
    if points < 0:
        return jsonify({"ok": False, "error": "points negatif olamaz"}), 400
    sol = add_points(email, points, device)
    return jsonify({"ok": True, "email": email, "points": points,
                    "sol_amount": round(sol, 8),
                    "sol_per_10_points": get_sol_rate()})

@app.route("/api/task_logs", methods=["POST"])
@api_key_required
def task_logs_add():
    data = request.get_json(force=True, silent=True) or {}
    email = (data.get("email") or "").strip()
    if not email:
        return jsonify({"ok": False, "error": "email gerekli"}), 400
    try:
        log_id = add_task_log(
            email=email,
            device_name=(data.get("device_name") or "").strip(),
            task_id=data.get("task_id"),
            task_type=data.get("task_type"),
            amount=data.get("amount"),
            duration=data.get("duration"),
            source=data.get("source"),
            status=data.get("status"),
            points=data.get("points"),
            attempt_id=data.get("attempt_id") or "",
            report_id=data.get("report_id") or "",
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500
    return jsonify({"ok": True, "id": log_id})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print("=" * 55)
    print("LimeFaucet API v7 başlatıldı (Bulk fix + Device edit + Debug)")
    print(f"Yerel adres : http://127.0.0.1:{port}")
    print(f"Admin       : {get_admin_user()} / 1968Hram")
    print("=" * 55)
    app.run(host="0.0.0.0", port=port, debug=False)