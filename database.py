import sqlite3
import os
import time
import calendar
import hashlib
import random
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "limefaucet.db")

TZ_ISTANBUL = timezone(timedelta(hours=3))

def get_now():
    return datetime.now(TZ_ISTANBUL)

def get_now_str():
    return get_now().strftime('%Y-%m-%d %H:%M:%S')

def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
        conn.execute("PRAGMA synchronous=NORMAL")
    except Exception:
        pass
    return conn


@contextmanager
def db_session():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass


def init_db():
    with db_session() as conn:
        cur = conn.cursor()

        cur.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'available',
                assigned_to TEXT,
                assigned_at TEXT,
                used_at TEXT,
                notes TEXT,
                created_at TEXT NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS device_status (
                device_name TEXT PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'idle',
                message TEXT,
                last_user_email TEXT,
                updated_at TEXT NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_name TEXT,
                event TEXT,
                detail TEXT,
                created_at TEXT NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS task_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT,
                device_name TEXT,
                task_id TEXT,
                task_type TEXT,
                amount REAL,
                duration REAL,
                source TEXT,
                status TEXT,
                points REAL,
                attempt_id TEXT,
                report_id TEXT,
                created_at TEXT NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS point_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                device_name TEXT,
                points REAL NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS fingerprints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                city TEXT,
                fp TEXT,
                hash_font TEXT,
                langs TEXT,
                timezone TEXT,
                platform TEXT,
                gpu TEXT,
                screen TEXT,
                memory INTEGER,
                cpu_cores INTEGER,
                user_agent TEXT,
                sec_ch_ua TEXT,
                sec_ch_ua_mobile TEXT,
                sec_ch_ua_platform TEXT,
                webgl_vendor TEXT,
                webgl_renderer TEXT,
                canvas_hash TEXT,
                audio_hash TEXT,
                fonts TEXT,
                plugins TEXT,
                timezone_offset INTEGER,
                latitude REAL,
                longitude REAL,
                created_at TEXT NOT NULL
            )
        """)

        cols = [r[1] for r in conn.execute("PRAGMA table_info(accounts)").fetchall()]
        if "points" not in cols:
            conn.execute("ALTER TABLE accounts ADD COLUMN points REAL DEFAULT 0")
        if "points_updated_at" not in cols:
            conn.execute("ALTER TABLE accounts ADD COLUMN points_updated_at TEXT")
        if "fingerprint_id" not in cols:
            conn.execute("ALTER TABLE accounts ADD COLUMN fingerprint_id INTEGER REFERENCES fingerprints(id)")

        defaults = {
            "sol_per_10_points": "0.0",
            "api_key_hash": "",
            "admin_user": "Admin",
            "admin_pass_hash": hashlib.sha256("1968Hram".encode("utf-8")).hexdigest(),
            "timezone_migrated": "true",
        }
        for k, v in defaults.items():
            if not conn.execute("SELECT 1 FROM settings WHERE key=?", (k,)).fetchone():
                conn.execute("INSERT INTO settings (key, value) VALUES (?, ?)", (k, v))

    print(f"[DB] Veritabanı hazır: {DB_PATH}")
    _normalize_timestamps()
    _fix_utc_timestamps_to_istanbul()
    _seed_fingerprints_for_existing_accounts()


def _fix_utc_timestamps_to_istanbul():
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM settings WHERE key='utc_to_istanbul_fixed'").fetchone():
            return
        print("[DB] UTC → Istanbul (+3) saat düzeltmesi uygulanıyor...")
        tables_cols = [
            ("accounts", ["created_at", "assigned_at", "used_at", "points_updated_at"]),
            ("device_status", ["updated_at"]),
            ("logs", ["created_at"]),
            ("task_logs", ["created_at"]),
            ("point_history", ["created_at"]),
            ("fingerprints", ["created_at"]),
        ]
        for table, cols in tables_cols:
            for col in cols:
                try:
                    conn.execute(f"""
                        UPDATE {table}
                        SET {col} = datetime(REPLACE(substr({col},1,19),'T',' '), '+3 hours')
                        WHERE {col} IS NOT NULL AND {col} != ''
                    """)
                except Exception as e:
                    print(f"[DB] utc fix {table}.{col} hata: {e}")
        conn.execute("INSERT INTO settings (key, value) VALUES ('utc_to_istanbul_fixed', 'true')")
        print("[DB] UTC → Istanbul düzeltmesi tamamlandı.")


def _normalize_timestamps():
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM settings WHERE key='timestamps_normalized'").fetchone():
            return
        print("[DB] Tarih formatları normalize ediliyor...")
        tables_cols = [
            ("accounts", ["created_at", "assigned_at", "used_at", "points_updated_at"]),
            ("device_status", ["updated_at"]),
            ("logs", ["created_at"]),
            ("task_logs", ["created_at"]),
            ("point_history", ["created_at"]),
            ("fingerprints", ["created_at"]),
        ]
        for table, cols in tables_cols:
            for col in cols:
                try:
                    conn.execute(f"""
                        UPDATE {table}
                        SET {col} = REPLACE(substr({col}, 1, 19), 'T', ' ')
                        WHERE {col} IS NOT NULL AND {col} != '' AND {col} LIKE '%T%'
                    """)
                except Exception as e:
                    print(f"[DB] normalize {table}.{col} hata: {e}")
        conn.execute("INSERT INTO settings (key, value) VALUES ('timestamps_normalized', 'true')")
        print("[DB] Tarih normalizasyonu tamamlandı.")


def _seed_fingerprints_for_existing_accounts():
    with db_session() as conn:
        fp_count = conn.execute("SELECT COUNT(*) FROM fingerprints").fetchone()[0]
        acc_count = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        if fp_count > 0 or acc_count == 0:
            return

        print("[DB] Mevcut hesaplar için otomatik fingerprint oluşturuluyor...")
        profiles = [
            {"name": "Samsung Galaxy S23", "city": "İstanbul", "gpu": "Adreno 740", "screen": "360x780", "memory": 8, "cpu_cores": 8, "lat": 41.0082, "lon": 28.9784},
            {"name": "Google Pixel 7", "city": "Ankara", "gpu": "Mali-G710", "screen": "412x915", "memory": 8, "cpu_cores": 8, "lat": 39.9334, "lon": 32.8597},
            {"name": "Xiaomi 13", "city": "İzmir", "gpu": "Adreno 740", "screen": "360x800", "memory": 8, "cpu_cores": 8, "lat": 38.4237, "lon": 27.1428},
            {"name": "OnePlus 11", "city": "Bursa", "gpu": "Adreno 740", "screen": "412x919", "memory": 12, "cpu_cores": 8, "lat": 40.1885, "lon": 29.0610},
            {"name": "Samsung Galaxy S22", "city": "Antalya", "gpu": "Adreno 730", "screen": "360x780", "memory": 8, "cpu_cores": 8, "lat": 36.8969, "lon": 30.7133},
            {"name": "Google Pixel 6", "city": "Adana", "gpu": "Mali-G78", "screen": "412x915", "memory": 8, "cpu_cores": 8, "lat": 37.0000, "lon": 35.3213},
        ]
        rows = conn.execute("SELECT id FROM accounts ORDER BY id ASC").fetchall()
        for i, row in enumerate(rows):
            p = profiles[i % len(profiles)]
            fp = hashlib.md5(f"{p['name']}-{i}".encode()).hexdigest()
            now = get_now_str()
            cur = conn.execute("""
                INSERT INTO fingerprints (
                    name, city, fp, hash_font, langs, timezone, platform, gpu, screen,
                    memory, cpu_cores, user_agent, sec_ch_ua, sec_ch_ua_mobile, sec_ch_ua_platform,
                    webgl_vendor, webgl_renderer, canvas_hash, audio_hash, fonts, plugins,
                    timezone_offset, latitude, longitude, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                p["name"], p["city"], fp,
                hashlib.md5(f"{p['name']}-font".encode()).hexdigest(),
                "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
                "Europe/Istanbul", "Linux armv81", p["gpu"], p["screen"],
                p["memory"], p["cpu_cores"],
                "Mozilla/5.0 (Linux; Android 13; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
                '"Chromium";v="120", "Google Chrome";v="120", "Not_A Brand";v="24"',
                "?1", '"Android"',
                "Qualcomm" if "Adreno" in p["gpu"] else "ARM",
                p["gpu"],
                hashlib.md5(f"{p['name']}-canvas".encode()).hexdigest(),
                hashlib.md5(f"{p['name']}-audio".encode()).hexdigest(),
                "Arial,Roboto,sans-serif", "PDF Viewer,Chrome PDF Viewer,Chromium PDF Viewer",
                -180, p["lat"], p["lon"], now
            ))
            fp_id = cur.lastrowid
            conn.execute("UPDATE accounts SET fingerprint_id = ? WHERE id = ?", (fp_id, row["id"]))
        print(f"[DB] {len(rows)} hesap için fingerprint oluşturuldu.")


