import json
import time
import uuid
import random
import logging
import atexit
import threading
import urllib.parse
from datetime import datetime
import requests
from curl_cffi import requests as cf_requests

# ============================================================
# SABİTLER (varsayılan değerler, API'den fingerprint gelmezse kullanılır)
# ============================================================
AVISO_BASE_URL = "https://aviso.bz/api/v1"
LIME_BASE_URL  = "https://limefaucet.com"
SITE_TOKEN     = "93d1a8b4190645c9a7e5df475963627a"

# Sub görevleri devre dışı mı?
ENABLE_SUB = False

API_KEY   = None
USER_HASH = None
USER_ID   = None
USER_SIG  = None

# API sunucusu ile paylaşılan gizli anahtar (X-API-Key header'ında gönderilir)
API_SECRET = ""

# MOBİL FINGERPRINT (Fallback)
FINGERPRINT = {
    "fp": "0b9bb879fa5c88ee35535e97696e5e55",
    "hashFont": "c16de36a5b78d018bdd2286b3e270879",
    "langs": "tr-TR, tr, en-US, en",
    "timezone": "Europe/Istanbul",
    "platform": "Linux armv81",
    "gpu": "Qualcomm~Adreno (TM) 640",
    "screen": "412x915",
    "memory": 8,
    "cpuCores": 8,
}

USER_AGENT = ("Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36")

SEC_CH_UA          = '"Chromium";v="131", "Google Chrome";v="131", "Not_A Brand";v="24"'
SEC_CH_UA_MOBILE   = "?1"
SEC_CH_UA_PLATFORM = '"Android"'

# ============================================================
# LOGGER
# ============================================================
LOG_FORMAT  = "[%(asctime)s] [%(levelname)s] %(message)s"
LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"

def setup_logger():
    logger = logging.getLogger("aviso_bot")
    logger.setLevel(logging.DEBUG)
    if logger.hasHandlers():
        logger.handlers.clear()

    fname = f"aviso_bot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    fh = logging.FileHandler(fname, encoding="utf-8")
    fh.setLevel(logging.DEBUG)

    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)

    fmt = logging.Formatter(LOG_FORMAT, datefmt=LOG_DATEFMT)
    fh.setFormatter(fmt)
    ch.setFormatter(fmt)

    logger.addHandler(fh)
    logger.addHandler(ch)
    logger.info(f"Log dosyası: {fname}")
    return logger

# ============================================================
# SÜRE YARDIMCILARI
# ============================================================
def format_seconds(seconds: float) -> str:
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h} saat {m} dakika {s} saniye"

# ============================================================
# KLAVYE DİNLEYİCİ (q → durdur)
# ============================================================
_terminal_old_settings = None

def _restore_terminal():
    global _terminal_old_settings
    if _terminal_old_settings is not None:
        try:
            import termios, sys
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, _terminal_old_settings)
        except Exception:
            pass
        _terminal_old_settings = None

atexit.register(_restore_terminal)

def listen_for_quit(stop_event: threading.Event, logger):
    try:
        import msvcrt
        while not stop_event.is_set():
            if msvcrt.kbhit():
                ch = msvcrt.getch()
                if ch in (b'\x00', b'\xe0'):
                    if msvcrt.kbhit():
                        msvcrt.getch()
                    continue
                try:
                    ch_str = ch.decode(errors='ignore').lower()
                except Exception:
                    continue
                if ch_str == 'q':
                    logger.info("'q' basıldı → program durduruluyor...")
                    stop_event.set()
                    return
            time.sleep(0.1)
        return
    except ImportError:
        pass

    try:
        import sys, select, termios, tty
        global _terminal_old_settings
        fd = sys.stdin.fileno()
        _terminal_old_settings = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)
            while not stop_event.is_set():
                r, _, _ = select.select([sys.stdin], [], [], 0.1)
                if r:
                    ch = sys.stdin.read(1).lower()
                    if ch == 'q':
                        logger.info("'q' basıldı → program durduruluyor...")
                        stop_event.set()
                        return
        finally:
            _restore_terminal()
    except Exception as e:
        logger.warning(f"Klavye dinleyici başlatılamadı (q ile durdurma devre dışı): {e}")


