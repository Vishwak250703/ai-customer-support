"""HTTP level: widget API, permissions, dashboard, WhatsApp, GDPR."""
import hashlib
import hmac
import json
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, inspect, text

from app import database
from app.config import settings
from app.core.retrieval import knowledge
from app.models import db_models as m
from app.services.gdpr_service import gdpr_service

API = "/api/v1"


def session(client):
    return client.post(f"{API}/chat/session").json()["session_id"]


def test_health_and_pages(client):
    assert client.get("/health").json()["knowledge_entries"] == 58
    assert "widget.js" in client.get("/").text
    r = client.get("/widget.js")
    assert r.headers["access-control-allow-origin"] == "*" and "javascript" in r.headers["content-type"]


def test_stream_history_feedback(client):
    sid = session(client)
    r = client.post(f"{API}/chat/stream", json={"session_id": sid, "message": "How much is shipping?"})
    events = [json.loads(line[6:]) for line in r.text.split("\n\n") if line]
    assert events[0]["type"] == "start" and events[-1]["type"] == "done"
    done = events[-1]
    assert client.post(f"{API}/chat/feedback", json={"session_id": sid, "message_id": done["message_id"], "helpful": False}).status_code == 200
    history = client.post(f"{API}/chat/history", json={"session_id": sid}).json()
    assert [x["role"] for x in history["messages"]] == ["user", "assistant"]


def test_feedback_only_for_own_messages(client):
    a, b = session(client), session(client)
    mid = client.post(f"{API}/chat/message", json={"session_id": a, "message": "Hallo"}).json()["message_id"]
    client.post(f"{API}/chat/message", json={"session_id": b, "message": "Hallo"})
    assert client.post(f"{API}/chat/feedback", json={"session_id": b, "message_id": mid, "helpful": True}).status_code == 404


@pytest.mark.parametrize("sid", ["wa_4915550000101", "sample_001", "web_123", "web_" + "z" * 32])
def test_foreign_session_ids_are_rejected(client, sid):
    """v1 let anyone continue the WhatsApp chat of any phone number."""
    assert client.post(f"{API}/chat/message", json={"session_id": sid, "message": "hi"}).status_code == 422
    assert client.post(f"{API}/chat/history", json={"session_id": sid}).status_code == 422


@pytest.mark.parametrize("body", [{"message": ""}, {"message": "   "}, {"message": "x" * 9000}, {}])
def test_bad_messages(client, body):
    assert client.post(f"{API}/chat/message", json=body).status_code == 422