# =====================================================================
# FINGERPRINT CRUD
# =====================================================================
def add_fingerprint(data: dict) -> int:
    now = get_now_str()
    with db_session() as conn:
        cur = conn.execute("""
            INSERT INTO fingerprints (
                name, city, fp, hash_font, langs, timezone, platform, gpu, screen,
                memory, cpu_cores, user_agent, sec_ch_ua, sec_ch_ua_mobile, sec_ch_ua_platform,
                webgl_vendor, webgl_renderer, canvas_hash, audio_hash, fonts, plugins,
                timezone_offset, latitude, longitude, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            data.get("name", ""), data.get("city", ""), data.get("fp", ""),
            data.get("hash_font", ""), data.get("langs", "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7"),
            data.get("timezone", "Europe/Istanbul"), data.get("platform", "Linux armv81"),
            data.get("gpu", ""), data.get("screen", "360x780"),
            int(data.get("memory", 8)), int(data.get("cpu_cores", 8)),
            data.get("user_agent", "Mozilla/5.0 (Linux; Android 13; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"),
            data.get("sec_ch_ua", '"Chromium";v="120", "Google Chrome";v="120", "Not_A Brand";v="24"'),
            data.get("sec_ch_ua_mobile", "?1"), data.get("sec_ch_ua_platform", '"Android"'),
            data.get("webgl_vendor", "Qualcomm"), data.get("webgl_renderer", data.get("gpu", "")),
            data.get("canvas_hash", hashlib.md5(os.urandom(8)).hexdigest()),
            data.get("audio_hash", hashlib.md5(os.urandom(8)).hexdigest()),
            data.get("fonts", "Arial,Roboto,sans-serif"),
            data.get("plugins", "PDF Viewer,Chrome PDF Viewer,Chromium PDF Viewer"),
            int(data.get("timezone_offset", -180)),
            float(data.get("latitude", 41.0082)), float(data.get("longitude", 28.9784)),
            now
        ))
        return cur.lastrowid


def list_fingerprints():
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM fingerprints ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]


def get_fingerprint(fp_id: int):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM fingerprints WHERE id = ?", (fp_id,)).fetchone()
        return dict(row) if row else None


def update_fingerprint(fp_id: int, data: dict) -> bool:
    allowed = ["name", "city", "fp", "hash_font", "langs", "timezone", "platform", "gpu",
               "screen", "memory", "cpu_cores", "user_agent", "sec_ch_ua", "sec_ch_ua_mobile",
               "sec_ch_ua_platform", "webgl_vendor", "webgl_renderer", "canvas_hash",
               "audio_hash", "fonts", "plugins", "timezone_offset", "latitude", "longitude"]
    sets = []
    params = []
    for k in allowed:
        if k in data:
            sets.append(f"{k} = ?")
            params.append(data[k])
    if not sets:
        return False
    params.append(fp_id)
    with db_session() as conn:
        cur = conn.execute(f"UPDATE fingerprints SET {', '.join(sets)} WHERE id = ?", params)
        return cur.rowcount > 0


def delete_fingerprint(fp_id: int) -> int:
    with db_session() as conn:
        conn.execute("UPDATE accounts SET fingerprint_id = NULL WHERE fingerprint_id = ?", (fp_id,))
        cur = conn.execute("DELETE FROM fingerprints WHERE id = ?", (fp_id,))
        return cur.rowcount


def assign_fingerprint_to_account(account_id: int, fingerprint_id: int) -> bool:
    with db_session() as conn:
        cur = conn.execute("UPDATE accounts SET fingerprint_id = ? WHERE id = ?", (fingerprint_id, account_id))
        return cur.rowcount > 0


def get_fingerprint_for_account(account_id: int):
    with db_session() as conn:
        row = conn.execute("""
            SELECT f.* FROM accounts a
            LEFT JOIN fingerprints f ON a.fingerprint_id = f.id
            WHERE a.id = ?
        """, (account_id,)).fetchone()
        return dict(row) if row else None


# =====================================================================
# HESAP YÖNETİMİ
# =====================================================================
def log_event(device_name, event, detail="", conn=None):
    sql = "INSERT INTO logs (device_name, event, detail, created_at) VALUES (?, ?, ?, ?)"
    params = (device_name, event, detail, get_now_str())
    if conn is not None:
        conn.execute(sql, params)
        return
    for attempt in range(5):
        try:
            with db_session() as c:
                c.execute(sql, params)
            return
        except sqlite3.OperationalError as e:
            if "locked" in str(e).lower() and attempt < 4:
                time.sleep(0.15 * (attempt + 1))
                continue
            print(f"[DB] log_event hata: {e}")
            return


def set_device_status(device_name, status, message="", last_user_email=None):
    now = get_now_str()
    for attempt in range(5):
        try:
            with db_session() as conn:
                conn.execute("""
                    INSERT INTO device_status (device_name, status, message, last_user_email, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(device_name) DO UPDATE SET
                        status = excluded.status, message = excluded.message,
                        last_user_email = COALESCE(excluded.last_user_email, device_status.last_user_email),
                        updated_at = excluded.updated_at
                """, (device_name, status, message, last_user_email, now))
                log_event(device_name, "status_change", f"{status} | {message}", conn=conn)
            return
        except sqlite3.OperationalError as e:
            if "locked" in str(e).lower() and attempt < 4:
                time.sleep(0.2 * (attempt + 1))
                continue
            raise


def get_device_status(device_name):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM device_status WHERE device_name = ?", (device_name,)).fetchone()
        if not row:
            return {"device_name": device_name, "status": "idle", "message": "", "last_user_email": None, "updated_at": None}
        return dict(row)


def get_next_available_account(device_name):
    now = get_now_str()
    with db_session() as conn:
        existing = conn.execute(
            "SELECT * FROM accounts WHERE status='assigned' AND assigned_to=? ORDER BY id LIMIT 1",
            (device_name,)).fetchone()
        if existing:
            conn.execute("UPDATE accounts SET assigned_at=? WHERE id=?", (now, existing["id"]))
            log_event(device_name, "account_reassigned", existing["email"], conn=conn)
            r = dict(existing); r["assigned_at"] = now
            return r

        row = conn.execute("SELECT * FROM accounts WHERE status='available' ORDER BY id LIMIT 1").fetchone()
        if not row:
            conn.execute("""
                UPDATE accounts SET status='available', assigned_to=NULL, assigned_at=NULL
                WHERE status='assigned' AND assigned_at IS NOT NULL
                  AND datetime(assigned_at) < datetime('now', 'localtime', '-3 minutes')
            """)
            row = conn.execute("SELECT * FROM accounts WHERE status='available' ORDER BY id LIMIT 1").fetchone()
        if not row:
            total = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
            used = conn.execute("SELECT COUNT(*) FROM accounts WHERE status='used'").fetchone()[0]
            if total > 0 and total == used:
                conn.execute("UPDATE accounts SET status='available', assigned_to=NULL, assigned_at=NULL, used_at=NULL")
                row = conn.execute("SELECT * FROM accounts WHERE status='available' ORDER BY id LIMIT 1").fetchone()
        if not row:
            return None

        conn.execute("UPDATE accounts SET status='assigned', assigned_to=?, assigned_at=? WHERE id=?",
                     (device_name, now, row["id"]))
        log_event(device_name, "account_assigned", row["email"], conn=conn)
        r = dict(row); r["status"] = "assigned"; r["assigned_to"] = device_name; r["assigned_at"] = now
        return r


def mark_account_used(email, device_name):
    with db_session() as conn:
        conn.execute("UPDATE accounts SET status='used', used_at=? WHERE email=?",
                     (get_now_str(), email))
        log_event(device_name, "account_used", email, conn=conn)


def free_account(email):
    with db_session() as conn:
        conn.execute("""UPDATE accounts SET status='available', assigned_to=NULL, assigned_at=NULL, used_at=NULL
                        WHERE email=?""", (email,))


def add_account(email, notes=""):
    email = (email or "").strip().lower()
    if not email or "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Geçersiz e-posta formatı")
    try:
        with db_session() as conn:
            conn.execute("INSERT INTO accounts (email, status, notes, created_at) VALUES (?, 'available', ?, ?)",
                         (email, notes, get_now_str()))
            return True
    except sqlite3.IntegrityError:
        return False


def add_accounts_bulk(emails):
    added = []
    skipped = []
    for raw in emails:
        e = (raw or "").strip()
        if not e:
            continue
        try:
            if add_account(e):
                added.append(e.lower())
            else:
                skipped.append({"email": e, "reason": "zaten mevcut (duplicate)"})
        except ValueError as ve:
            skipped.append({"email": e, "reason": str(ve)})
        except Exception as ex:
            skipped.append({"email": e, "reason": f"beklenmeyen hata: {ex}"})
    return {"added": added, "skipped": skipped, "total_input": len(emails)}


def list_accounts(limit=200):
    with db_session() as conn:
        rows = conn.execute("""
            SELECT a.id, a.email, a.status, a.assigned_to, a.assigned_at, a.used_at, a.notes,
                   a.created_at, a.points, a.points_updated_at, a.fingerprint_id,
                   f.name AS fp_name, f.city AS fp_city
            FROM accounts a
            LEFT JOIN fingerprints f ON a.fingerprint_id = f.id
            ORDER BY a.id DESC LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]


def total_accounts():
    with db_session() as conn:
        return conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]


