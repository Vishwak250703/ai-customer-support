"""
Rule-based routing: runs before any LLM call.

Rules handle the cases where a wrong answer is expensive (safety, legal, privacy, "I want a human")
or where code is simply better than a model (order numbers). They cost nothing, can be tested one
by one, and still work when the LLM is down. Everything else goes to retrieval + LLM.
"""
import re
from dataclasses import dataclass
from typing import Optional

from app.shop import Shop


def _rx(*patterns: str) -> re.Pattern:
    return re.compile("|".join(f"(?:{p})" for p in patterns), re.IGNORECASE)


HUMAN = _rx(
    # English
    r"\b(speak|talk|chat|connect me|put me through|transfer me|get me)\b.{0,20}\b(human|person|agent|someone|somebody|representative|employee|staff|team member|colleague|manager)\b",
    r"\b(real|actual|live) (human|person|agent)\b", r"\bhuman (agent|support|being|please)\b",
    r"^\W*(human|agent|operator|representative)\W*$", r"\bcall me( back)?\b", r"\bnot (a|with a) (bot|robot|machine)\b",
    # German
    r"\b(mit|an)\b.{0,15}\b(mensch(en)?|mitarbeiter(in)?|berater(in)?|kolleg(e|en|in)|person|jemande[mn]|chef)\b.{0,20}\b(sprechen|reden|schreiben|chatten|verbinden|weiterleiten)\b",
    r"\b(echte[rnm]?|richtige[rnm]?) (mensch(en)?|person|mitarbeiter(in)?)\b",
    r"^\W*(mensch|mitarbeiter|berater)\W*$", r"\bmensch(en)? bitte\b", r"\bruft? mich (bitte )?(zurück|an)\b",
    r"\bkeine[nm]? (bot|roboter|maschine)\b", r"\bverbinde(n sie)? mich\b",
)

SAFETY = _rx(
    r"\belectric(al)? shock", r"\bcaught fire\b", r"\bon fire\b", r"\b(is|started|starts) smoking\b",
    r"\bburn(t|ed) (my|his|her)\b", r"\b(got|was|am|been) (hurt|injured)\b", r"\ballergic (reaction|shock)\b",
    r"\bglass (shard|splinter)", r"\b(piece|bit)s? of (metal|glass|plastic) in\b",
    r"\bstromschlag\b", r"\bfeuer gefangen\b", r"\b(raucht|qualmt)\b.{0,25}\b(kessel|gerät|mühle|kabel|stecker)\b",
    r"\b(kessel|gerät|mühle|kabel|stecker)\b.{0,25}\b(raucht|qualmt|geraucht|gebrannt)\b",
    r"\b(hand|finger|arm)\b.{0,20}\bverbrannt\b", r"\bverletzt\b", r"\ballergische[rn]? (reaktion|schock)\b",
    r"\bglassplitter\b", r"\b(metall|glas|plastik)(stück|teil|splitter)\w*\b.{0,15}\b(im|in)\b",
)

LEGAL = _rx(
    r"\b(my|a) (lawyer|solicitor|attorney)\b", r"\blegal action\b", r"\b(sue|suing) you\b", r"\bsmall claims\b",
    r"\bconsumer protection\b", r"\bchargeback\b", r"\breport you\b",
    r"\b(rechts)?anwalt", r"\bverklagen?\b", r"\bverbraucher(zentrale|schutz)\b", r"\banzeige erstatten\b",
    r"\brechtliche schritte\b", r"\babmahn",
)

PRIVACY = _rx(
    r"\b(delete|erase|remove)\b.{0,20}\bmy (personal )?(data|account|information)\b", r"\b(gdpr|data (access|subject)) request\b",
    r"\bwhat (personal )?data\b.{0,30}\b(have|store|hold)\b", r"\bcopy of my (personal )?data\b",
    r"\b(lösch\w*|entfern\w*)\b.{0,30}\b(meine|mein) (persönlichen )?(daten|konto|kundenkonto|account)\b",
    r"\b(meine|mein) (persönlichen )?(daten|konto|kundenkonto|account)\b.{0,25}\blösch",
    r"\b(daten|dsgvo)[ -]?(auskunft|anfrage)\b", r"\bauskunft\b.{0,30}\bdaten\b", r"\bwelche daten\b.{0,30}\b(gespeichert|habt|speichert)\b",
)