# ============================================================
# BOT SINIFI
# ============================================================
class AvisoBot:
    SUB_WAIT_SEC       = 35
    SUB_RETRY_COUNT    = 3
    SUB_RETRY_WAIT_SEC = 30
    LIKE_WAIT_SEC      = 10

    def __init__(self, email: str, logger, task_min: float, task_max: float,
                 stop_event: threading.Event = None, task_log_callback=None,
                 fingerprint: dict = None):
        self.email    = email
        self.log      = logger
        self.task_min = float(task_min)
        self.task_max = float(task_max)
        self.stop_event = stop_event if stop_event is not None else threading.Event()
        self.task_log_callback = task_log_callback

        # Session başlat
        self.session = cf_requests.Session(impersonate="chrome131_android")

        # Fingerprint uygula (varsayılan veya API'den gelen)
        self._apply_fingerprint(fingerprint)

        self.lf_token         = None
        self.current_platform = "Linux armv81"

    def _apply_fingerprint(self, fp):
        """API'den gelen fingerprint verisini session header'larına ve Aviso formatına uygular."""
        if not fp:
            # Varsayılan değerleri kullan
            self.user_agent = USER_AGENT
            self.sec_ch_ua = SEC_CH_UA
            self.sec_ch_ua_mobile = SEC_CH_UA_MOBILE
            self.sec_ch_ua_platform = SEC_CH_UA_PLATFORM
            self.aviso_fingerprint = dict(FINGERPRINT)
            self.current_platform = FINGERPRINT.get("platform", "Linux armv81")
        else:
            # API'den gelen veriler (database.py'deki fingerprints tablosu formatı)
            self.user_agent = fp.get("user_agent") or USER_AGENT
            self.sec_ch_ua = fp.get("sec_ch_ua") or SEC_CH_UA
            self.sec_ch_ua_mobile = fp.get("sec_ch_ua_mobile") or SEC_CH_UA_MOBILE
            self.sec_ch_ua_platform = fp.get("sec_ch_ua_platform") or SEC_CH_UA_PLATFORM

            # Aviso'nun beklediği camelCase formata dönüştür
            self.aviso_fingerprint = {
                "fp": fp.get("fp") or FINGERPRINT["fp"],
                "hashFont": fp.get("hash_font") or FINGERPRINT["hashFont"],
                "langs": fp.get("langs") or FINGERPRINT["langs"],
                "timezone": fp.get("timezone") or FINGERPRINT["timezone"],
                "platform": fp.get("platform") or FINGERPRINT["platform"],
                "gpu": fp.get("gpu") or FINGERPRINT["gpu"],
                "screen": fp.get("screen") or FINGERPRINT["screen"],
                "memory": fp.get("memory") or FINGERPRINT["memory"],
                "cpuCores": fp.get("cpu_cores") or FINGERPRINT["cpuCores"],
            }
            self.current_platform = fp.get("platform") or "Linux armv81"

        # Session header'larını güncelle
        self.session.headers.update({
            "User-Agent": self.user_agent,
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            "sec-ch-ua": self.sec_ch_ua,
            "sec-ch-ua-mobile": self.sec_ch_ua_mobile,
            "sec-ch-ua-platform": self.sec_ch_ua_platform,
        })

        self.log.info(f"Fingerprint uygulandı: {self.aviso_fingerprint.get('platform')} | GPU: {self.aviso_fingerprint.get('gpu')} | Ekran: {self.aviso_fingerprint.get('screen')}")

    # ----- Bekleme -----
    def _wait_random(self, label: str, min_s: float, max_s: float):
        sec = random.uniform(min_s, max_s)
        self.log.info(
            f"{label} → rastgele bekleme: {format_seconds(sec)} "
            f"(aralık {format_seconds(min_s)} – {format_seconds(max_s)})"
        )
        self.stop_event.wait(sec)

    def _wait_task(self, label: str):
        self._wait_random(label, self.task_min, self.task_max)

    # ----- Headers -----
    def _lime_headers(self, referer_path="/"):
        return {
            "Accept": "*/*",
            "Content-Type": "application/json",
            "Origin": LIME_BASE_URL,
            "Referer": LIME_BASE_URL + referer_path,
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
        }

    def _aviso_headers(self, referer_path="/", extra=None):
        h = {
            "Accept": "*/*",
            "Content-Type": "application/json",
            "Origin": LIME_BASE_URL,
            "Referer": LIME_BASE_URL + referer_path,
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "cross-site",
            "x-api-key": API_KEY,
        }
        if extra:
            h.update(extra)
        return h

    def _safe_json(self, resp, label=""):
        if resp.status_code not in (200, 201, 204):
            self.log.error(f"{label} → HTTP {resp.status_code} | Body: {resp.text[:300]}")
            return None
        if resp.status_code == 204 or not resp.text:
            return {}
        try:
            return resp.json()
        except Exception:
            self.log.error(f"{label} → JSON değil. Body: {resp.text[:300]}")
            return None

    # ----- ADIM 0: WARMUP -----
    def warmup(self):
        self.log.info("Warmup: ana sayfaya istek atılıyor (Cloudflare cookie'leri)...")
        try:
            resp = self.session.get(
                f"{LIME_BASE_URL}/",
                headers={
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Sec-Fetch-Dest": "document",
                    "Sec-Fetch-Mode": "navigate",
                    "Sec-Fetch-Site": "none",
                    "Sec-Fetch-User": "?1",
                    "Upgrade-Insecure-Requests": "1",
                },
                allow_redirects=True,
            )
            self.log.info(f"Warmup status: {resp.status_code} | Cookie: {list(self.session.cookies.keys())}")
            return resp.status_code == 200
        except Exception as e:
            self.log.error(f"Warmup hatası: {e}")
            return False

    # ----- ADIM 1: LOGIN -----
    def login(self):
        self.log.info(f"{self.email} ile giriş yapılıyor...")
        try:
            resp = self.session.post(
                f"{LIME_BASE_URL}/api/auth/login",
                json={"email": self.email, "referral_code": None},
                headers=self._lime_headers("/"),
            )
            data = self._safe_json(resp, "Login")
            if data is None:
                return False
            if "lf_token" in self.session.cookies:
                self.lf_token = self.session.cookies["lf_token"]
                self.log.info(f"Giriş başarılı: {data['user']['email']}")
                return True
            self.log.error(f"lf_token cookie bulunamadı. Cookies: {list(self.session.cookies.keys())}")
            return False
        except Exception as e:
            self.log.error(f"Login hatası: {e}")
            return False

    # ----- ADIM 2: ME -----
    def get_me(self):
        self.log.info("/api/auth/me çağrılıyor...")
        try:
            resp = self.session.get(
                f"{LIME_BASE_URL}/api/auth/me",
                headers=self._lime_headers("/"),
            )
            data = self._safe_json(resp, "Me")
            if data and "user" in data:
                u = data["user"]
                self.log.info(f"Kullanıcı: {u['email']} | Bakiye: ${u['balance_usd']} "
                              f"| Toplam: ${u['total_earned_usd']}")
            return data
        except Exception as e:
            self.log.error(f"Me hatası: {e}")
            return None

    # ----- ADIM 3 & 5: RUM -----
    def send_rum(self, location_path: str, referrer_path: str, n: int):
        self.log.info(f"RUM → location={location_path} referrer={referrer_path} n={n}")
        try:
            resp = self.session.post(
                f"{LIME_BASE_URL}/cdn-cgi/rum?",
                json={
                    "startTime": int(time.time() * 1000),
                    "pageloadId": str(uuid.uuid4()),
                    "n": n,
                    "eventType": 1,
                    "nt": "soft-navigation",
                    "location": LIME_BASE_URL + location_path,
                    "referrer": LIME_BASE_URL + referrer_path,
                    "versions": {"fl": "2024.11.0", "js": "2026.10.1", "timings": 1},
                    "bi": {"be": "Blink", "bev": "156", "bv": "156"},
                    "siteToken": SITE_TOKEN,
                    "st": 2,
                },
                headers=self._lime_headers(location_path),
            )
            if resp.status_code == 204:
                self.log.info("RUM başarılı (204).")
            else:
                self.log.warning(f"RUM beklenmedik: {resp.status_code} | {resp.text[:200]}")
        except Exception as e:
            self.log.error(f"RUM hatası: {e}")

    # ----- ADIM 4: IDENTITY1 -----
    def get_youtube_identity(self):
        global API_KEY, USER_HASH, USER_ID, USER_SIG
        self.log.info("identity1: /api/youtube/identity çağrılıyor...")
        try:
            resp = self.session.get(
                f"{LIME_BASE_URL}/api/youtube/identity",
                headers=self._lime_headers("/youtube"),
            )
            data = self._safe_json(resp, "Identity1")
            if not data or not data.get("configured"):
                self.log.error("identity1 yapılandırılmamış / başarısız.")
                return None
            API_KEY   = data["api_key"]
            USER_HASH = data["user_hash"]
            USER_ID   = str(data["user_id"])
            USER_SIG  = data["user_sig"]
            self.log.info(f"identity1 OK | userId={USER_ID} | apiKey={API_KEY[:14]}...")
            return data
        except Exception as e:
            self.log.error(f"identity1 hatası: {e}")
            return None

    # ----- ADIM 6: IDENTITY2 -----
    def identify_aviso(self):
        self.log.info("identity2: /youtube/tasks/identify çağrılıyor...")
        try:
            resp = self.session.post(
                f"{AVISO_BASE_URL}/youtube/tasks/identify",
                json={
                    "hash": USER_HASH,
                    "ip": None,
                    "userAgent": self.user_agent,
                    "fingerprint": self.aviso_fingerprint,
                },
                headers=self._aviso_headers("/"),
            )
            data = self._safe_json(resp, "Identity2")
            if data:
                self.log.info(f"identity2 OK | aviso ID: {data.get('id')}")
            return data
        except Exception as e:
            self.log.error(f"identity2 hatası: {e}")
            return None

    # ----- ADIM 7: AVAILABLE -----
    def get_available_tasks(self):
        self.log.info(f"Mevcut görevler listeleniyor (inProgress dahil) - Platform: {self.current_platform}...")
        empty = {"ads": [], "like": [], "sub": []}
        try:
            resp = self.session.get(
                f"{AVISO_BASE_URL}/youtube/tasks/available",
                params={"hash": USER_HASH, "platform": self.current_platform},
                headers=self._aviso_headers("/"),
            )
            data = self._safe_json(resp, "Available")
            if not data:
                return empty

            result = {"ads": [], "like": [], "sub": []}
            for ttype in ("ads", "views"):
                items = data.get(ttype, []) or []
                result["ads"].extend(items)
            for ttype in ("like", "sub"):
                items = data.get(ttype, []) or []
                result[ttype].extend(items)

            for mapped_type in ("ads", "like", "sub"):
                items = result[mapped_type]
                ready = sum(1 for t in items if not t.get("inProgress") or t.get("secondsLeft", 0) == 0)
                if mapped_type == "sub" and not ENABLE_SUB:
                    self.log.info(
                        f"sub: toplam {len(items)} | yapılabilir/tekrar denenebilir {ready} "
                        f"| DEAKTİF (sub görevleri kapalı)"
                    )
                else:
                    self.log.info(f"{mapped_type}: toplam {len(items)} | yapılabilir/tekrar denenebilir {ready}")

                for t in items:
                    dur = t.get("duration")
                    dur_str = f"{dur}s" if dur is not None else "None"
                    status = "IN_PROGRESS" if t.get("inProgress") else "READY"
                    sl = t.get("secondsLeft")
                    sl_str = f" | secondsLeft={sl}" if sl is not None else ""
                    self.log.info(
                        f"   • [{mapped_type}] ID={t['id']} | amount={t['amount']} "
                        f"| duration={dur_str} | source={t.get('sourceTraffic')} "
                        f"| status={status}{sl_str}"
                    )
            return result
        except Exception as e:
            self.log.error(f"Available hatası: {e}")
            return empty

    # ========================================================
    # START — ortak
    # ========================================================
    def start_task(self, task, task_type="ads"):
        task_id = task["id"]
        self.log.info(f"START [{task_type}] → taskId={task_id} (amount={task['amount']})")
        try:
            resp = self.session.post(
                f"{AVISO_BASE_URL}/youtube/tasks/start",
                json={
                    "taskId": task_id,
                    "hash": USER_HASH,
                    "type": task_type,
                    "platform": self.current_platform,
                    "userId": USER_ID,
                    "userSig": USER_SIG,
                },
                headers=self._aviso_headers("/"),
            )
            data = self._safe_json(resp, f"Start[{task_type}]")
            if not data:
                self.log.error(f"Start[{task_type}] boş yanıt.")
                return None

            if task_type == "sub" and ENABLE_SUB:
                try:
                    self.log.info(f"Start[sub] full response: {json.dumps(data, ensure_ascii=False)}")
                except Exception:
                    pass

            if task_type in ("sub", "like"):
                if not data.get("attemptId"):
                    self.log.error(f"Start[{task_type}] başarısız (attemptId yok): {data}")
                    return None
            else:
                if not data.get("success"):
                    self.log.error(f"Start[{task_type}] başarısız: {data}")
                    return None

            attempt_id = data.get("attemptId")
            report_id  = data.get("reportId")
            self.log.info(f"START[{task_type}] OK → attemptId={attempt_id} | reportId={report_id}")
            return {"attemptId": attempt_id, "reportId": report_id, "raw": data}
        except Exception as e:
            self.log.error(f"Start[{task_type}] hatası: {e}")
            return None

    def start_ads(self, task):
        return self.start_task(task, task_type="ads")

    def start_like(self, task):
        return self.start_task(task, task_type="like")

    def start_sub(self, task):
        return self.start_task(task, task_type="sub")

    # ========================================================
    # COMPLETE — ads / like
    # ========================================================
    def complete_ads(self, attempt_id):
        self.log.info(f"COMPLETE [ads] → attemptId={attempt_id}")
        try:
            resp = self.session.post(
                f"{AVISO_BASE_URL}/youtube/tasks/complete",
                json={"attemptId": attempt_id},
                headers=self._aviso_headers("/"),
            )
            data = self._safe_json(resp, "Complete[ads]")
            if data and data.get("success") is False:
                self.log.error(f"COMPLETE[ads] reddedildi: {data}")
                return None
            if data:
                self.log.info(f"COMPLETE[ads] OK → kazanç: {data.get('earned')} {data.get('currencySymbol')}")
            return data
        except Exception as e:
            self.log.error(f"Complete[ads] hatası: {e}")
            return None

    def complete_like(self, attempt_id):
        self.log.info(f"COMPLETE [like] → attemptId={attempt_id}")
        try:
            resp = self.session.post(
                f"{AVISO_BASE_URL}/youtube/tasks/complete",
                json={"attemptId": attempt_id},
                headers=self._aviso_headers("/"),
            )
            data = self._safe_json(resp, "Complete[like]")
            if data and data.get("success") is False:
                self.log.error(f"COMPLETE[like] reddedildi: {data}")
                return None
            if data:
                self.log.info(f"COMPLETE[like] OK → kazanç: {data.get('earned')} {data.get('currencySymbol')}")
            return data
        except Exception as e:
            self.log.error(f"Complete[like] hatası: {e}")
            return None

    # ========================================================
    # COMPLETE — sub
    # ========================================================
    def complete_sub(self, attempt_id):
        for attempt in range(1, self.SUB_RETRY_COUNT + 1):
            if self.stop_event.is_set():
                self.log.info("Durdurma sinyali → sub tamamlama iptal.")
                return None
            self.log.info(f"COMPLETE [sub] → attemptId={attempt_id} (deneme {attempt}/{self.SUB_RETRY_COUNT})")
            try:
                resp = self.session.post(
                    f"{AVISO_BASE_URL}/youtube/tasks/complete",
                    json={"attemptId": attempt_id},
                    headers=self._aviso_headers("/"),
                )
                if resp.status_code == 200:
                    data = self._safe_json(resp, "Complete[sub]")
                    if data and data.get("success") is False:
                        self.log.error(f"COMPLETE[sub] 200 ama reddedildi: {data}")
                        return None
                    if data:
                        self.log.info(f"COMPLETE[sub] OK → kazanç: {data.get('earned')} {data.get('currencySymbol')}")
                    return data

                if resp.status_code == 400:
                    try:
                        err = resp.json()
                    except Exception:
                        err = {}
                    err_msg = err.get("error", resp.text[:200])
                    retryable = bool(err.get("retryable"))
                    if retryable and attempt < self.SUB_RETRY_COUNT:
                        self.log.warning(
                            f"COMPLETE[sub] doğrulanamadı: {err_msg} → "
                            f"{self.SUB_RETRY_WAIT_SEC}s sonra tekrar denenecek"
                        )
                        self.stop_event.wait(self.SUB_RETRY_WAIT_SEC)
                        continue
                    if retryable:
                        self.log.error(f"COMPLETE[sub] {self.SUB_RETRY_COUNT} denemede doğrulanamadı (son hata: {err_msg})")
                    else:
                        self.log.error(f"COMPLETE[sub] kalıcı hata (400): {err_msg}")
                    return None

                self.log.error(f"COMPLETE[sub] HTTP {resp.status_code} | {resp.text[:200]}")
                return None
            except Exception as e:
                self.log.error(f"Complete[sub] hatası: {e}")
                return None
        return None

    # ========================================================
    # LOGOUT
    # ========================================================
    def logout(self):
        self.log.info("Logout: /api/auth/logout çağrılıyor...")
        try:
            resp = self.session.post(
                f"{LIME_BASE_URL}/api/auth/logout",
                headers={
                    "Accept": "*/*",
                    "Content-Type": "application/json",
                    "Origin": LIME_BASE_URL,
                    "Referer": LIME_BASE_URL + "/dashboard",
                    "Sec-Fetch-Dest": "empty",
                    "Sec-Fetch-Mode": "cors",
                    "Sec-Fetch-Site": "same-origin",
                    "priority": "u=1, i",
                    "sec-ch-ua": self.sec_ch_ua,
                    "sec-ch-ua-mobile": self.sec_ch_ua_mobile,
                    "sec-ch-ua-platform": self.sec_ch_ua_platform,
                },
            )
            data = self._safe_json(resp, "Logout")
            if "lf_token" in self.session.cookies:
                self.log.warning("lf_token hala cookie'de, manuel temizleniyor...")
                del self.session.cookies["lf_token"]
            self.log.info(f"Logout OK → {data}")
            return True
        except Exception as e:
            self.log.error(f"Logout hatası: {e}")
            return False

    # ========================================================
    # GÖREV LOG CALLBACK
    # ========================================================
    def _emit_task_log(self, task, started, status, earned):
        if not self.task_log_callback:
            return
        try:
            self.task_log_callback({
                "task_id": task.get("id"),
                "task_type": task.get("type", "ads"),
                "amount": task.get("amount"),
                "duration": task.get("duration"),
                "source": task.get("sourceTraffic"),
                "status": status,
                "points": earned,
                "attempt_id": (started or {}).get("attemptId") or "",
                "report_id": (started or {}).get("reportId") or "",
            })
        except Exception as e:
            self.log.warning(f"task_log_callback hatası: {e}")

    # ========================================================
    # TEK GÖREV İŞLEME
    # ========================================================
    def _process_task(self, task) -> float:
        ttype = task.get("type", "ads")
        seconds_left = task.get("secondsLeft", 0)

        if ttype == "sub" and not ENABLE_SUB:
            self.log.info(f"[sub] ID={task['id']} → sub görevleri devre dışı, atlanıyor")
            return 0.0

        if task.get("inProgress") and seconds_left and seconds_left > 0:
            self.log.info(f"[{ttype}] ID={task['id']} inProgress=true → atlanıyor (secondsLeft={seconds_left})")
            return 0.0

        started = None
        result = None

        if ttype == "ads":
            started = self.start_ads(task)
            if not started or not started.get("attemptId"):
                self._emit_task_log(task, None, "failed", 0.0)
                return 0.0
            wait_s = max(1, int(task.get("duration") or 1))
            self.log.info(f"Görev süresi kadar bekleniyor: {format_seconds(wait_s)}")
            self.stop_event.wait(wait_s)
            result = self.complete_ads(started["attemptId"])

        elif ttype == "like":
            started = self.start_like(task)
            if not started:
                self._emit_task_log(task, None, "failed", 0.0)
                return 0.0
            wait_s = self.LIKE_WAIT_SEC
            self.log.info(f"Like görevi için bekleniyor: {format_seconds(wait_s)}")
            self.stop_event.wait(wait_s)
            result = self.complete_like(started["attemptId"])

        elif ttype == "sub":
            started = self.start_sub(task)
            if not started:
                self._emit_task_log(task, None, "failed", 0.0)
                return 0.0
            wait_s = self.SUB_WAIT_SEC
            self.log.info(f"Sub görevi için bekleniyor: {format_seconds(wait_s)}")
            self.stop_event.wait(wait_s)
            result = self.complete_sub(started["attemptId"])

        else:
            self.log.warning(f"Bilinmeyen görev tipi: {ttype}, atlanıyor.")
            return 0.0

        earned = float(result.get("earned", 0)) if result else 0.0
        self._emit_task_log(task, started, "completed" if result else "failed", earned)
        return earned

    # ========================================================
    # TEK SEFERLİK ÇALIŞMA
    # ========================================================
    def run_once(self) -> float:
        self.log.info("-" * 60)
        self.log.info(f"HESAP BAŞLIYOR: {self.email}")
        self.log.info(f"Sub görevleri: {'AKTİF' if ENABLE_SUB else 'KAPALI'}")
        self.log.info("-" * 60)

        total_earned = 0.0

        if not self.warmup():
            self.log.warning("Warmup başarısız, login yine de denenecek...")

        if not self.login():
            self.log.error("Login başarısız — hesap atlanıyor.")
            return 0.0

        self.get_me()
        self.send_rum("/dashboard", "/youtube", n=2)

        if not self.get_youtube_identity():
            self.log.error("identity1 başarısız — hesap atlanıyor.")
            self.logout()
            return 0.0

        self.send_rum("/youtube", "/dashboard", n=3)
        self.identify_aviso()

        grouped = self.get_available_tasks()

        all_tasks = []
        for ttype in ("ads", "like", "sub"):
            for t in grouped.get(ttype, []):
                tcopy = dict(t)
                if not tcopy.get("type"):
                    tcopy["type"] = ttype
                all_tasks.append(tcopy)

        ready_tasks = [
            t for t in all_tasks
            if (not t.get("inProgress") or t.get("secondsLeft", 0) == 0)
            and (ENABLE_SUB or t.get("type") != "sub")
        ]

        if ready_tasks:
            self.log.info(f"{len(ready_tasks)} yapılabilir görev işleniyor...")
            for i, task in enumerate(ready_tasks, 1):
                if self.stop_event.is_set():
                    break
                self.log.info(f"--- Görev {i}/{len(ready_tasks)} [{task.get('type')}] ---")
                total_earned += self._process_task(task)
                if i < len(ready_tasks) and not self.stop_event.is_set():
                    self._wait_task("Görevler arası")
        else:
            if not ENABLE_SUB:
                sub_count = len(grouped.get("sub", []))
                if sub_count:
                    self.log.info(f"Şu an yapılabilir görev yok. ({sub_count} sub görevi mevcut ama kapalı)")
                else:
                    self.log.info("Şu an yapılabilir görev yok.")
            else:
                self.log.info("Şu an yapılabilir görev yok.")

        if not self.stop_event.is_set():
            self.logout()

        self.log.info(f"HESAP BİTTİ: {self.email} | Kazanç: {total_earned:.1f} Points")
        return total_earned


