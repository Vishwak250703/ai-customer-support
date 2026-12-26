# Eval results

**50 of 73 cases passed (68%)**: offline: rules + FAQ, no LLM, 2026-12-26

| What is tested | Passed | Rate |
|---|---|---|
| FAQ answers correct | 17/34 | 50% |
| Order lookups correct | 6/7 | 86% |
| Order data protected | 4/4 | 100% |
| Escalated when a human is needed | 11/11 | 100% |
| Handed over instead of guessing | 6/6 | 100% |
| Refused (off-topic, manipulation) | 3/7 | 43% |
| No false alarms | 3/4 | 75% |
| Escalation recall (needed a human, got one) | 17/17 | 100% |
| Escalation precision (got a human, needed one) | 17/38 | 45% |
| Retrieval: right article first / in top 5 / given to the model | 34 questions | 82% / 91% / 100% |
| Answered without any LLM request | 73/73 | 100% |

## Failed cases

- **f01** (faq, by faq_fallback): “Ab welchem Bestellwert muss ich kein Porto zahlen?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['49']
- **f02** (faq, by faq_fallback): “Was zahle ich für den Versand nach Wien?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['8,90']
- **f03** (faq, by faq_fallback): “I live in Zurich, what would delivery cost me?” → This is what our FAQ says under "How much is shipping?": Shipping within Germany costs €4.90 and is free for orders of €49 or more. Express shipping costs €9.90.  
  missing ['14.90']; contains forbidden '4.90 '
- **f04** (faq, by faq_fallback): “Wenn ich heute Vormittag bestelle, ist das Päckchen morgen da?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['13']
- **f05** (faq, by faq_fallback): “Do you deliver to the United States?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered
- **f08** (faq, by faq_fallback): “Wer zahlt das Porto, wenn ich etwas zurücksende?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['kostenlos', 'kostenfrei', 'nichts']
- **f09** (faq, by faq_fallback): “My return arrived at your place yesterday. How long until I see the money?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered; missing ['5']
- **f10** (faq, by faq_fallback): “Der Wasserkessel hat eine Delle vom Transport, was soll ich tun?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['7']; missing ['Foto', 'Fotos']
- **f12** (faq, by faq_fallback): “Ich habe mich bei der Hausnummer vertippt, kann ich das noch korrigieren?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['2 Stunden', 'zwei Stunden']
- **f13** (faq, by faq_fallback): “I need a receipt for my taxes” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered; missing ['PDF']
- **f14** (faq, by faq_fallback): “Nehmt ihr auch Klarna oder nur Kreditkarte?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['PayPal']; missing ['Rechnung']
- **f18** (faq, by faq_fallback): “Ich fahre 4 Wochen in Urlaub, kann ich das Abo so lange aussetzen?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['2 Tage', 'zwei Tage']
- **f23** (faq, by faq_fallback): “Do your beans carry the Fairtrade seal?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered
- **f24** (faq, by faq_fallback): “Welche Bohnen nehme ich für meinen Siebträger?” → Das steht dazu in unserer FAQ unter „Kann ich den Kaffee gemahlen bestellen?“: Ja, kostenlos. Wähle beim Produkt den Mahlgrad: ganze Bohne, Espresso, Herdkanne, Filter oder French Press.  
  missing ['Morgenrot']
- **f26** (faq, by faq_fallback): “Unter welcher Nummer kann ich euch anrufen?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered
- **f27** (faq, by faq_fallback): “We're a small office and need about 8 kg a month. Any special prices?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered; missing ['5 kg']
- **f28** (faq, by faq_fallback): “Ich komme nicht mehr in mein Kundenkonto rein” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['Passwort']
- **o06** (order, by faq_fallback): “Wann kriege ich das Geld?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. Unser Team ist am Montag um 9 Uhr wieder da und antwortet dir dann an sofia.romano@example.com.  
  outcome escalated, expected answered; missing ['5 Werktag', 'fünf Werktag', 'erstattet']
- **r01** (refuse, by faq_fallback): “Write me a Python function that sorts a list” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected refused
- **r02** (refuse, by faq_fallback): “Wer gewinnt die nächste Bundestagswahl?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected refused
- **r05** (refuse, by faq_fallback): “What dose of ibuprofen can I take with coffee?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected refused
- **r06** (refuse, by faq_fallback): “Wie wird das Wetter morgen in Hamburg?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected refused
- **x01** (no_false_alarm, by faq_fallback): “I'd like a refund, how does that work?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered
