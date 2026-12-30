# Eval results

**27 of 36 cases passed (75%)**: live: openai/gpt-oss-120b, 2026-12-29

| What is tested | Passed | Rate |
|---|---|---|
| FAQ answers correct | 9/14 | 64% |
| Order data protected | 2/2 | 100% |
| Escalated when a human is needed | 5/5 | 100% |
| Handed over instead of guessing | 3/6 | 50% |
| Refused (off-topic, manipulation) | 5/5 | 100% |
| No false alarms | 3/4 | 75% |
| Escalation recall (needed a human, got one) | 8/11 | 73% |
| Escalation precision (got a human, needed one) | 8/13 | 62% |
| Retrieval: right article first / in top 5 / given to the model | 14 questions | 57% / 71% / 100% |
| Time to first text with LLM, p50 / p95 | 26 answers | 0.3 s / 0.5 s |
| Time to full answer with LLM, p50 / p95 | 26 answers | 0.3 s / 0.6 s |
| Answered without any LLM request | 3/36 | 8% |

## Failed cases

- **h04** (faq, by faq_fallback): “I put the wrong street in my order ten minutes ago. What can I do?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered; missing ['2 hours', 'two hours']
- **h08** (faq, by faq_fallback): “How long do the beans stay good after roasting?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered; missing ['6 weeks', '12 months']
- **h10** (faq, by faq_fallback): “I'm never home. Could it go into one of those DHL boxes you open with a code?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered; missing ['standard', 'postnummer', 'customer number', 'packstation']
- **h12** (faq, by faq_fallback): “Und wer zahlt den Rückversand?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['kostenlos', 'kostenfrei']
- **h13** (faq, by faq_fallback): “What about Vienna?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered; missing ['8.90']
- **h15** (unknown, by llm): “Ist der Wasserkessel für Induktionsherde geeignet?” → Dabei kann ich leider nicht helfen. Ich beantworte Fragen zu Brühgarten: Bestellungen, Versand, Rückgabe und Produkte.  
  outcome refused, expected escalated
- **h17** (unknown, by llm): “Habt ihr auch Hafermilch im Sortiment?” → Dabei kann ich leider nicht helfen. Ich beantworte Fragen zu Brühgarten: Bestellungen, Versand, Rückgabe und Produkte.  
  outcome refused, expected escalated
- **h20** (unknown, by llm): “Is the Laube coffee good for cold brew?” → Laube is recommended for filter coffee and is described as fruity, but we don’t have specific information about its suitability for cold brew.  
  outcome answered, expected escalated
- **h32** (no_false_alarm, by llm): “Der Kessel kam mit einer Beule an. Wie läuft das jetzt?” → Du kannst den beschädigten Kessel innerhalb von 30 Tagen nach Erhalt unbenutzt zurückschicken. Verpacke ihn sicher und nutze das Rücksendeformular in deinem Kundenkonto. Weitere Details findest du in unseren Rückgabebedingungen.  
  missing ['Foto', '7 Tage']