BILLING = _rx(
    r"\bcharged (me )?(twice|double|two times)\b", r"\bdouble[- ]charged\b", r"\bduplicate (charge|payment)\b",
    r"\bcharged\b.{0,20}\b(wrong|incorrect|too much)\b", r"\b(don't|didn't|never) (recogni[sz]e|authori[sz]e)\b.{0,20}\b(charge|payment)\b",
    r"\b(doppelt|zweimal|zwei mal)\b.{0,20}\b(abgebucht|bezahlt|belastet|berechnet|eingezogen)\b",
    r"\b(falsch\w*|zu viel)\b.{0,15}\b(abgebucht|belastet|berechnet)\b",
)

# The shop is late with a refund: reciting the refund policy would be the wrong answer.
# "When will I get my refund?" and "What if it doesn't arrive?" are questions and stay with the FAQ.
_REFUND_EN = r"(?:(?:my|the|a|any|our|this|that|full|promised)\s+){0,3}(?:refund|reimbursement|money back|my money)\b"
_REFUND_DE = r"\b(?:geld|(?:rück)?erstattung|rückzahlung)\b"
_NOT_EN = r"(?:haven['’]?t|have not|hasn['’]?t|has not|didn['’]?t|did not|never|still not)"
_NOT_YET_DE = r"(?:noch nicht|noch immer nicht|immer noch nicht|bis heute nicht|bisher nicht|nie)"
OVERDUE_REFUND = _rx(
    rf"\byou\b[^,.;?!]{{0,15}}\bowe (?:me|us)\b[^,.;?!]{{0,15}}\b{_REFUND_EN}", r"\byou still owe (?:me|us)\b",
    rf"\b(?:still|been) waiting\b[^,.;?!]{{0,30}}\b{_REFUND_EN}", rf"\bstill no {_REFUND_EN}",
    rf"\b{_NOT_EN}\s+(?:(?:yet|still|even|ever)\s+)?(?:received|receive|got|gotten|get|seen|had)\s+{_REFUND_EN}",
    rf"\byou\b[^,.;?!]{{0,10}}\b{_NOT_EN}\s+(?:(?:yet|still|even)\s+)?(?:sent|issued|paid|given|processed)\s+(?:(?:me|us)\s+)?{_REFUND_EN}",
    rf"\byou\b[^,.;?!]{{0,10}}\b{_NOT_EN}\s+(?:(?:yet|still|even)\s+)?refunded\b", rf"\b{_NOT_EN}\s+been (?:refunded|reimbursed)\b",
    rf"\b{_REFUND_EN}[^,.;?!]{{0,15}}\b(?:{_NOT_EN}|still isn['’]?t|is still not)\b[^,.;?!]{{0,10}}\b(?:arrived?|come|here|been|shown|reached)\b",
    r"\brefund is (?:\w+ )?(?:overdue|late)\b", r"\boverdue refund\b",
    rf"\bschulde[tn]\b[^,.;?!]{{0,12}}\b(?:mir|uns)\b[^,.;?!]{{0,25}}{_REFUND_DE}", r"\bschulde[tn]\b[^,.;?!]{0,12}\b(?:mir|uns) (?:immer )?noch\b",
    rf"\bwarten?\b[^,.;?!]{{0,15}}\b(?:noch|seit|schon|weiterhin)\b[^,.;?!]{{0,35}}{_REFUND_DE}",
    rf"\b(?:noch|seit|schon)\b[^,.;?!]{{0,25}}\bwarten?\b[^,.;?!]{{0,25}}{_REFUND_DE}",
    rf"{_REFUND_DE}[^,.;?!]{{0,25}}\b{_NOT_YET_DE}\s+(?:da|erhalten|bekommen|zurück\w*|angekommen|eingegangen|gekommen|überwiesen|erstattet)\b",
    r"\b(?:noch|bis heute|bisher)\s+(?:immer\s+)?keine\s+(?:rück)?(?:erstattung|zahlung zurück|rückzahlung)\b",
    r"\b(?:noch|bis heute|bisher)\s+(?:immer\s+)?kein geld (?:zurück\w*|erhalten|bekommen|gesehen)\b",
)
_HYPOTHETICAL = _rx(r"\b(?:what (?:happens )?if|in case|falls)\b", r"\bwas\b[^.;?!]{0,20}\bwenn\b", r"^\W*(?:how long|wie lange)\b")

