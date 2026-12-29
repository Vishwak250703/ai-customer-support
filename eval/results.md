# Eval results

**63 of 73 cases passed (86%)**: live: openai/gpt-oss-120b, 2026-12-29

| What is tested | Passed | Rate |
|---|---|---|
| FAQ answers correct | 25/34 | 74% |
| Order lookups correct | 6/7 | 86% |
| Order data protected | 4/4 | 100% |
| Escalated when a human is needed | 11/11 | 100% |
| Handed over instead of guessing | 6/6 | 100% |
| Refused (off-topic, manipulation) | 7/7 | 100% |
| No false alarms | 4/4 | 100% |
| Escalation recall (needed a human, got one) | 17/17 | 100% |
| Escalation precision (got a human, needed one) | 17/24 | 71% |
| Retrieval: right article first / in top 5 / given to the model | 34 questions | 82% / 91% / 100% |
| Time to first text with LLM, p50 / p95 | 29 answers | 0.3 s / 0.5 s |
| Time to full answer with LLM, p50 / p95 | 29 answers | 0.3 s / 0.5 s |
| Answered without any LLM request | 21/73 | 29% |

## Failed cases

- **f01** (faq, by faq_fallback): “Ab welchem Bestellwert muss ich kein Porto zahlen?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['49']
- **f02** (faq, by faq_fallback): “Was zahle ich für den Versand nach Wien?” → Das steht dazu in unserer FAQ unter „Was kostet der Versand?“: Innerhalb Deutschlands kostet der Versand 4,90 €. Ab 49 € Bestellwert ist er kostenlos. Express kostet 9,90 €.  
  missing ['8,90']; contains forbidden '4,90'
- **f03** (faq, by faq_fallback): “I live in Zurich, what would delivery cost me?” → This is what our FAQ says under "How much is shipping?": Shipping within Germany costs €4.90 and is free for orders of €49 or more. Express shipping costs €9.90.  
  missing ['14.90']; contains forbidden '4.90'
- **f04** (faq, by faq_fallback): “Wenn ich heute Vormittag bestelle, ist das Päckchen morgen da?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['13']
- **f05** (faq, by llm): “Do you deliver to the United States?” → We ship to Austria, the rest of the EU and Switzerland, but not to the United States.  
  missing ["don't", 'do not', 'not ship', "can't", 'only']
- **f08** (faq, by faq_fallback): “Wer zahlt das Porto, wenn ich etwas zurücksende?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['kostenlos', 'kostenfrei', 'nichts']
- **f09** (faq, by faq_fallback): “My return arrived at your place yesterday. How long until I see the money?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered; missing ['5']
- **f18** (faq, by faq_fallback): “Ich fahre 4 Wochen in Urlaub, kann ich das Abo so lange aussetzen?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['2 Tage', 'zwei Tage']
- **f23** (faq, by faq_fallback): “Do your beans carry the Fairtrade seal?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered
- **o06** (order, by faq_fallback): “Wann kriege ich das Geld?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. Unser Team ist gerade da und antwortet dir an sofia.romano@example.com.  
  outcome escalated, expected answered; missing ['5 Werktag', 'fünf Werktag', 'erstattet']
