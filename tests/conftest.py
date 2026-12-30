import json
import os
import re

os.environ.update(DATABASE_URL="sqlite:///:memory:", LLM_PROVIDER="none", DEMO_MODE="true", ADMIN_EMAIL="admin@example.com",
                  ADMIN_PASSWORD="correct-horse-battery", SLACK_WEBHOOK_URL="", ALERT_EMAIL="", RESEND_API_KEY="", SMTP_HOST="",
                  HELPDESK_PROVIDER="", REDIS_URL="", ENVIRONMENT="development", SHOP_ID="bruehgarten", RETRIEVAL_MODE="lexical",
                  PUBLIC_URL="", CLIENT_IP_HEADER="", USE_TRUSTSTORE="false", SENTRY_DSN="", WHATSAPP_VERIFY_TOKEN="", WHATSAPP_APP_SECRET="")

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import database  # noqa: E402
from app.config import Settings, settings  # noqa: E402
from app.core.engine import AnswerCache, Turn, engine  # noqa: E402
from app.core.llm import LLMClient  # noqa: E402
from app.main import app  # noqa: E402
from app.models import db_models as m  # noqa: E402
from app.services import handoff_service as handoffs  # noqa: E402
from app.services import notifiers  # noqa: E402
from app.shop import get_shop  # noqa: E402
from app.utils.rate_limiter import rate_limiter  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean(client, monkeypatch):
    """Every test starts without an LLM, chats or limits, and sends alerts synchronously."""
    rate_limiter.reset()
    engine.llm = LLMClient(Settings(_env_file=None, LLM_PROVIDER="none"))
    engine.cache = AnswerCache()
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 1000)
    monkeypatch.setattr(handoffs, "RETRY_WAIT", (0, 0, 0))

    def now(self, queued, ticket, handoff_id):
        for notifier, delivery_id in queued:
            self._deliver(notifier, delivery_id, ticket, handoff_id)

    monkeypatch.setattr(handoffs.HandoffService, "_run_in_background", now)
    monkeypatch.setattr(get_shop().hours, "is_open", lambda *a: True)
    yield
    with database.SessionLocal() as db:
        for conv in db.query(m.Conversation).filter(m.Conversation.is_sample.isnot(True)):
            db.delete(conv)
        db.commit()


@pytest.fixture
def db():
    with database.SessionLocal() as session:
        yield session


class Chat:
    """One customer conversation."""
    count = 0

    def __init__(self, db, **turn):
        Chat.count += 1
        self.db, self.turn = db, turn
        self.session = turn.pop("session_id", f"web_{Chat.count:032x}")

    def __call__(self, text: str) -> dict:
        return engine.reply(self.db, Turn(session_id=self.session, message=text, **self.turn))

    def events(self, text: str) -> list:
        return list(engine.run(self.db, Turn(session_id=self.session, message=text, **self.turn)))

    @property
    def conv(self) -> m.Conversation:
        self.db.expire_all()
        return self.db.query(m.Conversation).filter_by(session_id=self.session).one()


@pytest.fixture
def chat(db):
    return Chat(db)


@pytest.fixture
def new_chat(db):
    return lambda **turn: Chat(db, **turn)


class FakeLLM:
    """Speaks the real streaming protocol, so parsing, fallback and headers are tested too."""

    def __init__(self, provider="groq", **cfg):
        self.replies, self.requests = [], []
        keys = {"groq": {"GROQ_API_KEY": "k"}, "anthropic": {"ANTHROPIC_API_KEY": "k"},
                "openai_compatible": {"LLM_BASE_URL": "https://eu.example/v1", "LLM_API_KEY": "k", "LLM_MODEL": "m1",
                                      "LLM_FALLBACK_MODELS": "m2"}}[provider]
        self.client = LLMClient(Settings(_env_file=None, LLM_PROVIDER=provider, **{**keys, **cfg}), httpx.MockTransport(self._answer))

    def say(self, *replies) -> "FakeLLM":
        self.replies += replies
        return self

    @property
    def prompts(self) -> list:
        return [json.loads(r.content) for r in self.requests]

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = self.replies.pop(0) if self.replies else 500
        if isinstance(reply, int):
            return httpx.Response(reply, headers={"retry-after": "30"}, json={"error": "nope"})
        if "response_format" in json.loads(request.content):
            content = reply
            if match := re.match(r"(ANSWER|SMALLTALK|NO_ANSWER|ESCALATE|OUT_OF_SCOPE)[: ]*([^\n]*)\n?(.*)", reply, re.S):
                kind, ids, text = match.groups()
                content = json.dumps({"decision": kind, "sources": re.findall(r"A\d+|ORDER", ids), "reply": text})
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": content}}]})
        pieces = [reply[i: i + 7] for i in range(0, len(reply), 7)]
        if "anthropic" in str(request.url):
            events = [{"type": "content_block_delta", "delta": {"type": "text_delta", "text": p}} for p in pieces]
        else:
            events = [{"choices": [{"delta": {"content": p}}]} for p in pieces]
        body = "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"
        return httpx.Response(200, text=body)


@pytest.fixture
def llm():
    fake = FakeLLM()
    engine.llm = fake.client
    return fake


@pytest.fixture
def text_llm():
    """A provider without enforced JSON: streams a decision line, then the reply."""
    fake = FakeLLM("openai_compatible")
    engine.llm = fake.client
    return fake


class FakeChannel:
    name = "slack"

    def __init__(self):
        self.sent, self.fail_times = [], 0

    def configured(self):
        return True

    def send(self, ticket):
        if self.fail_times:
            self.fail_times -= 1
            raise RuntimeError("Slack answered 500")
        self.sent.append(ticket)


@pytest.fixture
def slack(monkeypatch):
    channel = FakeChannel()
    monkeypatch.setattr(notifiers, "NOTIFIERS", [channel])
    return channel


def _login(client, path, **kw):
    return {"Authorization": f"Bearer {client.post(path, **kw).json()['access_token']}"}


@pytest.fixture
def admin(client):
    return _login(client, "/api/v1/auth/token", data={"username": "admin@example.com", "password": "correct-horse-battery"})


@pytest.fixture
def viewer(client):
    return _login(client, "/api/v1/auth/demo")