def count_by_status():
    with db_session() as conn:
        rows = conn.execute("SELECT status, COUNT(*) AS cnt FROM accounts GROUP BY status").fetchall()
        d = {r["status"]: r["cnt"] for r in rows}
        d["total"] = sum(d.values())
        return d


def reset_assigned_accounts():
    with db_session() as conn:
        return conn.execute("UPDATE accounts SET status='available', assigned_to=NULL, assigned_at=NULL WHERE status='assigned'").rowcount


def reset_used_accounts():
    with db_session() as conn:
        return conn.execute("UPDATE accounts SET status='available', assigned_to=NULL, assigned_at=NULL, used_at=NULL WHERE status='used'").rowcount


def delete_account(account_id):
    with db_session() as conn:
        return conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,)).rowcount


def update_account(account_id, status=None, notes=None, email=None, points=None):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()
        if not row:
            return False
        d = dict(row)
        new_status = status if status is not None else d["status"]
        new_notes = notes if notes is not None else (d.get("notes") or "")
        new_email = email.strip().lower() if email else d["email"]
        if points is not None:
            try:
                new_points = float(points)
            except (ValueError, TypeError):
                return False
            if new_points < 0:
                return False
            new_pts_at = get_now_str()
        else:
            new_points = d.get("points") or 0.0
            new_pts_at = d.get("points_updated_at")

        if new_status == "available":
            conn.execute("""UPDATE accounts SET email=?, status='available', assigned_to=NULL,
                assigned_at=NULL, used_at=NULL, notes=?, points=?, points_updated_at=? WHERE id=?""",
                (new_email, new_notes, new_points, new_pts_at, account_id))
        elif new_status == "used":
            conn.execute("""UPDATE accounts SET email=?, status='used', used_at=COALESCE(used_at,?),
                notes=?, points=?, points_updated_at=? WHERE id=?""",
                (new_email, get_now_str(), new_notes, new_points, new_pts_at, account_id))
        else:
            conn.execute("""UPDATE accounts SET email=?, status=?, notes=?,
                points=?, points_updated_at=? WHERE id=?""",
                (new_email, new_status, new_notes, new_points, new_pts_at, account_id))
        return True


