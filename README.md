<p align="center">
  <img src="img/banner.png" alt="ZoneLimeFaucet V26" width="100%">
</p>

# 🍋 ZoneLimeFaucet V26

> Çoklu Gmail hesabıyla **LimeFaucet** üzerinde otomatik görev yapıp puan toplayan, kazanılan puanları **her Gmail'e ait FaucetPay.io hesabına** aktaran ve tüm süreci **uzaktan yönetilen bir panelden** takip etmeyi sağlayan otomasyon sistemi.

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)
![Flask](https://img.shields.io/badge/Flask-3.x-black?logo=flask)
![SQLite](https://img.shields.io/badge/SQLite-3.x-003B57?logo=sqlite)
![Platform](https://img.shields.io/badge/Platform-PC%20%2B%20Android-green)
![Version](https://img.shields.io/badge/Version-V26-orange)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## 📚 İçindekiler

- [1. Proje Nedir?](#1-proje-nedir)
- [2. Mimari ve Dağıtım Senaryoları](#2-mimari-ve-dağıtım-senaryoları)
- [3. FaucetPay.io Entegrasyonu (Zorunlu Önkoşul)](#3-faucetpayio-entegrasyonu-zorunlu-önkoşul)
- [4. Uçak Modu ve IP Yenileme](#4-uçak-modu-ve-ip-yenileme)
- [5. Dosyaların Detaylı Açıklaması](#5-dosyaların-detaylı-açıklaması)
- [6. Veri Akışı](#6-veri-akışı)
- [7. Kurulum Rehberi](#7-kurulum-rehberi)
- [8. Ağ Erişimi — Statik IP ve Tünelleme](#8-ağ-erişimi--statik-ip-ve-tünelleme)
- [9. MacroDroid Macro Kurulumu](#9-macrodroid-macro-kurulumu)
- [10. Günlük Kullanım](#10-günlük-kullanım)
- [11. Sorun Giderme](#11-sorun-giderme)
- [12. Güvenlik](#12-güvenlik)
- [13. Klasör Yapısı](#13-klasör-yapısı)
- [14. Lisans](#14-lisans)

---

## 1. Proje Nedir?

**LimeFaucet**, YouTube izlenme/beğenme/abone görevleri karşılığı puan veren bir faucet sitesidir. Bu proje, **birden çok Gmail hesabıyla otomatik görev yapıp puan toplayan**, kazanılan puanları **her Gmail'e ait FaucetPay.io hesabına** aktaran ve hepsini **uzaktan yönetilen bir panelden** takip etmeyi sağlayan otomasyon sistemidir.

| Bileşen | Nerede Çalışır | Görev |
|---|---|---|
| **Flask API + Panel** (`app.py`) | **PC** veya **VPS** (asla telefon değil) | Web paneli + REST API. Her şeyin merkezi. SQLite DB burada tutulur. |
| **SQLite** (`database.py` + `limefaucet.db`) | Flask ile aynı yerde (PC/VPS) | Tüm veri: hesaplar, fingerprint'ler, loglar, puanlar, ayarlar. |
| **Bot** (`den17.py`) | **Termux** (telefon) | Flask'tan hesap + fingerprint alır, LimeFaucet'e login olur, görev yapar, puanı Flask'a yazar. |
| **MacroDroid** | **Telefon** (Android uygulama) | Bot döngüsünü tetikler, uçak modu ile IP yeniler, ileride YouTube UI otomasyonu yapar. |
| **FaucetPay.io hesapları** | **faucetpay.io** (dış servis) | **Zorunlu önkoşul.** Her Gmail için ayrı hesap. LimeFaucet'ten kazanılan puanlar doğrudan buraya transfer olur. |

> **🔑 EN KRİTİK ÖNKOŞUL — FaucetPay.io hesabı:** Her Gmail hesabının **kendine ait, aynı Gmail adresiyle açılmış bir FaucetPay.io hesabı olmak zorundadır.** LimeFaucet'te görev tamamlandığında kazanılan puanlar **doğrudan o Gmail'e bağlı FaucetPay.io hesabına transfer olur.** FaucetPay.io hesabı olmayan veya farklı bir e-postayla açılmış FaucetPay hesabına sahip Gmail'ler için **kazanılan puanlar kaybolur** (site iade etmez). Detaylar [Bölüm 3](#3-faucetpayio-entegrasyonu-zorunlu-önkoşul).

> **🔒 Değişmez kural:** Flask + panel **her zaman PC veya VPS'te** çalışır. Telefonda **sadece** Termux (bot) ve MacroDroid bulunur. Telefondaki bot, Flask'a `localhost` ile **ulaşamaz** — ya PC'nin LAN IP'sini ya da bir tünel URL'sini kullanmak zorundadır. Detaylar [Bölüm 8](#8-ağ-erişimi--statik-ip-ve-tünelleme).

---

## 2. Mimari ve Dağıtım Senaryoları

Sistem **iki zorunlu katmandan** oluşur:

- **PC/VPS katmanı:** Flask + panel + SQLite
- **Telefon katmanı:** Termux (bot) + MacroDroid

Her iki senaryoda da **FaucetPay.io hesap eşleştirmesi** (bkz. [Bölüm 3](#3-faucetpayio-entegrasyonu-zorunlu-önkoşul)) zorunludur.

### Senaryo B — Flask PC'de, Bot + MacroDroid telefonda (önerilen)

Flask **PC'de** çalışır. Telefon (Termux + MacroDroid) **ağ üzerinden** PC'ye bağlanır. Telefon `localhost` diyemez çünkü farklı cihazdır. Bu yüzden:

- **Aynı Wi-Fi ağındaysanız:** PC'nin **LAN statik IP**'sini kullanın (`http://192.168.1.42:5000`).
- **Farklı ağdaysanız / IP sabit değilse:** **Tünelleme** kullanın (cloudflared, ngrok, tailscale). Bkz. [Bölüm 8](#8-ağ-erişimi--statik-ip-ve-tünelleme).

```
┌───────────── PC ─────────────┐       ┌──────── ANDROID TELEFON ────────┐
│  Flask :5000                 │◄──────│  Bot (Termux, den17.py)         │
│  limefaucet.db (SQLite)      │ LAN   │  MacroDroid                     │
│  Admin Panel (tarayıcı)      │ veya  │                                 │
│                              │ tünel │  Base URL:                      │
│                              │◄──────│    http://<PC-LAN-IP>:5000      │
│                              │       │    veya https://xxxx.trycloud…  │
└──────────────────────────────┘       └─────────────────────────────────┘
                                                 │
                                                 │ görev tamamlanınca
                                                 │ LimeFaucet → FaucetPay.io
                                                 ▼
                                       ┌───────────────────────┐
                                       │  faucetpay.io         │
                                       │  (her Gmail için ayrı)│
                                       └───────────────────────┘
```

> ✅ PC daha güçlü, panel her yerden açılır. ✅ Uçak modu telefonun WiFi'sini kesse bile Flask PC'de ayakta kalır. ✅ Telefon ısınmaz/yavaşlamaz. ❌ Ağ yapılandırması gerekir (LAN IP veya tünel).

### Senaryo C — Flask VPS/bulutta, Bot + MacroDroid telefonda

Flask bir VPS'te çalışır. Telefon internet üzerinden bağlanır. En sağlam ama en pahalı senaryo.

```
┌────────────── VPS ──────────────┐    ┌──── ANDROID TELEFON ─────┐
│  Flask :5000 (public)           │◄───│  Bot + MacroDroid        │
│  limefaucet.db (SQLite)         │WAN │                          │
│  nginx + SSL (https)            │    │  Base URL:               │
│                                 │    │    https://zone.example  │
└─────────────────────────────────┘    └──────────────────────────┘
```

> ✅ 7/24 kesintisiz, telefon uyusa bile Flask ayakta. ✅ Panel her yerden HTTPS ile açılır. ❌ Ücretli VPS + domain/SSL gerekir.

> **⚠️ KRİTİK:** Telefon `127.0.0.1` / `localhost` adresini **sadece kendi içindeki** servislere çözebilir. Flask telefonda **çalışmadığı** için bot ve MacroDroid **asla `localhost` yazmayacak**. Ya **PC/VPS LAN-IP/WAN-IP** (`http://192.168.x.x:5000`, `http://203.0.113.10:5000`) ya da **tünelleme URL**'si (`https://xxxx.ngrok-free.app`, `https://xxxx.trycloudflare.com`, `https://zone.example.com`) kullanılacak. Detaylar [Bölüm 8](#8-ağ-erişimi--statik-ip-ve-tünelleme).

---

## 3. FaucetPay.io Entegrasyonu (Zorunlu Önkoşul)

> **Bu bölüm, sistemin çalışması için en temel önkoşuldur.** FaucetPay.io hesabı olmayan Gmail'ler için sistem **çalışır ama kazandığın puanlar kaybolur.**

### 3.1 Hesap Yapısı: 1 Gmail = 1 FaucetPay.io = 1 LimeFaucet

Bu sistemde **üçlü bir eşleştirme** zorunludur:

| Hesap | Açılış Adresi | Rol |
|---|---|---|
| **Gmail** | accounts.google.com | Ana kimlik. Tek bir kişiye ait e-posta. |
| **FaucetPay.io** | faucetpay.io | **Aynı Gmail adresiyle** açılmış mikropayment/kripto cüzdanı. Kazanılan puanların aktarıldığı yer. |
| **LimeFaucet** | limefaucet.com | Aynı Gmail ile login olunan görev sitesi. Payout adresi = aynı Gmail'in FaucetPay.io e-postası. |

**Kesin kural:** Her Gmail için **ayrı bir FaucetPay.io hesabı** açılacak. **Aynı FaucetPay.io hesabını birden çok Gmail'e bağlamak yasaktır** — LimeFaucet ve FaucetPay anti-fraud sistemleri bunu tespit eder ve hesapları banlar.

### 3.2 Transfer Akışı — Puanlar Nereye Gidiyor?

1. `den17.py` bir Gmail ile LimeFaucet'e login olur (gerekirse hesabı otomatik oluşturur).
2. `available` görevleri çeker → `start` → bekle → `complete` yapar.
3. Her `complete` yanıtı `earned` + `currencySymbol` döner (ör. `0.00015 USD`).
4. Bu tutar **LimeFaucet'te o Gmail hesabının USD bakiyesine** eklenir.
5. LimeFaucet, hesabın **payout ayarında tanımlı olan FaucetPay.io e-posta adresine** — ki bu **o Gmail'in kendi e-posta adresidir** — transferi başlatır.
6. Transfer LimeFaucet tarafında **otomatik** (bakiye eşiği aşılınca) veya **manuel** (Dashboard → Withdraw) olabilir; site politikasına bağlıdır. Bu sistem otomatik transfer **yapmaz** — site tarafında gerçekleşir.
7. FaucetPay.io'da biriken bakiye, kripto olarak (SOL, USDT, BTC, TRX vs.) dış cüzdana çekilebilir.

> **💡 Önemli:** `den17.py` sadece görevleri yapar ve **kazanılan tutarı Flask paneline kaydeder**. Gerçek puan transferi **LimeFaucet ↔ FaucetPay.io** arasında, LimeFaucet'in kendi ödeme sistemi tarafından gerçekleştirilir. Bizim sistemimiz sadece izler ve raporlar.

### 3.3 Önkoşul Kontrol Listesi (Her Gmail için)

Her hesabı `seed_example.py` veya panelden sisteme eklemeden **önce** bu listeyi tamamla:

- [ ] **Gmail** hesabı açık ve erişilebilir mi?
- [ ] **Aynı Gmail adresiyle** `faucetpay.io`'da hesap açıldı mı? (Register → aynı e-posta)
- [ ] FaucetPay.io hesabında **e-posta doğrulaması** yapıldı mı?
- [ ] (Önerilir) FaucetPay.io'da **2FA** açık mı?
- [ ] FaucetPay.io'da **ödeme adresi** (kripto cüzdan adresi) tanımlı mı? (SOL/USDT/BTC vs.)
- [ ] **LimeFaucet**'te aynı Gmail ile kayıt olundu mu? (kod ilk login'de otomatik yapar)
- [ ] LimeFaucet → Dashboard → Settings → **Payout Address** alanına **o Gmail'in FaucetPay.io e-posta adresi** yazıldı mı?
- [ ] FaucetPay.io **minimum çekim limiti** biliyor musun? (ör. 0.00001 SOL)

> **⚠️ Uyarı:** FaucetPay.io hesabı olmadan veya farklı bir e-postayla açılmış FaucetPay hesabıyla çalıştırılan Gmail'ler için LimeFaucet'ten gelen puanlar **kaybolur** (site iade etmez). Bu sistem **FaucetPay.io hesabı açmaz**, sadece mevcut hesapları kullanır.

### 3.4 Neden 1:1 Eşleştirme Zorunlu?

FaucetPay.io, gelen transferleri **alıcı e-posta adresine** göre yönlendirir. LimeFaucet ise ödemeyi **hesabın kayıtlı olduğu e-posta adresine** gönderir. Yani:

- Gmail A → LimeFaucet A → **FaucetPay A** ✅ (doğru)
- Gmail A → LimeFaucet A → FaucetPay B ❌ (yanlış hesaba gider veya reddedilir)
- Gmail A → LimeFaucet B → FaucetPay A ❌ (LimeFaucet'te A hesabı yok)

Ayrıca her iki platformun anti-fraud sistemleri, **aynı FaucetPay adresine gelen çoklu LimeFaucet ödemelerini** de tespit eder. Bu yüzden **her Gmail'in kendi FaucetPay.io hesabı** olmak zorundadır.

---

## 4. Uçak Modu ve IP Yenileme

Faucet siteleri genellikle **aynı IP'den çok fazla hesap işlenmesini engeller**. Her yeni hesap öncesi **IP değiştirmek** için telefonun **uçak modu** açılıp kapatılır (mobil veri + WiFi resetlenir, operatör yeni bir IP atar).

### ⚠️ Uçak modunun kritik etkisi

Uçak modu açıldığında **WiFi ve mobil veri kesilir**. Bu sırada:

- **Flask PC'de veya VPS'te çalışmaya devam eder** (telefonun uçak modundan etkilenmez).
- **Telefonun ağ bağlantısı kesilir.** Yani bot `GET /api/status` atamaz, MacroDroid `POST /api/status` atamaz. Telefon Flask'a **ulaşamaz**.
- Tünel kullanılıyorsa (ngrok/cloudflared/tailscale), uçak modu sırasında tünel bağlantısı da kopar. Telefon uçak modundan çıkıp ağa geri bağlanana kadar tünel istemcisi yeniden bağlanana kadar API erişimi yoktur.
- Uçak modu kapandıktan sonra **WiFi/mobil veri geri gelene + tünel bağlantısı yeniden kurulana kadar 10-20 saniye** beklenmelidir.

### ✅ Doğru uçak modu sırası

Uçak modu **her zaman hesap bitiminde, bir sonraki hesabı istemeden hemen önce** yapılmalı. Doğru sıra:

1. Bot bir hesabı bitirir → `POST /api/status "görevler bitti"` atar.
2. MacroDroid (veya sen) **uçak modu aç** → **15 saniye** bekle → **uçak modu kapat**.
3. **WiFi/mobil veri geri gelsin + tünel yeniden bağlansın** diye **20 saniye** bekle.
4. IP değişti mi kontrol et (isteğe bağlı): `curl ifconfig.me`.
5. MacroDroid `POST /api/status "yeni kullanıcı ver"` atar → bot yeni hesabı işler.

> **Yanlış sıra:** Görev işlenirken uçak modunu açmak → bot yarıda kalır, `task_logs`'a "failed" düşer, hesap `assigned` durumda takılır (3 dakika sonra `get_next_available_account` tarafından kurtarılır ama vakit kaybı).

> **Yanlış sıra 2:** Uçak modu kapanır kapanmaz hemen `"yeni kullanıcı ver"` POST'u atmak → telefon ağa henüz bağlanmamış/tünel henüz kurulmamış olur, istek başarısız olur. **En az 20 sn bekleyin.**

> **⚠️ FaucetPay.io etkisi:** Uçak modu sırasında FaucetPay.io hesabına transfer olan puanlar etkilenmez (transfer LimeFaucet tarafında gerçekleşir, telefondan bağımsızdır). Ama **yeni bir görev tamamlanmadığı için yeni transfer de olmaz**.

### Uçak modu MacroDroid ile nasıl yapılır?

MacroDroid'in **"Airplane Mode"** aksiyonu vardır. Aşağıda [Bölüm 9.4](#94--macro-4--uçak-modu-ip-yenileme-opsiyonel--önerilir) örnek macro var. Android 10+ için **"Airplane Mode"** aksiyonu **erişilebilirlik** veya **root** isteyebilir; MacroDroid kurulum sihirbazında gerekli izni ver.

---

## 5. Dosyaların Detaylı Açıklaması

### 5.1 `database.py` — Veri Katmanı

SQLite üzerinden tüm veriyi yönetir. `app.py` bunu import eder; `den17.py` doğrudan import etmez (HTTP API ile konuşur). **Bu dosya PC/VPS'te çalışır** (Flask'ın yanında).

**Temel yapı:**
- `DB_PATH = limefaucet.db` (script yanında — PC/VPS'te)
- `TZ_ISTANBUL = +03:00` — tüm zamanlar Türkiye saatinde
- `db_session()` — context manager (commit/rollback otomatik)
- `init_db()` — tabloları oluşturur:

| Tablo | İçerik |
|---|---|
| `accounts` | email, status (available/assigned/used), assigned_to, assigned_at, used_at, notes, points, fingerprint_id |
| `device_status` | device_name, status, message, last_user_email, updated_at |
| `logs` | cihaz event logları |
| `task_logs` | her görevin detayı (email, task_id, type, amount, duration, status, points, attempt_id, report_id) |
| `settings` | key-value (sol_per_10_points, api_key_hash, admin_user, admin_pass_hash, migration flag'leri) |
| `point_history` | email, device, points, created_at (**grafikler buradan üretilir**) |
| `fingerprints` | user_agent, sec-ch-ua*, canvas_hash, audio_hash, timezone, lat/lon, gpu, screen, memory, cpu_cores |

**Migrasyon / normalizasyon fonksiyonları:**
- `_normalize_timestamps()` — ISO `T` → boşluk
- `_fix_utc_timestamps_to_istanbul()` — eski UTC verileri bir kez +3h kaydırır (`utc_to_istanbul_fixed` flag'i)
- `_seed_fingerprints_for_existing_accounts()` — DB boş + hesap varsa 6 hazır profil (S23, Pixel 7, Xiaomi 13, OnePlus 11, S22, Pixel 6) oluşturur

**Fonksiyon grupları:**

| Grup | Fonksiyonlar |
|---|---|
| Fingerprint CRUD | `add_fingerprint`, `list_fingerprints`, `get_fingerprint`, `update_fingerprint`, `delete_fingerprint`, `assign_fingerprint_to_account`, `get_fingerprint_for_account` |
| Hesap | `add_account`, `add_accounts_bulk`, `list_accounts`, `count_by_status`, `reset_assigned_accounts`, `reset_used_accounts`, `delete_account`, `update_account` |
| Cihaz | `set_device_status`, `get_device_status`, `list_devices`, `update_device`, `delete_device` |
| Sıra | `get_next_available_account(device_name)` — aynı cihaza atanmışı döner, yoksa en eski `available`'ı alır. 3 dakikadan eski `assigned`'ları kurtarır. Tümü `used` ise hepsini `available`'a çevirir. |
| Puan + SOL | `get_sol_rate`, `set_sol_rate`, `add_points` (formül: `sol = (points / 10) * rate`) |
| Kazanç | `get_earnings_summary`, `get_hourly_earnings`, `get_monthly_for_year`, `get_daily_for_month`, `get_chart_earnings`, `build_charts` |
| API Key & Admin | `get/set_api_key_hash`, `get/set_admin_credentials` |
| Görev Log | `add_task_log`, `list_task_logs`, `task_log_stats` |
| Yardımcı | `log_event` — 5 denemeli retry (SQLite lock için) |

---

### 5.2 `app.py` — Flask API + Panel

**Bu dosya PC veya VPS'te çalışır.** Telefonda çalıştırılmaz.

**Dekoratörler:**
- `login_required` — session kontrolü
- `api_key_required` — `X-API-Key` header'ının SHA-256'sını `settings.api_key_hash` ile karşılaştırır (setting boşsa **doğrulama yok**)

**Sayfalar:**

| Method | Path | Açıklama |
|---|---|---|
| GET | `/login` | HTML form |
| POST | `/login` | admin doğrulaması (varsayılan `Admin` / `1968Hram`) |
| GET | `/logout` | session temizle |
| GET | `/` | dashboard HTML (session zorunlu) |

**Dashboard HTML (tek dev string):**
- Sidebar: Ana Sayfa, Gmailler, Cihaz Profilleri, Cihaz Durumları, API Logları, Ayarlar
- Dashboard: 4 stat kartı (Müsait/Atanmış/Kullanılmış/Toplam) + 3 görev stat (Toplam/Tamamlanan/Başarısız) + Kazanç özeti (saatlik/günlük/aylık/toplam + SOL + hesap başı) + 4 Chart.js grafiği (saatlik/günlük/aylık/yıllık)
- **Drill-down:** yıllık sütuna tıkla → aylık; aya tıkla → günlük; güne tıkla → saatlik. `← Bu Yıla/Aya/Bugüne Dön` butonları.
- Gmailler: toplu ekleme textarea'sı + hesap tablosu (email, durum rozeti, fingerprint adı/şehri, assigned, düzenle/sil) + "Assigned'ları Kurtar" / "Used'ları Başa Döndür" butonları
- Cihaz Profilleri: fingerprint listesi + "+ Yeni Profil Ekle" modalı
- Cihaz Durumları: device tablosu + düzenle modalı (status, message, son kullanıcı, temizle checkbox)
- API Logları: email/cihaz filtre + tablo
- Ayarlar: admin şifresi, SOL oranı, API key

**API endpoint'leri (telefondaki bot ve MacroDroid tarafından çağrılır):**

| Method | Path | Ne yapar |
|---|---|---|
| GET | `/api/status/<device>` | Cihaz durumu |
| POST | `/api/status/<device>` | `{status, email, message}` ile güncelle |
| GET | `/api/next_user/<device>` | Sıradaki `available` hesap + fingerprint (`404` = hesap yok) |
| POST | `/api/points` | `{email, device_name, points}` → puan ekle, SOL döndür |
| POST | `/api/task_logs` | Tek görev kaydı |
| GET | `/api/task_logs` | Filtreli listeleme (`email`, `device_name`) |
| GET | `/api/task_log_stats` | Toplam/tamamlanan/başarısız sayıları |
| GET | `/api/accounts` | Hesap listesi (fingerprint JOIN'li) |
| POST | `/api/accounts/bulk` | Toplu ekleme (`{emails: "..."}`) |
| PUT | `/api/accounts/<id>` | Güncelle (email, status, points, notes) |
| DELETE | `/api/accounts/<id>` | Sil |
| PUT | `/api/accounts/<id>/fingerprint` | `{fingerprint_id}` ata (null = kaldır) |
| POST | `/api/reset_assigned` | Tüm assigned'ları available yap |
| POST | `/api/reset_used` | Tüm used'ları available yap |
| GET | `/api/fingerprints` | Fingerprint listesi |
| POST | `/api/fingerprints` | Yeni fingerprint |
| GET/PUT/DELETE | `/api/fingerprints/<id>` | Tek fingerprint |
| GET | `/api/devices` | Cihaz listesi |
| PUT | `/api/devices/<name>` | Güncelle |
| DELETE | `/api/devices/<name>` | Sil |
| GET | `/api/logs` | Genel event logları |
| GET | `/api/stats` | `count_by_status()` |
| GET | `/api/earnings` | `?year=&month=&date=` — özet + grafikler |
| GET/POST | `/api/settings/sol_rate` | SOL oranı oku/yaz |
| GET/POST | `/api/settings/api_key` | API key oku/yaz |
| POST | `/api/settings/admin` | Admin creds güncelle |

> **Not:** API key set edildiyse telefonda çalışan bot/MacroDroid isteklerinde `X-API-Key` **zorunlu**.

**CORS:** Her origin'e açık (telefondan ve tarayıcıdan erişim için). `ngrok-skip-browser-warning` header'ı allowlist'te.

**Timezone:** `os.environ['TZ']='Europe/Istanbul'` + `time.tzset()` (Linux/macOS'ta tam çalışır; Windows'ta zaten `localtime` kullanılır).

**Bind:** `app.run(host="0.0.0.0", port=5000)` — LAN'dan ve tünelden erişebilmek için `0.0.0.0` **şart**. `127.0.0.1` yaparsan telefon bağlanamaz.

---

### 5.3 `den17.py` — Bot İstemcisi

**Bu dosya Termux'ta (telefonda) çalışır.** Flask'ın adresini kullanıcıdan sorar (LAN IP veya tünel URL).

**Sabitler:**
- `AVISO_BASE_URL = "https://aviso.bz/api/v1"`
- `LIME_BASE_URL = "https://limefaucet.com"`
- `SITE_TOKEN = "93d1a8b4190645c9a7e5df475963627a"`
- `ENABLE_SUB = False` (alt görevler kapalı)
- `FINGERPRINT` fallback (Pixel, Adreno 640, 412x915, 8GB, 8 çekirdek)
- `USER_AGENT` (Chrome 131 Android)
- `SEC_CH_UA*` header'ları

**Logger:** `aviso_bot_YYYYMMDD_HHMMSS.log` — DEBUG dosyaya, INFO ekrana.

**Klavye:** `q` → `stop_event.set()` (Windows ve Linux destekli).

**`AvisoBot` sınıfı — ana metotlar:**

| Metot | Görev |
|---|---|
| `__init__(...)` | `cf_requests.Session(impersonate="chrome131_android")` başlatır, fingerprint uygular |
| `_apply_fingerprint(fp)` | Fallback veya panelden gelen fingerprint'i uygular |
| `warmup()` | `/` GET (Cloudflare cookie) |
| `login()` | `POST /api/auth/login` → `lf_token` cookie (hesap yoksa otomatik oluşturur) |
| `get_me()` | `/api/auth/me` |
| `send_rum(location, referrer, n)` | `/cdn-cgi/rum` beacon |
| `get_youtube_identity()` | `/api/youtube/identity` → api_key, user_hash, user_id, user_sig |
| `identify_aviso()` | `POST aviso.bz/.../identify` (fingerprint ile) |
| `get_available_tasks()` | `available` → ads, like, sub |
| `start_ads/like/sub` | Görev başlat, `attemptId` al |
| `complete_ads/like/sub` | Görevi bitir (**sub: 3 retry, 30 sn arayla**) |
| `logout()` | `/api/auth/logout` + cookie temizliği |
| `_process_task(task)` | start → bekle → complete (ads=duration, like=10 sn, sub=35 sn) |
| `run_once()` | Tam akış |
| `_emit_task_log()` | Callback ile Flask'a log yollar |

> **💡 Puanlar nereye gidiyor?** `complete_*` yanıtlarındaki `earned` değeri, LimeFaucet'teki **o Gmail hesabının USD bakiyesine** eklenir. Bu bakiye, LimeFaucet'teki hesabın **payout ayarında tanımlı olan FaucetPay.io e-posta adresine** — ki bu **o Gmail'in kendisidir** (bkz. [Bölüm 3](#3-faucetpayio-entegrasyonu-zorunlu-önkoşul)) — transfer edilir. `den17.py` bu transferi **yönetmez**; sadece kazanılan tutarı `POST /api/points` ile Flask paneline kaydeder. Gerçek transfer **LimeFaucet ↔ FaucetPay.io** arasında, site tarafında gerçekleşir.

**API yardımcıları:** `api_get_status`, `api_get_next_user`, `api_post_status`, `api_post_points`, `api_post_task_log` — hepsi `X-API-Key` gönderir.

**`main()` akışı:**
1. Sorar: **API Base URL** (PC LAN IP'si veya tünel URL'si — **localhost yazılmaz**), **Cihaz adı**, **API Key**
2. `q` dinleyici başlar
3. Döngü (15 sn):
   - `GET /api/status` hata → 50 sn bekle
   - `"yeni kullanıcı ver"` → `GET /api/next_user` → bot çalıştır → `POST /api/points` → `POST /api/status "görevler bitti"`
   - 15 sn bekle
4. `q` → özet log (başlangıç / bitiş / süre / toplam kazanç)

> **Uçak modu sırasında:** Telefon ağa bağlı olmadığı için `GET /api/status` **başarısız olur** → `den17.py` "Bağlantı kurulamadı, 50 sn sonra tekrar denenecek" yazar. Uçak modu kapanıp ağ geri gelince bot kaldığı yerden devam eder. Bu **normaldir**, hata değildir.

---

### 5.4 `seed_example.py` — Toplu Seed

**PC/VPS'te** çalışır (Flask'ın olduğu yerde). `init_db()` + `add_accounts_bulk(ornek_mailler)`. Panelden "Toplu Ekle" yapabilirsin; bu dosya script tercih edenler için.

> **⚠️ Hatırlatma:** Buraya eklediğin her Gmail'in **kendi FaucetPay.io hesabı** olmalı ve **LimeFaucet payout adresi aynı Gmail** olarak ayarlanmış olmalı. Bkz. [Bölüm 3.3](#33-önkoşul-kontrol-listesi-her-gmail-için).

```python
from database import init_db, add_accounts_bulk

init_db()

ornek_mailler = [
    # "ornek1@gmail.com",   # FaucetPay.io'da aynı e-posta ile hesap açık mı?
    # "ornek2@gmail.com",   # FaucetPay.io'da aynı e-posta ile hesap açık mı?
]

if ornek_mailler:
    n = add_accounts_bulk(ornek_mailler)
    print(f"{n} hesap eklendi.")
```

---

## 6. Veri Akışı

Katmanlar **her zaman iki fiziksel cihaza yayılır**: PC/VPS (Flask) + Telefon (Termux + MacroDroid). FaucetPay.io ise dış servis olarak bu akışın sonunda yer alır.

| Süreç | Konum | İş |
|---|---|---|
| Flask (`python app.py`) | **PC / VPS** | Port 5000'de dinler, panel + API sunar |
| Bot (`python den17.py`) | **Termux (telefon)** | Flask'ı 15 sn'de bir yoklar, iş gelince AvisoBot'u çalıştırır |
| MacroDroid | **Telefon (Android)** | Periyodik `POST /api/status "yeni kullanıcı ver"` + uçak modu |
| LimeFaucet | **limefaucet.com** (dış) | Görevler, USD bakiye, FaucetPay.io'ya transfer |
| FaucetPay.io | **faucetpay.io** (dış) | Her Gmail'in kripto bakiyesi |

### Tam döngü (uçak modu + FaucetPay dahil)

1. MacroDroid → `POST /api/status/{device}` `{"status":"yeni kullanıcı ver"}` (PC'deki Flask'a, LAN IP veya tünel URL'si üzerinden)
2. Bot `GET /api/status` yoklamasında yakalar → `GET /api/next_user` → hesap + fingerprint
3. `AvisoBot.run_once()`: warmup → login → me → RUM → identity1 → RUM → identify → available → her görev start/wait/complete → logout
4. Her görev için `POST /api/task_logs`, kazanç için `POST /api/points`
5. **LimeFaucet'te o Gmail hesabının USD bakiyesine eklenen tutar, hesabın FaucetPay.io e-postasına (yani aynı Gmail) transfer edilmek üzere bekler/otomatik transfer olur** (site politikasına bağlı)
6. Bot → `POST /api/status` `{"status":"görevler bitti"}`
7. **MacroDroid uçak modu aç → 15 sn bekle → uçak modu kapat → WiFi/tünel gelene kadar 20 sn bekle**
8. Yeni IP ile tekrar adım 1'e dön

> **Not:** Uçak modu açıkken telefonun Flask'a erişimi kesilir (PC/VPS'teki Flask çalışmaya devam eder, ama telefon ona ulaşamaz). Bu yüzden uçak modu **sadece hesap bittikten sonra** yapılmalı, görev ortasında değil. FaucetPay.io transferleri ise telefondan bağımsızdır; uçak modundan etkilenmez.

---

## 7. Kurulum Rehberi

### 7.1 PC/VPS — Flask + Panel

#### 7.1.1 Python + Kütüphaneler

**Flask tarafı için gerekli kütüphaneler:**

| Kütüphane | Kullanan | Kurulum |
|---|---|---|
| `flask` | app.py | `pip install flask` |
| `flask-cors` | app.py | `pip install flask-cors` |
| `sqlite3`, `hashlib`, `json`, `os`, `time`, `calendar`, `random`, `contextlib`, `datetime` | database.py, app.py | standart, kurulum yok |

**Tek komut:**
```bash
pip install --upgrade pip
pip install flask flask-cors
```

**Linux/macOS (PC veya VPS):**
```bash
mkdir -p ~/limefaucet && cd ~/limefaucet
nano app.py
nano database.py
nano seed_example.py     # opsiyonel
```

**Windows:**
```cmd
mkdir %USERPROFILE%\limefaucet && cd %USERPROFILE%\limefaucet
notepad app.py
notepad database.py
notepad seed_example.py
```

#### 7.1.2 Flask'ı Başlat

**Linux/macOS:**
```bash
cd ~/limefaucet
python app.py
# arka plan: nohup python app.py > flask.log 2>&1 &
```

**Windows:**
```cmd
cd %USERPROFILE%\limefaucet
python app.py
```

İlk açılışta:
- `limefaucet.db` oluşur (PC/VPS'te)
- Varsayılan admin: **`Admin` / `1968Hram`**
- 6 hazır fingerprint seed edilir (hesap varsa)
- `* Running on http://0.0.0.0:5000`

> **⚠️ `host="0.0.0.0"` şart.** `app.run(host="0.0.0.0", port=5000)` olmalı ki telefon LAN/tünel üzerinden bağlanabilsin. `127.0.0.1` olursa telefon bağlanamaz.

#### 7.1.3 İlk Ayarlar (Panel → Ayarlar)

Panele PC'nin kendi tarayıcısından `http://127.0.0.1:5000` ile gir:

1. **Admin şifresi** değiştir (varsayılanı bırakma!)
2. **Solana oranı**: "10 puan = X SOL" (örn. `0.00001234`)
3. **API Key**: 32+ karakter rastgele string → Kaydet. **Telefondaki bot ve MacroDroid bu key'i kullanacak.**

> API key boşsa panel "doğrulama yok" modunda — **mutlaka set et**.

#### 7.1.4 FaucetPay.io Hesap Eşleştirmesi (HER GMAIL İÇİN ZORUNLU)

Gmail eklemeden **önce** veya **sonra**, her Gmail için FaucetPay.io hesabı olduğundan emin ol. Detaylar [Bölüm 3](#3-faucetpayio-entegrasyonu-zorunlu-önkoşul).

**Her Gmail için kontrol adımları:**

1. **`faucetpay.io`** → Register → **aynı Gmail adresiyle** kayıt ol.
2. FaucetPay.io e-posta doğrulamasını tamamla.
3. (Önerilir) FaucetPay.io'da **2FA** aç.
4. FaucetPay.io'da **kripto ödeme adresi** tanımla (SOL/USDT/BTC vs.).
5. **LimeFaucet**'te o Gmail ile ilk login'i yap (kod otomatik yapar).
6. LimeFaucet → Dashboard → Settings → **Payout Address = o Gmail'in e-posta adresi** olarak ayarla (FaucetPay.io e-posta = Gmail).
7. Panelde (`/` → Gmailler) hesabın `available` olduğundan emin ol.

> **⚠️ Kritik:** FaucetPay.io hesabı olmayan veya **farklı e-posta** ile açılmış FaucetPay hesabına sahip Gmail'ler için görevler çalışır ama kazanılan puanlar **kaybolur**. Bu sistem **FaucetPay.io hesabı açmaz** — manuel açman gerekir.

#### 7.1.5 Gmail Ekleme

- **Panel:** Gmailler → Toplu Ekle textarea
- **Script (PC/VPS):** `seed_example.py` içindeki `ornek_mailler` listesini doldur → `python seed_example.py`

> **Önce FaucetPay.io kontrolü!** Liste hazırlarken her satırın yanına "FaucetPay açık mı?" diye kendine sor. Bkz. [Bölüm 3.3](#33-önkoşul-kontrol-listesi-her-gmail-için).

#### 7.1.6 Fingerprint Ekleme

Panel → **Cihaz Profilleri** → **+ Yeni Profil Ekle**:

| Alan | Örnek |
|---|---|
| Cihaz Adı | Samsung Galaxy S23 |
| Şehir | İstanbul |
| CPU Çekirdek | 8 |
| RAM | 8 |
| GPU | Adreno 740 |
| Ekran | 360x780 |
| Enlem/Boylam | 41.0082 / 28.9784 |
| TZ Offset | -180 |

Hesaba atamak için: Gmailler → Düzenle → **Cihaz Profili** dropdown'ından seç.

#### 7.1.7 Ağ Erişimini Ayarla

Telefondaki bot ve MacroDroid'in Flask'a ulaşabilmesi için **PC'yi ağa aç**. Bunu **Bölüm 8**'de detaylı anlattım — LAN statik IP veya tünel seçeneklerinden birini uygula.

---

### 7.2 Telefon — Termux + MacroDroid

#### 7.2.1 Termux

Termux'u **F-Droid**'den kur (Play Store sürümü eski, önerilmez): https://f-droid.org/en/packages/com.termux/

```bash
pkg update -y && pkg upgrade -y
pkg install -y python git nano wget curl openssl
termux-setup-storage   # opsiyonel (dosya kopyalamak için)
```

#### 7.2.2 Python Kütüphaneleri (Telefon)

**Sadece bot için gerekli kütüphaneler** (telefonda Flask çalışmadığı için `flask`/`flask-cors` **gerekmez**):

| Kütüphane | Kullanan | Kurulum |
|---|---|---|
| `requests` | den17.py | `pip install requests` |
| `curl-cffi` | den17.py (Cloudflare impersonation) | `pip install curl-cffi` |
| `json`, `time`, `uuid`, `random`, `logging`, `atexit`, `threading`, `urllib.parse`, `datetime` | den17.py | standart, kurulum yok |

**Tek komut:**
```bash
pip install --upgrade pip
pip install requests curl-cffi
```

`curl-cffi` derleme hatası alırsan:
```bash
pkg install -y rust binutils
pip install --no-cache-dir --prefer-binary curl-cffi
```

#### 7.2.3 Dosyaları Yerleştir (Telefon)

```bash
mkdir -p ~/limefaucet && cd ~/limefaucet
nano den17.py
```

> **`app.py` ve `database.py` telefona konmaz.** Onlar PC/VPS'te.

#### 7.2.4 Botu Çalıştır (Telefon)

```bash
cd ~/limefaucet
python den17.py
```

Sorular:
1. **API Base URL:** **`localhost` yazma.** PC'nin **LAN IP**'si (`http://192.168.1.42:5000`) veya **tünel URL**'si (`https://xxxx.trycloudflare.com` / `https://xxxx.ngrok-free.app` / `https://zone.example.com`) gir.
2. **Cihaz adı:** `Telefon_1` (MacroDroid'de de aynı olacak)
3. **API Key:** panelden aldığın

#### 7.2.5 Arka Plan Çalıştırma (Telefon)

```bash
nohup python den17.py > bot.log 2>&1 &

# Durdurmak
pkill -f den17.py
```

> Flask'ı telefonda `pkill -f app.py` ile durdurmaya çalışma — telefonda Flask yok. Flask PC/VPS'te `Ctrl+C` veya `pkill -f app.py` (Linux) / `taskkill /F /IM python.exe` (Windows) ile durdurulur.

---

## 8. Ağ Erişimi — Statik IP ve Tünelleme

**Telefon, PC/VPS'teki Flask'a `localhost` ile ulaşamaz.** Flask hangi cihazda çalışıyorsa telefonun **o cihazın ağ adresini** görmesi gerekir. İki seçenek var:

### 8.1 Seçenek 1 — LAN Statik IP (aynı Wi-Fi'deyseniz)

PC'ye **sabit bir yerel IP** ver, telefon o IP'ye bağlansın.

**Windows'ta LAN IP bulma:**
```cmd
ipconfig
# "IPv4 Address" satırına bak: örn. 192.168.1.42
```

**Linux/macOS:**
```bash
ip a       # veya ifconfig
# wlan0/eth0 altındaki inet: 192.168.1.42
```

**IP'yi sabitlemek için:**
- **Modem/router arayüzü** → DHCP Reservation → PC'nin MAC adresine `192.168.1.42` ata.
- Veya PC'de **statik IP** tanımla (Windows: Ağ Bağlantıları → IPv4 → Elle).

**Windows Güvenlik Duvarı:** 5000 portuna izin ver:
```cmd
netsh advfirewall firewall add rule name="ZoneLimeFaucet Flask" dir=in action=allow protocol=TCP localport=5000
```

**Linux (ufw):**
```bash
sudo ufw allow 5000/tcp
```

**Telefonda bot:**
```
API Base URL: http://192.168.1.42:5000
```

**Test (telefondan):**
```bash
curl http://192.168.1.42:5000/api/status/Telefon_1
```

> ⚠️ Aynı Wi-Fi'de değilseniz LAN IP çalışmaz. **Uçak modu sırasında WiFi kesilirse telefon LAN IP'ye de ulaşamaz** (bkz. [Bölüm 4](#4-uçak-modu-ve-ip-yenileme)).

### 8.2 Seçenek 2 — Tünelleme (farklı ağdaysanız / IP sabit değilse)

PC/VPS'teki Flask'ı internete (veya özel bir tünele) açan araçlar:

#### A) Cloudflare Tunnel (`cloudflared`) — **Ücretsiz, hızlı, önerilir**

```bash
# Linux/macOS
brew install cloudflared     # veya: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/
cloudflared tunnel --url http://localhost:5000
# Çıktıda: https://random-words-xxxx.trycloudflare.com
```

**Windows:** `winget install --id Cloudflare.cloudflared` sonra aynı komut.

Telefondaki bot/MacroDroid'de:
```
API Base URL: https://random-words-xxxx.trycloudflare.com
```

> ✅ Ücretsiz, hesap gerekmez (quick tunnel). ✅ HTTPS. ❌ Quick tunnel URL her başlatmada değişir; kalıcı URL için Cloudflare hesabı + named tunnel gerekir. ❌ Uçak modu sırasında tünel kopar, uçak modu kapanınca yeniden bağlanması 10-20 sn sürer.

#### B) ngrok — popüler, ücretsiz plan var

```bash
# Kurulum: https://ngrok.com/download
ngrok http 5000
# Çıktıda: https://xxxx-xx-xx-xx-xx.ngrok-free.app
```

Telefondaki bot/MacroDroid'de:
```
API Base URL: https://xxxx-xx-xx-xx-xx.ngrok-free.app
```

> ngrok free planda tarayıcı uyarı sayfası çıkar; `X-API-Key` header'ı ve `ngrok-skip-browser-warning: 1` header'ı ile aşılır (kodda CORS allowlist'te).

#### C) Tailscale — özel ağ, güvenli

PC ve telefona Tailscale kur, aynı tailnet'e bağla. PC'nin Tailscale IP'si (`100.x.y.z`) telefon tarafından görülür.

```bash
# Kurulum: https://tailscale.com/download
tailscale up
tailscale ip -4      # 100.x.y.z
```

Telefondaki bot/MacroDroid'de:
```
API Base URL: http://100.x.y.z:5000
```

> ✅ Şifreleme, NAT arkasında çalışır, hızlı. ✅ IP sabit kalır. ❌ Tailscale hesabı gerekir (ücretsiz plan var).

#### D) VPS + domain + SSL (Senaryo C)

Flask'ı VPS'te çalıştır, `nginx` + `certbot` ile HTTPS ver. En kalıcı çözüm.

```bash
# VPS'te
sudo apt install nginx certbot python3-certbot-nginx
sudo certbot --nginx -d zone.example.com
# nginx reverse proxy: 443 → 127.0.0.1:5000
```

Telefondaki bot/MacroDroid'de:
```
API Base URL: https://zone.example.com
```

### 8.3 Hangi seçenek ne zaman?

| Durum | Öneri |
|---|---|
| Telefon ve PC aynı Wi-Fi'de | **LAN statik IP** (en hızlı, ücretsiz) |
| Farklı ağlar, hızlı deneme | **cloudflared quick tunnel** |
| Farklı ağlar, kalıcı URL | **cloudflared named tunnel** veya **ngrok paid** |
| Güvenlik öncelikli | **Tailscale** |
| 7/24 production | **VPS + domain + SSL** |

> ⚠️ **Uçak modu + tünel:** Telefon uçak moduna girdiğinde tünel URL'sine de ulaşamaz. Uçak modu kapandıktan ve WiFi/tünel geri geldikten **20 saniye sonra** tekrar deneyin (bkz. [Bölüm 4](#4-uçak-modu-ve-ip-yenileme)).

> ⚠️ **Tünel URL değişimi:** Quick tünel (cloudflared quick / ngrok free) her yeniden başlatmada URL değiştirir. Bu durumda telefonda botu yeniden başlatıp yeni URL girmen gerekir. Sabit URL için **named tunnel** veya **Tailscale/VPS** kullanın.

---

## 9. MacroDroid Macro Kurulumu

**Kurulum:** Play Store'dan MacroDroid (telefonda). İzinler: "Üzerinde göster", "Erişilebilirlik", "Ağ".

> **Önemli:** MacroDroid'deki `API Base URL` PC/VPS'teki Flask'ın adresi olmalı:
> - Senaryo B (LAN): `http://192.168.1.42:5000` (PC'nin LAN IP'si)
> - Senaryo B (tünel): `https://xxxx.ngrok-free.app` / `https://xxxx.trycloudflare.com`
> - Senaryo C (VPS): `https://zone.example.com`
> - **`localhost` ASLA kullanılmaz.**

### 9.1 🟢 Macro 1 — "Yeni Kullanıcı Ver" (ZORUNLU)

- **Trigger:** `Regular Interval` → **5 dakikada bir**
- **Action:** `HTTP Request`
  - **URL:** `http://<BASE>/api/status/Telefon_1`  ← `<BASE>` PC/VPS adresi, `Telefon_1` `den17.py`'deki cihaz adı
  - **Method:** `POST`
  - **Content-Type:** `application/json`
  - **Body:**
    ```json
    { "status": "yeni kullanıcı ver" }
    ```
  - **Headers:**
    - `X-API-Key` = panelden aldığın key
    - `ngrok-skip-browser-warning` = `1` (ngrok kullanıyorsan)
- **Macro ismi:** `LimeFaucet - Yeni Kullanıcı`

> `"yeni kullanıcı ver"` cümlesi **birebir** aynı olmalı (`den17.py` `.lower()` ile arıyor). Türkçe karakterler korunmalı.

### 9.2 🔵 Macro 2 — "Akıllı Tetikleme" (ÖNERİLİR)

- **Trigger:** `Regular Interval` → **1 dakikada bir**
- **Action 1:** `HTTP Request` GET `http://<BASE>/api/status/Telefon_1` (X-API-Key header'lı)
- **Action 2:** `If` → response body `"görevler bitti"` içeriyorsa:
  - `Wait` → **60 saniye**
  - `HTTP Request` POST `/api/status/Telefon_1` body `{"status":"yeni kullanıcı ver"}` (X-API-Key header'lı)

> MacroDroid'in `If` içinde response body kontrolü sürüme göre değişebilir. Alternatif: HTTP Request action'ına "Yanıtı değişkene kaydet" seç, sonra `Text Contains` constraint ile karşılaştır.

### 9.3 🔴 Macro 3 — "YouTube UI Otomasyonu" (SADECE `ENABLE_SUB=True` İSE)

- **Trigger:** `HTTP Request Received`
- **Actions:**
  1. `Launch App` → YouTube
  2. `Wait` 2 sn
  3. `UI Interaction` → arama kutusuna kanal adını yaz
  4. `UI Interaction` → Abone Ol'a tıkla
  5. `Wait` 3 sn
  6. `Go Home`
  7. `HTTP Request` → `POST /api/task_logs` sonucu bildir

Şu an **kapalı**; `den17.py`'deki `complete_sub` API üzerinden yapıyor.

### 9.4 🟡 Macro 4 — "Uçak Modu IP Yenileme" (OPSİYONEL — ÖNERİLİR)

Her hesap bitiminde IP'yi yeniler. **Sadece "görevler bitti" aldıktan sonra** çalışır; görev ortasında çalışırsa botu yarıda keser.

- **Trigger:** `Regular Interval` → **2 dakikada bir**
- **Action 1:** `HTTP Request` GET `http://<BASE>/api/status/Telefon_1` (X-API-Key header'lı)
- **Action 2:** `If` → response body `"görevler bitti"` içeriyorsa:
  - **Action 2a:** `Airplane Mode` → **Enable** (Android 10+ için erişilebilirlik/root izni gerekir)
  - **Action 2b:** `Wait` → **15 saniye**
  - **Action 2c:** `Airplane Mode` → **Disable**
  - **Action 2d:** `Wait` → **20 saniye** (WiFi/mobil veri ve tünel geri gelsin)
  - **Action 2e:** (opsiyonel) `HTTP Request` GET `https://ifconfig.me` → IP logla
  - **Action 2f:** `HTTP Request` POST `http://<BASE>/api/status/Telefon_1` body `{"status":"yeni kullanıcı ver"}` (X-API-Key header'lı)

> **⚠️ Kritik:** Uçak modu açıkken telefon Flask'a ulaşamaz. Bu yüzden **uçak modu kapandıktan sonra en az 15-20 sn bekleyin** ve `"yeni kullanıcı ver"` POST'unu ondan sonra atın. Aksi halde bot "bağlantı kurulamadı" hatası alır.

> **MacroDroid "Airplane Mode" aksiyonu:** Android sürümüne göre **erişilebilirlik servisi** veya **root** gerekebilir. MacroDroid kurulum sihirbazındaki ilgili izni verin. Root yoksa ve erişilebilirlik de yetmiyorsa, MacroDroid'in "System Setting" aksiyonu ile `airplane_mode_on` ayarını değiştirmeyi deneyin (bazı ROM'larda çalışır).

### 9.5 Macro 1 + Macro 4 çakışması

Macro 1 sabit 5 dakikada bir `"yeni kullanıcı ver"` atıyorsa ve Macro 4 uçak modu sırasında bu istek denk gelirse, bot WiFi yokken POST'u kaçırabilir (Flask döner ama bot göremez — bir sonraki 15 sn'lik yoklamada görür, sorun değil). Yine de daha temiz çalışması için:

- **Ya** Macro 1'i **kapat**, sadece Macro 2 ve Macro 4 kullan (akıllı tetikleme).
- **Ya da** Macro 1'in interval'ını **10 dakikaya** çıkar, Macro 4 ile çakışma olasılığını azalt.

---

## 10. Günlük Kullanım

1. **PC/VPS'i aç, Flask'ı başlat:**
   - Linux/macOS: `cd ~/limefaucet && nohup python app.py > flask.log 2>&1 &`
   - Windows: `cd %USERPROFILE%\limefaucet && start /B python app.py > flask.log 2>&1`
   - VPS: `systemctl start zonelimefaucet` (veya nohup)
2. **PC'de paneli aç:** `http://127.0.0.1:5000` (veya tarayıcıdan PC LAN IP'sine)
3. **Telefonda Termux'u aç, botu başlat:**
   ```bash
   cd ~/limefaucet
   python den17.py
   # Base URL: PC LAN IP veya tünel URL
   # Cihaz adı: Telefon_1
   # API Key: panelden aldığın
   ```
4. **Telefonda MacroDroid** arka planda açık (bildirim çubuğunda simgesi olmalı).
5. **Panelden izle:**
   - PC'den: `http://127.0.0.1:5000`
   - Aynı Wi-Fi'deki başka cihazdan: `http://<PC-LAN-IP>:5000`
   - Dışarıdan (tünel kullanıyorsan): `https://xxxx.trycloudflare.com` / `https://zone.example.com`
6. **FaucetPay.io hesaplarını periyodik kontrol et (ÖNEMLİ):**
   - Her Gmail'in **FaucetPay.io hesabına** gir → bakiyeyi kontrol et.
   - Puanlar LimeFaucet panelinde görünüyor ama FaucetPay.io'ya gelmiyorsa:
     - O Gmail'in FaucetPay.io hesabının **aynı e-posta** ile açıldığını doğrula.
     - LimeFaucet → Settings → **Payout Address** alanının **o Gmail** olduğunu doğrula.
     - LimeFaucet'teki **minimum çekim limitine** ulaşıldı mı kontrol et.
   - Bkz. [Bölüm 3](#3-faucetpayio-entegrasyonu-zorunlu-önkoşul).
7. **Durdurmak:**
   - Telefon: `den17.py`'de `q`, MacroDroid macro'larını deaktive et.
   - PC/VPS: `Ctrl+C` veya `pkill -f app.py` (Linux) / `taskkill /F /IM python.exe` (Windows).

---

## 11. Sorun Giderme

| Sorun | Çözüm |
|---|---|
| Bot "Bağlantı kurulamadı" | Flask PC/VPS'te çalışıyor mu? `curl http://<BASE>/api/status/Telefon_1` PC'den çalışır mı? Telefondan da aynı URL'yi dene. |
| Bot `localhost` diyor ama Flask PC'de | **`localhost` sadece telefonun kendisini görür.** PC'nin **LAN IP**'si veya **tünel URL**'si kullan. Bkz. [Bölüm 8](#8-ağ-erişimi--statik-ip-ve-tünelleme). |
| LAN IP değişiyor | Router'da **DHCP Reservation** ile PC'ye sabit IP ata. |
| PC'ye telefondan erişilemiyor (LAN) | PC güvenlik duvarı 5000 portuna izin veriyor mu? Linux: `sudo ufw allow 5000`, Windows: yukarıdaki `netsh` komutu. Ayrıca `app.run(host="0.0.0.0")` olmalı. |
| Tünel URL'si her açılışta değişiyor | cloudflared **named tunnel** veya ngrok **paid plan** kullan; ya da Tailscale (IP sabit kalır). |
| Uçak modu sonrası bot bağlanamıyor | Uçak modu kapandıktan sonra **en az 20 sn** bekle. Macro 4'te `Wait` süresini artır. |
| Uçak modu görev ortasında açıldı | Macro 4 sadece `"görevler bitti"` gördüğünde çalışmalı. Macro 1'i kapat, Macro 2+4 kullan. |
| "API Key geçersiz 401" | Panelde key set mi? `den17.py`'de boş mu? MacroDroid `X-API-Key` gönderiyor mu? |
| ngrok "browser warning" sayfası | Header'da `ngrok-skip-browser-warning: 1` gönder (kodda allowlist'te). |
| "Login başarısız" | Gmail formatı; `pip install --upgrade curl-cffi` |
| "identity1 yapılandırılmamış" | Site tarafında YouTube entegrasyonu eksik / hesapta hata |
| Bot sürekli bekliyor | Cihaz Durumları → status `yeni kullanıcı ver` mi? MacroDroid macro aktif mi? |
| `curl-cffi` derleme | `pkg install -y rust binutils && pip install --force-reinstall curl-cffi` |
| "database is locked" | WAL + 30s timeout var; yine olursa Flask'ı PC/VPS'te restart et |
| Grafikler boş | `point_history` boş → bot `POST /api/points` atmamış; SOL oranı 0 olabilir |
| MacroDroid 401 | Header'da `X-API-Key` var mı? Paneldeki key ile **birebir** mi? |
| Aynı hesap tekrar işleniyor | Gmailler → "Assigned Hesapları Kurtar" |
| Tarih/saat kayması | `database.py` ilk açılışta bir kez UTC→IST düzeltir (`utc_to_istanbul_fixed` flag) |
| **Puanlar FaucetPay.io'ya gelmiyor** | **Her Gmail için aynı e-posta ile FaucetPay.io hesabı açık mı?** LimeFaucet payout adresi o Gmail mi? LimeFaucet minimum çekim limitine ulaşıldı mı? Bkz. [Bölüm 3](#3-faucetpayio-entegrasyonu-zorunlu-önkoşul). |
| **FaucetPay "wrong recipient" hatası** | LimeFaucet'teki payout e-posta'sı ile FaucetPay.io hesap e-posta'sı **birebir aynı** olmalı (büyük/küçük harf, `+alias` dahil). |
| **Bir Gmail'e puan geldi, başka Gmail'e gelmedi** | O Gmail için FaucetPay.io hesabı eksik olabilir. Panelde Gmailler → o hesabın e-postasını kontrol et, FaucetPay.io'da aynı e-posta ile hesap olduğundan emin ol. |
| **Aynı FaucetPay hesabına birden çok Gmail bağlı** | **Anti-fraud tespiti — hesaplar banlanabilir.** Her Gmail için **ayrı** FaucetPay.io hesabı aç. |
| **FaucetPay.io hesap bakiyesi 0 ama LimeFaucet'te puan var** | LimeFaucet'te manuel withdraw yapılması gerekiyor olabilir (Dashboard → Withdraw). Otomatik ödeme eşiğine ulaşılmamış olabilir. |

---

## 12. Güvenlik

1. **Varsayılan `Admin` / `1968Hram`'ı değiştir.**
2. **API Key mutlaka set et** (boşsa LAN'daki/tüneldeki herkes API'yi kullanabilir).
3. İnternete açacaksan **mutlaka HTTPS'li tünel** (cloudflared/ngrok/Tailscale) veya **VPS + SSL** kullan. **HTTP'yi internete açma.**
4. `LAN statik IP` sadece güvendiğin Wi-Fi'de kullan; kafe/otel Wi-Fi'de açma.
5. Session cookie'leri için: `export LF_SECRET_KEY="uzun-rastgele-bir-anahtar"`
6. `limefaucet.db` ve `aviso_bot_*.log` = hassas (Gmail + puan). Yedekle, sızdırma.
7. MacroDroid'de API key'i **URL yerine header'da** tut (URL loglara düşer).
8. Tünel URL'sini kimseyle paylaşma; sızdıysa tüneli kapat, API key'i değiştir.
9. **Flask'ı telefonda çalıştırma** — PC/VPS'te tut; telefon ısınır, şarj biter, panel erişilemez olur.
10. **Her Gmail için ayrı FaucetPay.io hesabı** aç. Aynı FaucetPay hesabını birden çok Gmail'e bağlama — **anti-fraud tespitine yakalanırsın**, tüm LimeFaucet + FaucetPay hesapların banlanabilir.
11. **FaucetPay.io'da 2FA açık** olsun. Hesap şifrelerini `limefaucet.db`'de tutma; ayrı bir password manager kullan.
12. **LimeFaucet payout adresini her hesap için ayrı ayrı kontrol et.** Yanlış e-posta = kayıp puan.

---

## 13. Klasör Yapısı

### PC / VPS (Flask + Panel)

```
~/limefaucet/                (Linux/macOS)  veya  %USERPROFILE%\limefaucet\  (Windows)
├── app.py                   ← Flask + panel
├── database.py              ← SQLite katmanı
├── seed_example.py          ← Toplu seed (opsiyonel)
├── limefaucet.db            ← SQLite DB (otomatik oluşur)
└── flask.log                ← Flask çıktısı (nohup kullandıysan)
```

### Telefon — Termux (Bot)

```
~/limefaucet/
├── den17.py
├── bot.log                    ← bot çıktısı (nohup kullandıysan)
└── aviso_bot_YYYYMMDD_HHMMSS.log  ← bot detay logları
```

### Telefon — MacroDroid

```
├── Macro 1: "LimeFaucet - Yeni Kullanıcı"        (ZORUNLU)
├── Macro 2: "LimeFaucet - Akıllı Tetikleme"      (önerilir)
├── Macro 3: "LimeFaucet - YouTube UI"            (opsiyonel, ENABLE_SUB=True)
└── Macro 4: "LimeFaucet - Uçak Modu IP Yenile"   (önerilir)
```

### Dış Servisler

```
├── accounts.google.com         ← Her hesap için 1 Gmail
├── faucetpay.io                ← Her Gmail için 1 FaucetPay.io hesabı (aynı e-posta!)
├── limefaucet.com              ← Her Gmail ile login + payout = FaucetPay e-posta
└── aviso.bz                    ← Görev API'si (bot otomatik kullanır)
```

---

## 14. Lisans

MIT License — dilediğin gibi kullan, değiştir, dağıt. Sorumluluk kullanıcıya aittir; LimeFaucet / Aviso / FaucetPay.io servis şartlarına uygunluk sizin sorumluluğunuzdadır.

---

> **Not:** Proje, eğitim ve kişisel otomasyon amaçlıdır. Hedef sitelerin (LimeFaucet, Aviso, FaucetPay.io) kullanım şartlarını okumadan çalıştırmayın. Toplu hesap kullanımı ve aynı FaucetPay hesabını çoklu Gmail'e bağlamak çoğu platformda yasaklanabilir. Uçak modu ile IP yenileme bazı operatörlerde/ROM'larda çalışmayabilir; yasal sınırlar içinde kullanın.