# ============================================================
# API YARDIMCILARI (X-API-Key header ile)
# ============================================================
def _api_headers():
    h = {}
    if API_SECRET:
        h["X-API-Key"] = API_SECRET
    return h

def api_get_status(base_url: str, device_name: str, timeout: int = 10) -> dict:
    url = f"{base_url}/api/status/{urllib.parse.quote(device_name)}"
    try:
        r = cf_requests.get(url, headers=_api_headers(), timeout=timeout)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"error": str(e)}

def api_get_next_user(base_url: str, device_name: str, timeout: int = 10) -> dict:
    url = f"{base_url}/api/next_user/{urllib.parse.quote(device_name)}"
    try:
        r = cf_requests.get(url, headers=_api_headers(), timeout=timeout)
        if r.status_code == 404:
            return {"ok": False, "error": "Müsait hesap kalmadı"}
        if r.status_code == 401:
            return {"ok": False, "error": "API Key geçersiz (401 Yetkisiz)"}
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"ok": False, "error": str(e)}

def api_post_status(base_url: str, device_name: str, payload: dict, timeout: int = 10) -> dict:
    url = f"{base_url}/api/status/{urllib.parse.quote(device_name)}"
    try:
        r = cf_requests.post(url, json=payload, headers=_api_headers(), timeout=timeout)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"error": str(e)}