def test_rate_limit_is_per_ip(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 3)
    codes = [client.post(f"{API}/chat/message", json={"message": "Hallo"}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    monkeypatch.setattr(settings, "CLIENT_IP_HEADER", "cf-connecting-ip")
    assert client.post(f"{API}/chat/message", json={"message": "Hallo"}, headers={"cf-connecting-ip": "5.5.5.5"}).status_code == 200


def test_contact_form_and_team_preview(client, slack):
    sid = session(client)
    client.post(f"{API}/chat/message", json={"session_id": sid, "message": "human please"})
    preview = client.post(f"{API}/chat/team-preview", json={"session_id": sid}).json()["ticket"]
    assert preview["waiting_for_contact"]
    assert client.post(f"{API}/chat/contact", json={"session_id": sid, "email": "not-an-email"}).status_code == 422
    assert client.post(f"{API}/chat/contact", json={"session_id": sid, "email": "max@example.com"}).status_code == 200
    assert len(slack.sent) == 1
    assert client.post(f"{API}/chat/contact", json={"session_id": sid, "email": "max@example.com"}).status_code == 409


# ── Permissions ───────────────────────────────────────────────────────────────

PROTECTED = [("get", "/admin/metrics"), ("get", "/admin/conversations"), ("get", "/admin/handoffs"), ("get", "/kb/faqs")]
STAFF_ONLY = [("get", "/admin/conversations/export/csv"), ("get", "/orders"), ("get", "/orders/BG-10421"), ("get", "/settings"),
              ("get", "/admin/users"), ("get", "/admin/channels"), ("get", "/gdpr/audit-log"), ("delete", "/kb/faqs/x"),
              ("post", "/admin/handoffs/x/resolve"), ("post", "/admin/channels/slack/test")]


@pytest.mark.parametrize("method,path", PROTECTED + STAFF_ONLY)
def test_login_required(client, method, path):
    assert getattr(client, method)(API + path).status_code == 401


@pytest.mark.parametrize("method,path", STAFF_ONLY)
def test_demo_visitor_cannot_touch_anything(client, viewer, method, path):
    assert getattr(client, method)(API + path, headers=viewer, **({"json": {}} if method == "post" else {})).status_code == 403


def test_demo_visitor_sees_only_sample_chats(client, viewer, admin, new_chat):
    chat = new_chat()
    chat("Gibt es hier geheime Dinge zu kaufen?")
    cid = chat.conv.id
    for who, expected in ((viewer, 404), (admin, 200)):
        assert client.get(f"{API}/admin/conversations/{cid}", headers=who).status_code == expected
    listed = client.get(f"{API}/admin/conversations?limit=200", headers=viewer).json()
    assert listed and all(c["is_sample"] for c in listed)
    assert "geheime" not in client.get(f"{API}/admin/metrics", headers=viewer).text
    assert "geheime" in client.get(f"{API}/admin/metrics", headers=admin).text


def test_demo_login_is_off_for_real_shops(client, viewer, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    assert client.post(f"{API}/auth/demo").status_code == 404
    assert client.get(f"{API}/admin/metrics", headers=viewer).status_code == 401


def test_agent_cannot_manage_users(client, admin):
    body = {"email": "agent@example.com", "password": "long-enough-pass", "role": "agent"}
    assert client.post(f"{API}/admin/users", json=body, headers=admin).status_code == 200
    token = client.post(f"{API}/auth/token", data={"username": body["email"], "password": body["password"]}).json()["access_token"]
    agent = {"Authorization": f"Bearer {token}"}
    assert client.get(f"{API}/settings", headers=agent).status_code == 200
    assert client.get(f"{API}/admin/users", headers=agent).status_code == 403


def test_login_is_rate_limited(client):
    codes = [client.post(f"{API}/auth/token", data={"username": "admin@example.com", "password": "x"}).status_code for _ in range(11)]
    assert codes[0] == 401 and codes[-1] == 429


# ── Metrics ───────────────────────────────────────────────────────────────────

def test_metrics_definitions(client, admin, new_chat):
    solved, escalated, opened, unhappy = (new_chat() for _ in range(4))
    solved("Was kostet der Versand?")
    escalated("Was kostet der Versand?")
    escalated("Mensch bitte")
    opened("Hallo")
    answer = unhappy("Was kostet der Versand?")
    client.post(f"{API}/chat/feedback", json={"session_id": unhappy.session, "message_id": answer["message_id"], "helpful": False})
    data = client.get(f"{API}/admin/metrics?days=1&include_sample=false", headers=admin).json()
    assert (data["solved"], data["escalated"], data["open"], data["total"]) == (1, 1, 2, 4)
    assert data["solve_rate"] == 0.5 and data["response_ms_p50"] is not None and data["sample_conversations"] == 0


def test_sample_data_is_labelled(client, viewer):
    data = client.get(f"{API}/admin/metrics", headers=viewer).json()
    assert data["sample_conversations"] == 110 == data["total"] and len(data["by_day"]) == 30


def test_csv_cannot_run_formulas(client, admin, new_chat, db):
    chat = new_chat()
    chat("Hallo")
    chat.conv.customer_name = "=HYPERLINK(1)"
    db.commit()
    assert "'=HYPERLINK" in client.get(f"{API}/admin/conversations/export/csv", headers=admin).text


# ── Knowledge base ────────────────────────────────────────────────────────────

def test_edited_and_deleted_faqs_leave_the_index(client, admin):
    """v1 kept answering from deleted FAQs."""
    def found():
        return [h.entry.text for h in knowledge.search("Verkauft ihr Zebratassen?", "de")]
    body = {"question": "Verkauft ihr Zebratassen?", "answer": "Ja, für 12 €.", "language": "de"}
    faq = client.post(f"{API}/kb/faqs", json=body, headers=admin).json()
    assert found()[0] == "Ja, für 12 €."
    client.put(f"{API}/kb/faqs/{faq['id']}", json={"answer": "Nein, nicht mehr."}, headers=admin)
    assert found()[0] == "Nein, nicht mehr."
    client.delete(f"{API}/kb/faqs/{faq['id']}", headers=admin)
    assert not [t for t in found() if "12 €" in t or "nicht mehr" in t]


def test_upload_checks(client, admin):
    def upload(name, content):
        return client.post(f"{API}/kb/documents/upload", files={"file": (name, content)}, headers=admin)
    assert upload("x.exe", b"MZ").status_code == 400
    assert upload("fake.pdf", b"<html>").status_code == 400
    assert upload("big.txt", b"a" * (5 * 1024 * 1024 + 1)).status_code == 400
    doc = upload("agb.txt", "Der Giraffenrabatt beträgt 7 Prozent.".encode()).json()
    assert doc["is_indexed"] and "Giraffen" in knowledge.search("Giraffenrabatt", "en")[0].entry.text
    client.delete(f"{API}/kb/documents/{doc['id']}", headers=admin)
    assert not knowledge.search("Giraffenrabatt", "en")


def test_settings(client, admin):
    assert client.put(f"{API}/settings", json={"business_timezone": "Mars/Base"}, headers=admin).status_code == 422
    r = client.put(f"{API}/settings", json={"rate_limit_per_minute": 20}, headers=admin)
    assert r.json()["rate_limit_per_minute"] == 20
    assert not [k for k in r.json() if "token" in k or "key" in k]


# ── GDPR ──────────────────────────────────────────────────────────────────────

def test_erasure_really_removes_the_text(client, admin, new_chat, db):
    """v1 reported success but kept every message."""
    chat = new_chat()
    chat("Mensch bitte, ich wohne Lindenweg 5. erase.me@example.com")
    cid = chat.conv.id
    exported = client.post(f"{API}/gdpr/export", json={"identifier": "Erase.Me@example.com"}, headers=admin).json()
    assert "Lindenweg" in str(exported["conversations"])
    r = client.post(f"{API}/gdpr/delete", json={"identifier": "erase.me@example.com"}, headers=admin).json()
    assert r["messages_anonymized"] == 2
    db.expire_all()
    conv = db.get(m.Conversation, cid)
    assert "Lindenweg" not in str([x.content for x in conv.messages]) and conv.customer_email == "[DELETED]"
    log = client.get(f"{API}/gdpr/audit-log", headers=admin).text + client.get(f"{API}/gdpr/deletion-requests", headers=admin).text
    assert "erase.me@example.com" not in log


def test_retention(new_chat, db):
    old, recent = new_chat(), new_chat()
    old("Hallo")
    recent("Hallo")
    old.conv.updated_at = m.now_utc() - timedelta(days=100)
    db.commit()
    assert gdpr_service.delete_expired(db, days=90) == 1
    assert recent.conv


# ── WhatsApp ──────────────────────────────────────────────────────────────────

def test_whatsapp_handshake(client, monkeypatch):
    monkeypatch.setattr(settings, "WHATSAPP_VERIFY_TOKEN", "secret")
    url = f"{API}/whatsapp/webhook?hub.mode=subscribe&hub.challenge=42&hub.verify_token="
    assert client.get(url + "secret").text == "42"
    assert client.get(url + "wrong").status_code == 403


def test_whatsapp_message(client, monkeypatch):
    sent = []
    monkeypatch.setattr("app.api.whatsapp.whatsapp_service.send_text", lambda to, text: sent.append((to, text)))
    monkeypatch.setattr(settings, "WHATSAPP_APP_SECRET", "s3cret")
    body = json.dumps({"entry": [{"changes": [{"value": {"messages": [
        {"id": "wamid.1", "from": "4915550000101", "type": "text", "text": {"body": "Wo ist meine Bestellung?"}}]}}]}]}).encode()
    good = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()

    assert client.post(f"{API}/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=00"}).status_code == 403
    for _ in range(2):       # Meta may deliver the same message twice
        assert client.post(f"{API}/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": good}).status_code == 200
    assert len(sent) == 1 and "BG-10421" in sent[0][1]


def test_unsigned_whatsapp_is_rejected_in_production(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    assert client.post(f"{API}/whatsapp/webhook", content=b"{}").status_code == 403


# ── Database ──────────────────────────────────────────────────────────────────

def test_v1_database_gets_the_new_columns():
    old = create_engine("sqlite:///:memory:", poolclass=database.StaticPool)
    m.Base.metadata.create_all(old)
    with old.begin() as conn:
        conn.execute(text("ALTER TABLE conversations DROP COLUMN customer_email"))
    database._add_missing_columns(old)
    assert "customer_email" in {c["name"] for c in inspect(old).get_columns("conversations")}