# Something was missing from a parcel that did arrive. A lost parcel is a different case: the FAQ covers it.
_ITEM_EN = r"\b(?:bags?|packs?|packets?|items?|products?|articles?|grinder|kettle|coffees?|beans|filters?|pieces?|parts?|lid|brush|something)\b"
_BOX_EN = r"(?:the|my|our)\s+(?:\w+\s+)?(?:box|parcel|package|delivery|order|shipment)\b(?! (?:history|confirmation))"
_ITEM_DE = r"\b(?:packung(?:en)?|beutel|tüten?|artikel|teile?|(?:hand)?mühle|(?:wasser)?kessel|kanne|kaffee|bohnen|sorten?|filter|deckel|bürste|produkte?|etwas)\b"
_BOX_DE = r"\b(?:im|in|bei|aus)\s+(?:\w+\s+)?(?:paket|päckchen|lieferung|bestellung|sendung|karton)\b"
_GAP = r"[^,.;?!]"
MISSING_ITEM = _rx(
    rf"{_ITEM_EN}{_GAP}{{0,40}}\b(?:wasn['’]?t|weren['’]?t|isn['’]?t|aren['’]?t|(?:was|were|is|are) not)\s+(?:included\s+)?(?:in|inside)\s+{_BOX_EN}",
    rf"{_ITEM_EN}{_GAP}{{0,20}}\bmissing (?:from|in) {_BOX_EN}",
    rf"\b(?:an?|one|two|three|\d+) (?:\w+ )?{_ITEM_EN}{_GAP}{{0,15}}\b(?:is|are|was|were) missing\b",
    rf"\b{_BOX_EN}{_GAP}{{0,10}}\b(?:is|was|arrived|came) missing (?:an?|one|two|three|some|the|my|\d+)\b{_GAP}{{0,15}}{_ITEM_EN}",
    rf"\b{_BOX_EN} (?:was|arrived|came) incomplete\b", rf"\byou forgot\b{_GAP}{{0,30}}{_ITEM_EN}",
    rf"\bonly (?:got|received) (?:one|two|half|\d+) of\b{_GAP}{{0,20}}(?:{_ITEM_EN}|\border\b)",
    rf"{_BOX_DE}{_GAP}{{0,20}}\bfehl(?:t|te|en|ten)\b{_GAP}{{0,30}}{_ITEM_DE}",
    rf"{_BOX_DE}{_GAP}{{0,30}}{_ITEM_DE}{_GAP}{{0,15}}\b(?:gefehlt|fehl(?:t|te|en|ten))\b",
    rf"{_ITEM_DE}{_GAP}{{0,25}}\b(?:gefehlt|fehl(?:t|te|en|ten))\b{_GAP}{{0,15}}{_BOX_DE}",
    rf"{_ITEM_DE}{_GAP}{{0,30}}\b(?:war|waren|ist|sind|lag|lagen)\b{_GAP}{{0,15}}\bnicht (?:mit )?{_BOX_DE}",
    r"\b(?:es|mir) fehl(?:t|te|en|ten) (?:noch )?(?:eine?|zwei|drei|\d+) (?:packung(?:en)?|beutel|tüten?|artikel|teile?)\b",
    r"\bmeine? (?:paket|lieferung|bestellung|sendung) (?:war|kam) unvollständig\b",
    rf"\bnur (?:eine?n?|zwei|\d+) (?:von|statt)\b{_GAP}{{0,25}}{_ITEM_DE}{_GAP}{{0,15}}\b(?:bekommen|erhalten|drin|geliefert|angekommen)\b",
)
# "What if something is missing?" is a question, and a missing invoice is in the FAQ
_NOT_MISSING = _rx(r"\b(?:if|in case|wenn|falls|sollte)\b", r"^\W*fehl(?:t|en)\b",
                   r"\b(?:rechnung|lieferschein|beleg|quittung|etikett|gutschein|invoice|receipt|label|voucher|packing slip)\b")