def api_post_points(base_url: str, device_name: str, email: str, points: float, timeout: int = 10) -> dict:
    url = f"{base_url}/api/points"
    try:
        r = cf_requests.post(url, json={
            "email": email,
            "device_name": device_name,
            "points": points,
        }, headers=_api_headers(), timeout=timeout)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"ok": False, "error": str(e)}

def api_post_task_log(base_url: str, device_name: str, payload: dict, timeout: int = 10) -> dict:
    """Her görevin detaylı kaydını sunucuya gönderir (dashboard log tablosu)."""
    url = f"{base_url}/api/task_logs"
    try:
        body = dict(payload)
        body["device_name"] = device_name
        r = cf_requests.post(url, json=body, headers=_api_headers(), timeout=timeout)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"ok": False, "error": str(e)}

# ============================================================
# ANA GİRİŞ NOKTASI
# ============================================================
def main():
    global API_SECRET
    log = setup_logger()
    start_time = datetime.now()

    log.info("=" * 60)
    log.info("PROGRAM BAŞLADI (API TABANLI - DİNAMİK FINGERPRINT)")
    log.info(f"Başlangıç Zamanı: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    log.info(f"Sub görevleri   : {'AKTİF' if ENABLE_SUB else 'KAPALI'}")
    log.info("=" * 60)

    base_url = input("API Base URL (örn: https://xxx.trycloudflare.com): ").strip().rstrip("/")
    device_name = input("Cihaz adı (örn: Hasan_1): ").strip()
    API_SECRET = input("API Key (panelden aldığınız, boş = doğrulama yok): ").strip()

    if not base_url or not device_name:
        log.error("API URL ve cihaz adı zorunludur.")
        return

    log.info(f"API Base URL : {base_url}")
    log.info(f"Cihaz Adı    : {device_name}")
    log.info(f"API Key      : {'tanımlı (SHA-256 doğrulanacak)' if API_SECRET else 'YOK (panelde tanımsız ise çalışır)'}")

    TASK_MIN = 5.0
    TASK_MAX = 15.0
    log.info(f"Görevler arası bekleme: {format_seconds(TASK_MIN)} – {format_seconds(TASK_MAX)} (rastgele)")

    stop_event = threading.Event()
    listener = threading.Thread(target=listen_for_quit, args=(stop_event, log), daemon=True)
    listener.start()
    log.info("Klavye dinleyici aktif: programı durdurmak için 'q' tuşuna basın.")

    POLL_INTERVAL       = 15.0
    ERROR_WAIT_INTERVAL = 50.0
    REQ_TIMEOUT         = 10

    grand_total = 0.0

    log.info("API dinleniyor... MacroDroid 'yeni kullanıcı ver' POST'u bekleniyor.")
    log.info(f"Normal yoklama: {format_seconds(POLL_INTERVAL)} | Hata bekleme: {format_seconds(ERROR_WAIT_INTERVAL)}")

    while not stop_event.is_set():
        status_data = api_get_status(base_url, device_name, timeout=REQ_TIMEOUT)

        if "error" in status_data:
            log.info(f"Bağlantı kurulamadı, {format_seconds(ERROR_WAIT_INTERVAL)} sonra tekrar denenecek...")
            stop_event.wait(ERROR_WAIT_INTERVAL)
            continue

        current_status = (status_data.get("status") or "").lower()

        if "yeni kullanıcı ver" in current_status:
            log.info("'yeni kullanıcı ver' durumu algılandı → kullanıcı isteniyor...")

            user_data = api_get_next_user(base_url, device_name, timeout=REQ_TIMEOUT)
            if not user_data.get("ok"):
                log.info(f"Kullanıcı alınamadı: {user_data.get('error', 'bilinmeyen hata')}")
                stop_event.wait(POLL_INTERVAL)
                continue

            email = user_data.get("email", "").strip()
            if not email:
                log.info("API'den boş e-posta geldi, tekrar denenecek.")
                stop_event.wait(POLL_INTERVAL)
                continue

            fp_data = user_data.get("fingerprint")
            fp_name = fp_data.get("name") if fp_data else "YOK (varsayılan)"
            fp_city = fp_data.get("city") if fp_data else "-"

            log.info(f"Kullanıcı atandı: {email} | Cihaz Profili: {fp_name} / {fp_city}")

            api_post_status(base_url, device_name, {
                "status": "görevler başladı",
                "email": email,
            })
            print(f"[den17] görevler başladı POST atıldı → {email}")

            # Her görev için detaylı log callback
            def _task_logger(task_data, _email=email):
                task_data["email"] = _email
                r = api_post_task_log(base_url, device_name, task_data)
                if r.get("ok"):
                    log.info(
                        f"[LOG] task={task_data.get('task_id')} "
                        f"type={task_data.get('task_type')} "
                        f"status={task_data.get('status')} "
                        f"pts={task_data.get('points')}"
                    )
                else:
                    log.warning(f"[LOG] Kayıt gönderilemedi: {r.get('error')}")

            try:
                bot = AvisoBot(
                    email=email,
                    logger=log,
                    task_min=TASK_MIN,
                    task_max=TASK_MAX,
                    stop_event=stop_event,
                    task_log_callback=_task_logger,
                    fingerprint=fp_data,
                )
                earned = bot.run_once()
                grand_total += earned
                log.info(f"Bu hesap için kazanç: {earned:.1f} Points (genel toplam: {grand_total:.1f})")

                if earned and earned > 0:
                    pts_res = api_post_points(base_url, device_name, email, earned)
                    if pts_res.get("ok"):
                        log.info(
                            f"Puan sunucuya kaydedildi: {earned:.2f} Pts → "
                            f"{pts_res.get('sol_amount', 0):.8f} SOL"
                        )
                    else:
                        log.warning(f"Puan kaydedilemedi: {pts_res.get('error', 'bilinmeyen hata')}")
            except Exception as ex:
                log.error(f"Bot çalışırken hata: {ex}", exc_info=True)

            if not stop_event.is_set():
                api_post_status(base_url, device_name, {"status": "görevler bitti"})
                log.info("'görevler bitti' bildirildi. Yeni görev bekleniyor...")

        if not stop_event.is_set():
            stop_event.wait(POLL_INTERVAL)

    end_time = datetime.now()
    duration = end_time - start_time

    log.info("")
    log.info("=" * 60)
    log.info("PROGRAM BİTTİ (q ile durduruldu)")
    log.info(f"Başlangıç Zamanı : {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    log.info(f"Bitiş Zamanı     : {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    log.info(f"Toplam Süre      : {format_seconds(duration.total_seconds())}")
    log.info(f"Toplam Kazanç    : {grand_total:.1f} Points")
    log.info("=" * 60)

if __name__ == "__main__":
    main()