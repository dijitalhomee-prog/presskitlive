"""
Meta Pixel / CAPI birim testleri (ağ çağrısı yok, geçici DB).
Çalıştır: python3 test_meta_capi.py
"""
import os
import tempfile
import hashlib

import db
db.DB_PATH = os.path.join(tempfile.mkdtemp(), "t.db")
os.makedirs(os.path.dirname(db.DB_PATH), exist_ok=True)

import meta_capi

sent = []
meta_capi.send_events = lambda evs: sent.extend(evs)


class H:
    headers = {"User-Agent": "UA", "X-Forwarded-For": "1.2.3.4, 5.6.7.8"}
    client_address = ("127.0.0.1", 1)


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def test_hash():
    assert meta_capi.hash_email("  Foo@Bar.com ") == sha("foo@bar.com")
    assert meta_capi.hash_phone("0537 627 44 15") == sha("905376274415")
    assert meta_capi.hash_phone("+90 537 627 44 15") == sha("905376274415")
    assert meta_capi.hash_phone("") is None
    assert meta_capi.request_ip(H) == "1.2.3.4"


def test_purchase():
    plans = {"pro": {"name": "Pro Menajer Ajansı (10 Sanatçı)", "price": "5880.00"}}
    ok = {"status": "success", "paymentStatus": "SUCCESS", "paymentId": "PAY1",
          "paidPrice": 5880.0, "basketId": "BASKET_pro_2026"}
    meta_capi.save_checkout_ctx("tok1", True, "a@b.com", "05376274415", "fb.1.x", None, "9.9.9.9", "UA2", "https://presskitlive.com/")
    r = meta_capi.handle_purchase(ok, "tok1", plans, H)
    assert r and r["eventId"] == "PAY1" and r["value"] == 5880.0
    assert len(sent) == 1 and sent[0]["event_name"] == "Purchase" and sent[0]["event_id"] == "PAY1"
    ud = sent[0]["user_data"]
    assert ud["em"] == [sha("a@b.com")] and ud["ph"] == [sha("905376274415")]
    assert "identityNumber" not in str(sent[0])
    # tekrar -> yok
    assert meta_capi.handle_purchase(ok, "tok1", plans, H) is None and len(sent) == 1
    # mock/doğrulanmamış -> yok
    assert meta_capi.handle_purchase({"status": "success", "paymentStatus": "SUCCESS", "token": "t", "error": "x"}, "t", plans, H) is None
    assert meta_capi.handle_purchase({"status": "failure", "paymentId": "P2"}, "t", plans, H) is None
    # onaysız -> tarayıcıya dön, CAPI yok
    meta_capi.save_checkout_ctx("tok3", False, "a@b.com", "", None, None, None, None, None)
    n = len(sent)
    r = meta_capi.handle_purchase(dict(ok, paymentId="PAY3"), "tok3", plans, H)
    assert r and len(sent) == n


def test_signup():
    n = len(sent)
    mgr = {"id": "u123", "email": "x@y.com", "phone": "05376274415"}
    meta_capi.send_trial_signup(mgr, False, None, None, None, H)
    assert len(sent) == n
    meta_capi.send_trial_signup(mgr, True, None, None, None, H)
    names = [e["event_name"] for e in sent[n:]]
    assert names == ["CompleteRegistration", "StartTrial"]
    assert all(e["event_id"] == "u123" for e in sent[n:])


if __name__ == "__main__":
    test_hash(); test_purchase(); test_signup()
    print("✅ meta_capi testleri geçti")