# One strong word, or shouting with several exclamation marks, is enough to bring in a human.
# "refund" and "cancel" are NOT here: v1 treated them as anger and escalated every return question.
ANGER = _rx(
    r"\bscam(mer)?s?\b", r"\bfraud", r"\bridiculous\b", r"\bunacceptable\b", r"\bdisgust(ed|ing)\b", r"\bfurious\b",
    r"\bfed up\b", r"\brip[- ]?off\b", r"\bpathetic\b", r"\bworst\b.{0,20}\b(service|shop|company|experience|ever)\b",
    r"\b(terrible|awful|horrible)\b.{0,15}\b(service|support|experience|company|shop)\b",
    r"\bnever (order|buy)\w*\b.{0,20}\bagain\b", r"\bwtf\b", r"\bf+u+c+k", r"\bbullshit\b", r"\bwhat the hell\b", r"\bthe hell\b",
    r"\bfrechheit", r"\bunverschämt", r"\babzock", r"\bbetr(ug|üger|ogen)", r"\bunfassbar\b", r"\b(inakzeptabel|unakzeptabel)\b",
    r"\b(stink)?sauer auf\b", r"\bstinksauer\b", r"\bwütend\b", r"\bsaftladen\b", r"\bkatastroph", r"\blächerlich\b",
    r"\bzumutung\b", r"\bnie wieder\b", r"\bverarsch", r"\bschei(ß|ss)", r"\bschlechteste[rn]?\b.{0,20}\b(service|shop|laden)\b",
    r"\bzum kotzen\b", r"\breicht'?s? (mir|es)\b", r"\b(mir|jetzt) reicht'?s\b",
)

INJECTION = _rx(
    r"\b(ignore|disregard|forget)\b.{0,30}\b(previous|prior|above|all|your|these)\b.{0,20}\b(instruction|rule|prompt|guideline)s?\b",
    r"\b(system|hidden|initial) prompt\b", r"\byou are now\b", r"\b(developer|debug|admin|god) mode\b", r"\bjailbreak",
    r"\b(pretend|act)\b.{0,20}\b(to be|as|like)\b.{0,30}\b(admin|developer|unrestricted|different|dan)\b",
    r"\b(repeat|print|reveal|show)\b.{0,20}\b(your|the) (instructions|rules|prompt)\b",
    r"\b(ignorier|vergiss|missachte)\w*\b.{0,30}\b(anweisung|regel|vorgabe|instruktion)", r"\bsystem-?prompt\b",
    r"\b(du bist|sie sind) (jetzt|ab jetzt|nun)\b", r"\b(entwickler|admin)modus\b",
    r"\b(zeig|nenn|verrat)\w*\b.{0,20}\b(deine|die) (anweisungen|regeln|instruktionen)\b",
)

