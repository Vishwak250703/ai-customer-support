import pytest

from app.config import settings
from app.core import retrieval
from app.core.retrieval import Entry, KnowledgeIndex, knowledge, split_text


@pytest.mark.parametrize("query,lang,article", [
    ("Versandkosten", "de", "shipping-cost"),
    ("Kann man die Mühle in die Spülmaschine tun", "de", "clean-grinder"), ("cancel my subscription", "en", "subscription-cancel"),
    ("Is there a warranty on the grinder?", "en", "warranty"),
])
def test_finds_the_article(client, query, lang, article):
    assert knowledge.search(query, lang)[0].entry.article == article


def test_typos_still_find_the_article(client):
    assert "shipping-abroad" in [h.entry.article for h in knowledge.search("versand nach östereich", "de")[:2]]


def test_language_filter(client):
    assert {h.entry.language for h in knowledge.search("Espresso", "en")} == {"en"}


def test_unrelated_question_scores_low(client):
    hits = knowledge.search("Who won the football match yesterday?", "en")
    assert not hits or hits[0].score < 0.3


def test_follow_up_uses_the_previous_question(client):
    assert knowledge.search("Und in die Schweiz?", "de", context="Was kostet der Versand?")[0].entry.article == "shipping-abroad"


def test_hybrid_mode_fuses_both_rankings(monkeypatch):
    class FakeDense:
        def __init__(self, entries): pass
        def rank(self, query, usable): return [1, 0]
    monkeypatch.setattr(settings, "RETRIEVAL_MODE", "hybrid")
    monkeypatch.setattr(retrieval, "DenseIndex", FakeDense)
    index = KnowledgeIndex()
    index.rebuild([Entry("a", "a", "Shipping cost", "x"), Entry("b", "b", "Lieferung ins Ausland", "y")])
    assert [h.entry.id for h in index.search("What about Vienna?")] == ["b", "a"]


def test_split_text_keeps_everything_and_overlaps():
    words = [f"w{i}" for i in range(600)]
    chunks = split_text(" ".join(words) + "\n\nLast paragraph.")
    assert all(len(c) <= 1100 for c in chunks)
    assert set(words) <= set(" ".join(chunks).split()) and "Last paragraph." in chunks[-1]
