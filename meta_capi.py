"""
PressKitLive — Meta Dönüşümler API (CAPI) Modülü

Ortam değişkenleri:
  META_PIXEL_ID         Piksel ID (varsayılan: 2634547090326110)
  META_CAPI_TOKEN       CAPI erişim belirteci (KODDA YAZILMAZ; boşsa CAPI gönderilmez)
  META_TEST_EVENT_CODE  Test Events kodu (boşsa test_event_code gönderilmez)

Kişisel veri kuralları:
  - T.C. kimlik no ve kart bilgisi bu modüle ASLA girmez / gönderilmez.
  - E-posta ve telefon yalnızca SHA-256 hash'li gönderilir.
  - CAPI yalnızca kullanıcı çerez onayı verdiyse (consent=True) çalışır.
"""

import os
import re
import json
import time
import hashlib
import threading
import urllib.request

import db

GRAPH_VERSION = "v21.0"
DEFAULT_PIXEL_ID = "2634547090326110"


def get_pixel_id():
    return os.getenv("META_PIXEL_ID", DEFAULT_PIXEL_ID).strip()


def _token():
    return os.getenv("META_CAPI_TOKEN", "").strip()


def _test_code():
    return os.getenv("META_TEST_EVENT_CODE", "").strip()


# ---------------------------------------------------------------------------
# Hashing / normalizasyon
# ---------------------------------------------------------------------------
def sha256_hex(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_email(email):
    e = (email or "").strip().lower()
    return sha256_hex(e) if e and "@" in e else None


def hash_phone(phone):
    """Telefonu yalnızca rakamlara indirger, TR ülke kodunu ekler, hash'ler."""
    digits = re.sub(r"\D", "", phone or "")
    if not digits:
        return None
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        digits = "90" + digits[1:]
    elif len(digits) == 10:
        digits = "90" + digits
    return sha256_hex(digits)


def hash_external_id(value):
    v = str(value or "").strip()
    return sha256_hex(v) if v else None


def _clean(d):
    return {k: v for k, v in d.items() if v not in (None, "", [])}


def build_user_data(email_hash=None, phone_hash=None, external_id_hash=None,
                    ip=None, user_agent=None, fbp=None, fbc=None):
    return _clean({
        "em": [email_hash] if email_hash else None,
        "ph": [phone_hash] if phone_hash else None,
        "external_id": [external_id_hash] if external_id_hash else None,
        "client_ip_address": ip,
        "client_user_agent": user_agent,
        "fbp": fbp,
        "fbc": fbc,
    })


def request_ip(handler):
    """Railway/proxy arkasında gerçek istemci IP'si."""
    xff = handler.headers.get("X-Forwarded-For", "")
    if xff:
        return xff.split(",")[0].strip()
    return handler.client_address[0] if handler.client_address else None


# ---------------------------------------------------------------------------
# CAPI gönderimi
# ---------------------------------------------------------------------------
def _post_events(events):
    token = _token()
    pixel = get_pixel_id()
    if not token or not pixel or not events:
        return
    body = {"data": events}
    code = _test_code()
    if code:
        body["test_event_code"] = code
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{pixel}/events?access_token={token}"
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            resp.read()
    except Exception as e:
        # Belirteç URL'de olduğu için hata mesajından ayıklanır.
        msg = str(e).replace(token, "***")
        print(f"[meta-capi] gönderim hatası: {msg}")


def send_events(events):
    """Olayları arka plan thread'inde gönderir (istek süresini uzatmaz)."""
    if not _token():
        return
    threading.Thread(target=_post_events, args=(events,), daemon=True).start()


def make_event(name, event_id, source_url, user_data, custom_data=None):
    ev = {
        "event_name": name,
        "event_time": int(time.time()),
        "event_id": str(event_id),
        "action_source": "website",
        "event_source_url": source_url or "https://presskitlive.com/",
        "user_data": user_data,
    }
    if custom_data:
        ev["custom_data"] = custom_data
    return ev


# ---------------------------------------------------------------------------
# Tablolar: tekilleştirme + checkout bağlamı (yalnızca hash'li veri)
# ---------------------------------------------------------------------------
def _ensure_tables():
    with db.get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS meta_events_sent (
                event_key TEXT PRIMARY KEY,
                created_at INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS meta_checkout_ctx (
                token TEXT PRIMARY KEY,
                consent INTEGER NOT NULL DEFAULT 0,
                email_hash TEXT,
                phone_hash TEXT,
                fbp TEXT,
                fbc TEXT,
                ip TEXT,
                user_agent TEXT,
                source_url TEXT,
                created_at INTEGER NOT NULL
            )
        """)


def claim_event(event_key):
    """True = ilk kez (gönderilebilir), False = daha önce işlendi (tekrar etme)."""
    _ensure_tables()
    with db.get_connection() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO meta_events_sent (event_key, created_at) VALUES (?, ?)",
            (event_key, int(time.time())),
        )
        return cur.rowcount == 1


def save_checkout_ctx(token, consent, email, phone, fbp, fbc, ip, user_agent, source_url):
    """iyzico token'ı için tarayıcı bağlamını saklar (e-posta/telefon yalnızca hash)."""
    if not token:
        return
    _ensure_tables()
    with db.get_connection() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO meta_checkout_ctx
               (token, consent, email_hash, phone_hash, fbp, fbc, ip, user_agent, source_url, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (token, 1 if consent else 0, hash_email(email), hash_phone(phone),
             fbp or None, fbc or None, ip, user_agent, source_url, int(time.time())),
        )


def get_checkout_ctx(token):
    if not token:
        return None
    _ensure_tables()
    with db.get_connection() as conn:
        row = conn.execute("SELECT * FROM meta_checkout_ctx WHERE token = ?", (token,)).fetchone()
        return dict(row) if row else None


# ---------------------------------------------------------------------------
# Yüksek seviye akışlar
# ---------------------------------------------------------------------------
def send_trial_signup(manager, consent, fbp, fbc, source_url, handler, phone=""):
    """Deneme kaydı: CompleteRegistration + StartTrial (event_id = yeni kullanıcı id)."""
    if not consent:
        return
    ud = build_user_data(
        email_hash=hash_email(manager.get("email")),
        phone_hash=hash_phone(phone or manager.get("phone")),
        external_id_hash=hash_external_id(manager.get("id")),
        ip=request_ip(handler),
        user_agent=handler.headers.get("User-Agent"),
        fbp=fbp, fbc=fbc,
    )
    eid = manager["id"]
    send_events([
        make_event("CompleteRegistration", eid, source_url, ud, {"content_name": "PressKitLive Deneme"}),
        make_event("StartTrial", eid, source_url, ud, {"value": 0, "currency": "TRY"}),
    ])


def handle_purchase(verify_res, token, plans, handler):
    """
    iyzico callback doğrulaması başarılıysa Purchase üretir.
    Sunucu tarafında GERÇEKTEN doğrulanmış ödeme gerekir (paymentId + SUCCESS).
    event_id = iyzico paymentId; aynı paymentId ikinci kez işlenmez (yenileme/yeniden yükleme).

    Dönüş: tarayıcı Purchase'ı için dict {eventId, value, currency, contentName} veya None.
    """
    if not isinstance(verify_res, dict):
        return None
    if verify_res.get("error"):
        return None  # iyzico doğrulaması çalışmadı (mock/fallback) -> Purchase yok
    if str(verify_res.get("status", "")).lower() != "success":
        return None
    if str(verify_res.get("paymentStatus", "")).upper() != "SUCCESS":
        return None
    payment_id = str(verify_res.get("paymentId") or "").strip()
    if not payment_id:
        return None

    if not claim_event(f"purchase:{payment_id}"):
        return None  # tekrar

    plan_id = None
    m = re.match(r"BASKET_([a-z]+)_", str(verify_res.get("basketId", "")))
    if m:
        plan_id = m.group(1)
    plan = (plans or {}).get(plan_id) if plan_id else None

    try:
        value = float(verify_res.get("paidPrice"))
    except (TypeError, ValueError):
        try:
            value = float(plan["price"]) if plan else 0.0
        except Exception:
            value = 0.0
    content_name = plan["name"] if plan else (plan_id or "PressKitLive Abonelik")

    ctx = get_checkout_ctx(token) or {}
    if ctx.get("consent"):
        ud = build_user_data(
            email_hash=ctx.get("email_hash"),
            phone_hash=ctx.get("phone_hash"),
            ip=ctx.get("ip") or request_ip(handler),
            user_agent=ctx.get("user_agent") or handler.headers.get("User-Agent"),
            fbp=ctx.get("fbp"), fbc=ctx.get("fbc"),
        )
        send_events([make_event(
            "Purchase", payment_id, ctx.get("source_url"), ud,
            {"value": value, "currency": "TRY", "content_name": content_name},
        )])

    return {"eventId": payment_id, "value": value, "currency": "TRY", "contentName": content_name}