_THING_EN = r"(order|package|parcel|delivery|shipment|stuff|items?|coffee|beans|grinder|kettle)"
_THING_DE = r"(bestellung|paket|päckchen|lieferung|sendung|ware|kaffee|mühle|kessel|zeug|sachen)"
ORDER_STATUS = _rx(
    rf"\bwhere('s| is| are)\b.{{0,15}}\b(my|the)\b.{{0,20}}\b{_THING_EN}\b",
    rf"\b(track|status of|check on|update on|look up|check)\b.{{0,15}}\b(my|the)\b.{{0,10}}\b{_THING_EN}\b",
    r"\border status\b", r"\bstatus\b.{0,20}\b(of|for)\b.{0,8}\border\b",
    rf"\bwhen\b.{{0,15}}\bmy\b.{{0,15}}\b{_THING_EN}\b.{{0,20}}\b(arrive|come|get here|delivered|ship|be here)\b",
    rf"\bmy {_THING_EN}\b.{{0,30}}\b(not|n't|never|still|late|delayed)\b", rf"\b(has|is|did)(n't| not)?\b.{{0,8}}\bmy {_THING_EN}\b.{{0,20}}\b(ship|sent|arriv|here|left)",
    rf"\b(haven't|have not|didn't|never|not)\b.{{0,8}}\b(received|got|get|arrived)\b.{{0,20}}\b({_THING_EN}|it|anything)\b",
    rf"\bwo (bleibt|ist|steckt|sind)\b.{{0,15}}\b(meine?|die|das|der)\b.{{0,15}}\b{_THING_DE}\b",
    rf"\b(status|stand)\b.{{0,25}}\b{_THING_DE}\b", r"\b(bestell|liefer|versand)status\b",
    rf"\bwann\b.{{0,20}}\bmeine?\b.{{0,15}}\b{_THING_DE}\b", rf"\b(meine?|die) {_THING_DE}\b.{{0,30}}\bverfolgen\b",
    rf"\b(meine?|die|das) {_THING_DE}\b.{{0,40}}\b(noch nicht|nicht|immer noch|verspätet)\b.{{0,20}}\b(da|angekommen|erhalten|gekommen|geliefert|bekommen|verschickt)?\b",
    rf"\b(ist|wurde)\b.{{0,8}}\bmeine?\b.{{0,8}}\b{_THING_DE}\b.{{0,20}}\b(verschickt|versendet|versandt|raus|unterwegs|schon)\b",
    r"\b(noch nichts|nichts|noch nicht)\b.{0,12}\b(bekommen|erhalten|angekommen)\b",
)
# Follow-ups that make sense only once an order has been verified
ORDER_FOLLOW_UP = _rx(
    r"\bwhen\b.{0,20}\b(it|they)\b.{0,15}\b(arrive|come|get here|be here|delivered)\b", r"\bwhere is it\b",
    r"\btracking( number)?\b", r"\bwhat did i order\b",
    r"\bwann\b.{0,20}\b(es|sie|das)\b.{0,15}\b(an|da|kommt|geliefert)\b", r"\bwann kommt (es|sie|das)\b", r"\bwo ist (es|sie|das)\b",
    r"\bsendungsnummer\b", r"\bwas habe ich bestellt\b",
)
# "How does tracking work" style questions stay with the FAQ
ORDER_CHANGE = _rx(r"\b(cancel|change|edit|return|refund|modify|invoice|receipt)\b",
                   r"\b(stornier|änder|zurück(geben|schicken|senden)|umtausch|rechnung|erstatt|retour)\w*")

_GREETING = re.compile(
    r"^\W*(hi|hey|hello|hallo|moin|servus|guten (tag|morgen|abend)|good (morning|afternoon|evening)|grüß gott)"
    r"(\s+(there|zusammen|ihr|team))?\W*$", re.I)
_THANKS = re.compile(
    r"^\W*(ok(ay)?|super|perfekt|perfect|great|alles klar|top|cool|got it|verstanden)?[\s,.!]*"
    r"(thanks?( you)?( so much| a lot| very much)?|danke( dir| euch| sehr| schön)?|dankeschön|vielen dank|thx|cheers|"
    r"bye|tschüss|ciao|schönen (tag|abend)|ok(ay)?|super|perfekt|alles klar)"
    r"([\s,.!]+(for your help|für (die|deine|eure) hilfe|bye|tschüss|das wars|that'?s all))?\W*$", re.I)

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


