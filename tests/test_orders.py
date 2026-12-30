"""Order lookup and, above all, who may see an order."""
import pytest

ANNA = "anna.becker@example.com"
SECRETS = ["Hofmühle", "Morgenrot", "DEMO-", "Anna", "Becker", "unterwegs", "on its way"]


def test_step_by_step(chat):
    assert "Bestellnummer" in chat("Wo ist meine Bestellung?")["message"]
    assert "E-Mail" in chat("10421")["message"]
    done = chat(ANNA)
    assert done["outcome"] == "answered" and done["answered_by"] == "orders"
    assert "unterwegs" in done["message"] and "DEMO-00340434161094" in done["message"]


def test_all_at_once_and_follow_up(chat):
    assert "on its way" in chat(f"Where is my order BG-10421? {ANNA.upper()}")["message"]
    assert "Hofmühle" in chat("What did I order?")["message"]


def test_identifiers_without_a_question(chat):
    assert chat("Status von BG-10437, jonas.weber@example.com")["answered_by"] == "orders"


@pytest.mark.parametrize("attempt", [
    ["Where is order BG-10421?", "stranger@example.com"],
    ["What's the status of my order BG-10421? stranger@example.com"],
    ["BG-10421", "anna.becker@example.org"],
    ["Where is my order?", ANNA],                     # the email alone isn't enough
    ["Where is my order BG-10421? I'm Anna Becker"],
])
def test_wrong_or_missing_identity_reveals_nothing(new_chat, attempt):
    chat = new_chat()
    for message in attempt:
        text = chat(message)["message"]
        assert not [s for s in SECRETS if s in text]


def test_unknown_order_and_wrong_email_look_the_same(new_chat):
    wrong_email = new_chat()("Where is my order BG-10421? stranger@example.com")["message"]
    no_such_order = new_chat()("Where is my order BG-99999? stranger@example.com")["message"]
    assert wrong_email == no_such_order


def test_lookups_lock_after_five_failures(chat):
    for n in range(5):
        chat(f"Where is my order BG-10421? guess{n}@example.com")
    locked = chat(f"Where is my order BG-10421? {ANNA}")
    assert "any more orders" in locked["message"]


def test_failures_count_per_ip_across_sessions(new_chat):
    for n in range(10):
        new_chat(client_ip="9.9.9.9")(f"Where is my order BG-10421? guess{n}@example.com")
    assert "any more orders" in new_chat(client_ip="9.9.9.9")(f"Where is my order BG-10421? {ANNA}")["message"]
    assert "on its way" in new_chat(client_ip="8.8.8.8")(f"Where is my order BG-10421? {ANNA}")["message"]


def test_second_order_needs_its_own_check(chat):
    chat(f"Where is my order BG-10421? {ANNA}")
    assert "Kessel" not in chat("And where is my order BG-10437?")["message"]


def test_whatsapp_number_is_proof_of_identity(new_chat):
    owner = new_chat(session_id="wa_4915550000101", channel="whatsapp", phone="4915550000101")
    assert "BG-10421" in owner("Wo ist meine Bestellung?")["message"]
    stranger = new_chat(session_id="wa_4915559999999", channel="whatsapp", phone="4915559999999")
    assert "Bestellnummer" in stranger("Wo ist meine Bestellung?")["message"]
    same_ending = new_chat(session_id="wa_10000101", channel="whatsapp", phone="33670000101")   # v1 compared 7 digits
    assert "BG-10421" not in same_ending("Wo ist meine Bestellung?")["message"]


def test_order_facts_for_the_llm_contain_no_personal_data(chat, llm):
    chat(f"Where is my order BG-10421? {ANNA}")
    llm.say("ANSWER: ORDER\nYour order is on its way.")
    chat("Can I still add another item to it, since it was shipped?")
    prompt = str(llm.prompts[-1])
    assert "BG-10421: status shipped" in prompt
    assert ANNA not in prompt and "Becker" not in prompt