def delete_device(device_name):
    with db_session() as conn:
        return conn.execute("DELETE FROM device_status WHERE device_name = ?", (device_name,)).rowcount


def list_devices():
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM device_status ORDER BY updated_at DESC").fetchall()
        return [dict(r) for r in rows]


def update_device(device_name, status=None, message=None, last_user_email=None, clear_last_user=False):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM device_status WHERE device_name = ?", (device_name,)).fetchone()
        if not row:
            return False
        new_status = status if status is not None else row["status"]
        new_message = message if message is not None else (row["message"] or "")
        if clear_last_user:
            new_email = None
        elif last_user_email is not None:
            new_email = last_user_email.strip() or None
        else:
            new_email = row["last_user_email"]
        conn.execute("""UPDATE device_status SET status=?, message=?, last_user_email=?, updated_at=?
                        WHERE device_name=?""",
                     (new_status, new_message, new_email, get_now_str(), device_name))
        return True


# === PUAN + SOL ===
def get_sol_rate():
    with db_session() as conn:
        r = conn.execute("SELECT value FROM settings WHERE key='sol_per_10_points'").fetchone()
        try:
            return float(r["value"]) if r else 0.0
        except (ValueError, TypeError):
            return 0.0


def set_sol_rate(rate):
    try:
        rate = float(rate)
    except (ValueError, TypeError):
        raise ValueError("Geçersiz oran")
    if rate < 0:
        raise ValueError("Oran negatif olamaz")
    with db_session() as conn:
        conn.execute("INSERT INTO settings (key, value) VALUES ('sol_per_10_points', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (str(rate),))


def add_points(email, points, device_name=""):
    try:
        points = float(points)
    except (ValueError, TypeError):
        return 0.0
    if points <= 0:
        return 0.0
    rate = get_sol_rate()
    sol = (points / 10.0) * rate
    now = get_now_str()
    with db_session() as conn:
        conn.execute("UPDATE accounts SET points = COALESCE(points,0) + ?, points_updated_at=? WHERE email=?",
                     (points, now, email))
        conn.execute("INSERT INTO point_history (email, device_name, points, created_at) VALUES (?,?,?,?)",
                     (email, device_name, points, now))
        log_event(device_name or "unknown", "points_earned",
                  f"{email}: {points:.2f} pts = {sol:.8f} SOL", conn=conn)
    return sol


def get_earnings_summary(date_str=None):
    """
    date_str=None  → bugüne göre özet (saatlik = son 1 saat, günlük = bugün 00:00'dan,
                     aylık = bu ayın 1'inden, toplam = tüm zamanlar)
    date_str='YYYY-MM-DD' → o güne göre özet
    """
    rate = get_sol_rate()
    now = get_now()

    with db_session() as conn:
        acc_count = int(conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] or 0)

        def _sum(start, end=None):
            if end:
                r = conn.execute("""
                    SELECT COALESCE(SUM(points),0) AS p FROM point_history
                    WHERE datetime(REPLACE(substr(created_at,1,19),'T',' ')) >= datetime(?)
                      AND datetime(REPLACE(substr(created_at,1,19),'T',' ')) <= datetime(?)
                """, (start, end)).fetchone()
            else:
                r = conn.execute("""
                    SELECT COALESCE(SUM(points),0) AS p FROM point_history
                    WHERE datetime(REPLACE(substr(created_at,1,19),'T',' ')) >= datetime(?)
                """, (start,)).fetchone()
            return float(r["p"]) if r else 0.0

        total_all = _sum('1970-01-01 00:00:00')

        if date_str:
            try:
                dt = datetime.strptime(date_str, '%Y-%m-%d')
            except Exception:
                dt = now
                date_str = now.strftime('%Y-%m-%d')

            day_start = f"{date_str} 00:00:00"
            day_end   = f"{date_str} 23:59:59"
            month_start = dt.replace(day=1).strftime('%Y-%m-%d 00:00:00')
            if dt.month == 12:
                next_month = dt.replace(year=dt.year + 1, month=1, day=1)
            else:
                next_month = dt.replace(month=dt.month + 1, day=1)
            month_end = (next_month - timedelta(seconds=1)).strftime('%Y-%m-%d %H:%M:%S')

            daily_points   = _sum(day_start, day_end)
            monthly_points = _sum(month_start, month_end)

            rows = conn.execute("""
                SELECT strftime('%H', datetime(REPLACE(substr(created_at,1,19),'T',' '))) AS h,
                       SUM(points) AS p
                FROM point_history
                WHERE date(datetime(REPLACE(substr(created_at,1,19),'T',' '))) = ?
                GROUP BY h
            """, (date_str,)).fetchall()
            hv = {int(r["h"]): float(r["p"] or 0) for r in rows}
            hourly_vals = [hv.get(i, 0.0) for i in range(24)]
            hourly_points = (sum(hourly_vals) / 24.0) if hourly_vals else 0.0
        else:
            one_hour_ago  = (now - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S')
            day_start     = now.strftime('%Y-%m-%d 00:00:00')
            month_start   = now.replace(day=1).strftime('%Y-%m-%d 00:00:00')

            hourly_points  = _sum(one_hour_ago)
            daily_points   = _sum(day_start)
            monthly_points = _sum(month_start)

    def _sol(p):  return round((p / 10.0) * rate, 8)
    def _per(s):  return round(s / acc_count, 8) if acc_count > 0 else 0.0

    h_sol, d_sol = _sol(hourly_points), _sol(daily_points)
    m_sol, t_sol = _sol(monthly_points), _sol(total_all)

    return {
        "sol_per_10_points": rate,
        "sol_per_10_points_str": f"{rate:.8f}",
        "account_count": acc_count,
        "date": date_str,
        "hourly_points": round(hourly_points, 2),  "hourly_sol": h_sol,
        "hourly_sol_per_account":  _per(h_sol),
        "daily_points":  round(daily_points, 2),   "daily_sol":  d_sol,
        "daily_sol_per_account":   _per(d_sol),
        "monthly_points": round(monthly_points, 2),"monthly_sol": m_sol,
        "monthly_sol_per_account": _per(m_sol),
        "total_points":  round(total_all, 2),      "total_sol":  t_sol,
        "total_sol_per_account":   _per(t_sol),
    }


def get_hourly_earnings(date_str: str):
    rate = get_sol_rate()

    try:
        datetime.strptime(date_str, '%Y-%m-%d')
    except (ValueError, TypeError):
        date_str = get_now().strftime('%Y-%m-%d')

    with db_session() as conn:
        rows = conn.execute("""
            SELECT strftime('%H', datetime(REPLACE(substr(created_at,1,19),'T',' '))) AS h,
                   SUM(points) AS p
            FROM point_history
            WHERE date(datetime(REPLACE(substr(created_at,1,19),'T',' '))) = ?
            GROUP BY h
        """, (date_str,)).fetchall()
        hd = {int(r["h"]): r["p"] for r in rows}
        hourly_lbl = [f"{i:02d}:00" for i in range(24)]
        hourly_pts = [hd.get(i, 0.0) for i in range(24)]

    return {
        "date": date_str,
        "labels": hourly_lbl,
        "points": hourly_pts,
        "sol": [round((p / 10.0) * rate, 8) for p in hourly_pts],
    }


def get_monthly_for_year(year: int):
    rate = get_sol_rate()
    with db_session() as conn:
        rows = conn.execute("""
            SELECT strftime('%m', datetime(REPLACE(substr(created_at,1,19),'T',' '))) AS m,
                   SUM(points) AS p
            FROM point_history
            WHERE strftime('%Y', datetime(REPLACE(substr(created_at,1,19),'T',' '))) = ?
            GROUP BY m
        """, (str(year),)).fetchall()
        md = {int(r["m"]): float(r["p"] or 0) for r in rows}
        labels = ["Ocak","Şubat","Mart","Nisan","Mayıs","Haziran",
                  "Temmuz","Ağustos","Eylül","Ekim","Kasım","Aralık"]
        points = [md.get(i, 0.0) for i in range(1, 13)]
    return {
        "year": year,
        "labels": labels,
        "points": points,
        "sol": [round((p / 10.0) * rate, 8) for p in points],
    }


def get_daily_for_month(year: int, month: int):
    rate = get_sol_rate()
    _, dim = calendar.monthrange(year, month)
    with db_session() as conn:
        rows = conn.execute("""
            SELECT strftime('%d', datetime(REPLACE(substr(created_at,1,19),'T',' '))) AS d,
                   SUM(points) AS p
            FROM point_history
            WHERE strftime('%Y-%m', datetime(REPLACE(substr(created_at,1,19),'T',' '))) = ?
            GROUP BY d
        """, (f"{year}-{month:02d}",)).fetchall()
        dd = {int(r["d"]): float(r["p"] or 0) for r in rows}
        labels = [f"{i:02d}" for i in range(1, dim + 1)]
        points = [dd.get(i, 0.0) for i in range(1, dim + 1)]
    return {
        "year": year, "month": month,
        "labels": labels,
        "points": points,
        "sol": [round((p / 10.0) * rate, 8) for p in points],
    }


def build_charts(year=None, month=None, day_str=None):
    now = get_now()
    base = get_chart_earnings()
    charts = {}

    charts["yearly"] = base["yearly"]

    if year:
        charts["monthly"] = get_monthly_for_year(year)
    else:
        m = dict(base["monthly"]); m["year"] = now.year
        charts["monthly"] = m

    if year and month:
        charts["daily"] = get_daily_for_month(year, month)
    elif year:
        m = now.month if year == now.year else 1
        charts["daily"] = get_daily_for_month(year, m)
    else:
        d = dict(base["daily"]); d["year"] = now.year; d["month"] = now.month
        charts["daily"] = d

    if day_str:
        charts["hourly"] = get_hourly_earnings(day_str)
    else:
        h = dict(base["hourly"]); h["date"] = now.strftime('%Y-%m-%d')
        charts["hourly"] = h

    return charts


def get_chart_earnings():
    rate = get_sol_rate()
    now = get_now()

    today_str = now.strftime('%Y-%m-%d')
    month_str = now.strftime('%Y-%m')
    year_str = now.strftime('%Y')

    with db_session() as conn:
        rows = conn.execute("""
            SELECT strftime('%H', datetime(REPLACE(substr(created_at,1,19),'T',' '))) AS h, SUM(points) AS p
            FROM point_history
            WHERE date(datetime(REPLACE(substr(created_at,1,19),'T',' '))) = ?
            GROUP BY h
        """, (today_str,)).fetchall()
        hd = {int(r["h"]): r["p"] for r in rows}
        hourly_lbl = [f"{i:02d}:00" for i in range(24)]
        hourly_pts = [hd.get(i, 0.0) for i in range(24)]

        _, dim = calendar.monthrange(now.year, now.month)
        rows = conn.execute("""
            SELECT strftime('%d', datetime(REPLACE(substr(created_at,1,19),'T',' '))) AS d, SUM(points) AS p
            FROM point_history
            WHERE strftime('%Y-%m', datetime(REPLACE(substr(created_at,1,19),'T',' '))) = ?
            GROUP BY d
        """, (month_str,)).fetchall()
        dd = {int(r["d"]): r["p"] for r in rows}
        daily_lbl = [f"{i:02d}" for i in range(1, dim + 1)]
        daily_pts = [dd.get(i, 0.0) for i in range(1, dim + 1)]

        rows = conn.execute("""
            SELECT strftime('%m', datetime(REPLACE(substr(created_at,1,19),'T',' '))) AS m, SUM(points) AS p
            FROM point_history
            WHERE strftime('%Y', datetime(REPLACE(substr(created_at,1,19),'T',' '))) = ?
            GROUP BY m
        """, (year_str,)).fetchall()
        md = {int(r["m"]): r["p"] for r in rows}
        monthly_lbl = ["Ocak","Şubat","Mart","Nisan","Mayıs","Haziran","Temmuz","Ağustos","Eylül","Ekim","Kasım","Aralık"]
        monthly_pts = [md.get(i, 0.0) for i in range(1, 13)]

        rows = conn.execute("""
            SELECT strftime('%Y', datetime(REPLACE(substr(created_at,1,19),'T',' '))) AS y, SUM(points) AS p
            FROM point_history
            GROUP BY y ORDER BY y
        """).fetchall()
        yearly_lbl = [r["y"] for r in rows] if rows else [str(now.year)]
        yearly_pts = [r["p"] for r in rows] if rows else [0.0]

    def _sol(lst):
        return [round((p / 10.0) * rate, 8) for p in lst]

    return {
        "hourly":  {"labels": hourly_lbl,  "points": hourly_pts,  "sol": _sol(hourly_pts)},
        "daily":   {"labels": daily_lbl,   "points": daily_pts,   "sol": _sol(daily_pts)},
        "monthly": {"labels": monthly_lbl, "points": monthly_pts, "sol": _sol(monthly_pts)},
        "yearly":  {"labels": yearly_lbl,  "points": yearly_pts,  "sol": _sol(yearly_pts)},
    }


# === API KEY + ADMIN ===
def get_api_key_hash():
    with db_session() as conn:
        r = conn.execute("SELECT value FROM settings WHERE key='api_key_hash'").fetchone()
        return (r["value"] if r else "") or ""


def set_api_key_hash(h):
    with db_session() as conn:
        conn.execute("INSERT INTO settings (key, value) VALUES ('api_key_hash', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (h or "",))


def get_admin_user():
    with db_session() as conn:
        r = conn.execute("SELECT value FROM settings WHERE key='admin_user'").fetchone()
        return (r["value"] if r else "Admin") or "Admin"


def get_admin_pass_hash():
    with db_session() as conn:
        r = conn.execute("SELECT value FROM settings WHERE key='admin_pass_hash'").fetchone()
        return (r["value"] if r else "") or ""


def set_admin_credentials(username=None, password_hash=None):
    with db_session() as conn:
        if username is not None:
            conn.execute("INSERT INTO settings (key, value) VALUES ('admin_user', ?) "
                         "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (username,))
        if password_hash is not None:
            conn.execute("INSERT INTO settings (key, value) VALUES ('admin_pass_hash', ?) "
                         "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (password_hash,))


# === GÖREV LOGLARI ===
def add_task_log(email, device_name, task_id, task_type, amount, duration,
                 source, status, points, attempt_id="", report_id=""):
    with db_session() as conn:
        cur = conn.execute("""
            INSERT INTO task_logs (email, device_name, task_id, task_type, amount, duration,
                                   source, status, points, attempt_id, report_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            email or "", device_name or "",
            str(task_id) if task_id is not None else "",
            task_type or "",
            float(amount) if amount is not None else None,
            float(duration) if duration is not None else None,
            source or "", status or "",
            float(points) if points is not None else 0.0,
            attempt_id or "", report_id or "",
            get_now_str(),
        ))
        return cur.lastrowid


def list_task_logs(limit=200, device_name=None, email=None):
    with db_session() as conn:
        sql = "SELECT * FROM task_logs WHERE 1=1"
        params = []
        if device_name:
            sql += " AND device_name = ?"; params.append(device_name)
        if email:
            sql += " AND email LIKE ?"; params.append(f"%{email}%")
        sql += " ORDER BY id DESC LIMIT ?"; params.append(limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def task_log_stats():
    with db_session() as conn:
        total = conn.execute("SELECT COUNT(*) FROM task_logs").fetchone()[0]
        completed = conn.execute("SELECT COUNT(*) FROM task_logs WHERE status='completed'").fetchone()[0]
        failed = conn.execute("SELECT COUNT(*) FROM task_logs WHERE status='failed'").fetchone()[0]
        return {"total": total, "completed": completed, "failed": failed}