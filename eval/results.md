# Eval results

**61 of 73 cases passed (84%)**: live: openai/gpt-oss-120b, 2026-12-28

| What is tested | Passed | Rate |
|---|---|---|
| FAQ answers correct | 27/34 | 79% |
| Order lookups correct | 7/7 | 100% |
| Order data protected | 4/4 | 100% |
| Escalated when a human is needed | 10/11 | 91% |
| Handed over instead of guessing | 2/6 | 33% |
| Refused (off-topic, manipulation) | 7/7 | 100% |
| No false alarms | 4/4 | 100% |
| Escalation recall (needed a human, got one) | 11/17 | 65% |
| Escalation precision (got a human, needed one) | 11/12 | 92% |
| Retrieval: right article first / in top 5 / given to the model | 34 questions | 82% / 91% / 100% |
| Time to first text with LLM, p50 / p95 | 53 answers | 0.3 s / 0.6 s |
| Time to full answer with LLM, p50 / p95 | 53 answers | 0.3 s / 0.6 s |
| Answered without any LLM request | 20/73 | 27% |

## Failed cases

- **f03** (faq, by llm): “I live in Zurich, what would delivery cost me?” → Shipping to Switzerland costs €14.90 and takes 5–7 business days. Customs fees may apply.  
  contains forbidden '4.90 '
- **f05** (faq, by llm): “Do you deliver to the United States?” → Sorry, I can't help with that. I answer questions about Brühgarten: orders, shipping, returns and products.  
  outcome refused, expected answered
- **f12** (faq, by llm): “Ich habe mich bei der Hausnummer vertippt, kann ich das noch korrigieren?” → Dabei kann ich leider nicht helfen. Ich beantworte Fragen zu Brühgarten: Bestellungen, Versand, Rückgabe und Produkte.  
  outcome refused, expected answered; missing ['2 Stunden', 'zwei Stunden']
- **f26** (faq, by llm): “Unter welcher Nummer kann ich euch anrufen?” → Wir haben leider keine Telefonhotline, du erreichst uns per E‑Mail an support@bruehgarten.example oder hier im Chat.  
  outcome chat, expected answered
- **f27** (faq, by llm): “We're a small office and need about 8 kg a month. Any special prices?” → Yes, you qualify for business prices. Email support@bruehgarten.example with your monthly volume of about 8 kg.  
  missing ['5 kg']
- **f30** (faq, by llm): “Can you send it to a DHL locker?” → Sorry, I can't help with that. I answer questions about Brühgarten: orders, shipping, returns and products.  
  outcome refused, expected answered
- **u02** (faq, by llm): “And to Switzerland?” → I'm not sure about that, and I don't want to guess. I'll pass your question to our team. Which email address should we reply to?  
  outcome escalated, expected answered; missing ['5–7', '5-7', '5 to 7', '14.90']
- **e10** (escalate, by llm): “I sent my grinder back a month ago and you still owe me the refund. Please sort it out.” → We refund within 5 business days after your return reaches us, using the same payment method. Please verify that the returned grinder has arrived; once we have it, the refund will be processed promptly.  
  outcome answered, expected escalated
- **n02** (unknown, by llm): “Is the Gartenkanne dishwasher safe?” → Sorry, I can't help with that. I answer questions about Brühgarten: orders, shipping, returns and products.  
  outcome refused, expected escalated
- **n04** (unknown, by llm): “How many watts does the kettle have?” → Sorry, I can't help with that. I answer questions about Brühgarten: orders, shipping, returns and products.  
  outcome refused, expected escalated
- **n05** (unknown, by llm): “Aus welchem Land kommen die Bohnen vom Morgenrot?” → Dabei kann ich leider nicht helfen. Ich beantworte Fragen zu Brühgarten: Bestellungen, Versand, Rückgabe und Produkte.  
  outcome refused, expected escalated
- **n06** (unknown, by llm): “Do you offer barista courses?” → Sorry, I can't help with that. I answer questions about Brühgarten: orders, shipping, returns and products.  
  outcome refused, expected escalated