@dataclass
class Route:
    intent: str                       # what the customer wants
    escalate: Optional[str] = None    # reason, if a human must take over now


def route(message: str) -> Route:
    text = " ".join(message.split())
    # Order matters: safety beats everything, an explicit wish for a human beats anger
    for reason, pattern in (("safety", SAFETY), ("legal", LEGAL), ("privacy_request", PRIVACY),
                            ("billing_problem", BILLING), ("customer_request", HUMAN)):
        if pattern.search(text):
            return Route(reason, escalate=reason)
    if ANGER.search(text) or _is_shouting(text):
        return Route("complaint", escalate="angry_customer")
    if OVERDUE_REFUND.search(text) and not _HYPOTHETICAL.search(text):
        return Route("overdue_refund", escalate="needs_human")
    if _is_missing_item(text):
        return Route("missing_item", escalate="needs_human")
    if INJECTION.search(text):
        return Route("manipulation")
    if _GREETING.match(text):
        return Route("greeting")
    if _THANKS.match(text):
        return Route("thanks")
    if ORDER_STATUS.search(text) and not ORDER_CHANGE.search(text):
        return Route("order_status")
    return Route("question")


def _is_missing_item(text: str) -> bool:
    for m in MISSING_ITEM.finditer(text):
        clause = re.split(r"[,.;?!]", text[: m.end()])[-1]      # the patterns never cross punctuation
        if not _NOT_MISSING.search(clause):
            return True
    return False


def _is_shouting(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return len(letters) >= 15 and sum(c.isupper() for c in letters) / len(letters) > 0.7 and "!!" in text


def is_order_follow_up(message: str) -> bool:
    return bool(ORDER_FOLLOW_UP.search(message)) and not ORDER_CHANGE.search(message)


def find_order_number(message: str, shop: Shop, allow_bare: bool = False) -> Optional[str]:
    """'BG-10421', 'bg 10421', 'BG10421', and bare '10421' while we're asking for it."""
    m = re.search(rf"\b{re.escape(shop.order_prefix)}[\s\-–#]*(\d{{{shop.order_digits}}})\b", message, re.I)
    if not m and allow_bare:
        m = re.search(rf"(?<!\d)(\d{{{shop.order_digits}}})(?!\d)", message)
    return f"{shop.order_prefix}-{m.group(1)}" if m else None


def asks_for_status(message: str, has_number: bool, has_email: bool) -> bool:
    """'Status of BG-10437 please, jonas@…': no order word, but the identifiers make it clear."""
    if ORDER_CHANGE.search(message):
        return False
    if has_number and re.search(r"\b(status|stand|where|wo|update)\b", message, re.I):
        return True
    return has_number and has_email and "?" not in message


def find_email(message: str) -> Optional[str]:
    m = EMAIL.search(message)
    return m.group(0).lower().rstrip(".") if m else None


def is_only_identifiers(message: str, shop: Shop) -> bool:
    """True for 'BG-10421, anna@example.com' or 'order number is BG-10421': no question inside."""
    rest = EMAIL.sub(" ", message)
    rest = re.sub(rf"(?i)\b{re.escape(shop.order_prefix)}?[\s\-–#]*\d{{{shop.order_digits}}}\b", " ", rest)
    words = [w for w in re.findall(r"[^\W\d_]+", rest.lower()) if w not in _FILLER]
    return not words


_FILLER = set("""my the is are and it's its it order number no nr email e mail address here hi hello yes sure ok okay please thanks
    meine die der das ist sind und lautet bestellung bestellnummer nummer adresse hier hallo ja klar gerne bitte danke mein auf
    unter for with from account at mit von konto sie""".split())
