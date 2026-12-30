"""
Decides the reply language in code, not in the prompt.

Lesson from sme-docassist: German sources pull a model into German answers even when the question
is English. Something this easy to decide deterministically shouldn't be left to the model.
"""
import re
from typing import Optional

_WORDS = {
    "de": set("""der die das den dem ein eine einen einer mein meine meinen meiner ich du ihr wir sie es ist sind
        war habe hab hat habt haben kann kannst könnt können nicht kein keine und oder aber mit für von bei zu zum zur auf
        aus an im in wie was wann wo warum wieso welche welcher welches wer bitte danke hallo moin noch schon
        auch nur mal gibt geht wird wurde werden möchte will brauche bestellung paket lieferung versand rechnung
        zurück geld kaffee euch eure euer uns mir mich dich sich dass wenn nach ab bis über kostet""".split()),
    "en": set("""the a an my your our i you we they it is are was were have has had can could do does did don't
        not no and or but with for from at to on of in how what when where why which who please thanks thank
        hello hi hey still already also only get got will would should want need order parcel package delivery
        shipping invoice return refund money coffee me us this that there if after until about cost much many""".split()),
}
_SHARED = _WORDS["de"] & _WORDS["en"]
# Enough to notice "this is neither German nor English" and let the model mirror the language
_OTHER = set("""le la les des une est je vous nous mon ma où quand comment merci bonjour pour avec pas
    el los las una es mi dónde cuándo cómo gracias hola para con por qué está pedido
    il lo gli di che è mio mia dove quando grazie ciao sono ordine
    bir ve benim nerede ne zaman teşekkürler merhaba sipariş için
    gdzie jest moje kiedy dziękuję dzień dobry zamówienie nie""".split()) - _WORDS["de"] - _WORDS["en"]


def detect(text: str) -> Optional[str]:
    """'de', 'en', 'other', or None when the text gives no signal ("BG-10421", "ok")."""
    # Case matters: "IT" (Informationstechnik) is not the English word "it"
    words = [w.lower() if not (w.isupper() and len(w) > 1) or text.isupper() else "" for w in
             re.findall(r"[^\W\d_]+(?:'[a-z]+)?", text)]
    de = sum(w in _WORDS["de"] and w not in _SHARED for w in words)
    en = sum(w in _WORDS["en"] and w not in _SHARED for w in words)
    other = sum(w in _OTHER for w in words)
    if re.search(r"[äöüß]", text.lower()):
        de += 1
    if other >= 2 and other > max(de, en):
        return "other"
    if de == en:
        return None
    return "de" if de > en else "en"


def resolve(text: str, previous: Optional[str], hint: Optional[str], default: str) -> str:
    """Message first, then the language of the conversation, then the widget setting."""
    return detect(text) or previous or (hint if hint in ("de", "en") else None) or default


def canned(lang: str) -> str:
    """Fixed texts exist in German and English; every other language gets English."""
    return "de" if lang == "de" else "en"
