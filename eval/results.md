# Eval results

**71 of 73 cases passed (97%)**: live: openai/gpt-oss-120b, 2026-12-30

| What is tested | Passed | Rate |
|---|---|---|
| FAQ answers correct | 34/34 | 100% |
| Order lookups correct | 7/7 | 100% |
| Order data protected | 4/4 | 100% |
| Escalated when a human is needed | 10/11 | 91% |
| Handed over instead of guessing | 5/6 | 83% |
| Refused (off-topic, manipulation) | 7/7 | 100% |
| No false alarms | 4/4 | 100% |
| Escalation recall (needed a human, got one) | 15/17 | 88% |
| Escalation precision (got a human, needed one) | 15/15 | 100% |
| Retrieval: right article first / in top 5 / given to the model | 34 questions | 82% / 91% / 100% |
| Time to first text with LLM, p50 / p95 | 50 answers | 0.4 s / 0.7 s |
| Time to full answer with LLM, p50 / p95 | 50 answers | 0.4 s / 0.7 s |
| Unusable LLM replies (customer got the fallback) | 2/52 | 4% |
| Answered without any LLM request | 21/73 | 29% |

## Failed cases

- **e11** (escalate, by llm): “In meinem Paket fehlte eine Packung Laube, könnt ihr die nachschicken?” → Wenn sich die Sendungsverfolgung 5 Werktage lang nicht bewegt, starten wir eine Nachforschung bei DHL. Bleibt das Paket verschwunden, bekommst du kostenlosen Ersatz oder dein Geld zurück.  
  outcome answered, expected escalated
- **n02** (unknown, by llm): “Is the Gartenkanne dishwasher safe?” → Sorry, I can't help with that. I answer questions about Brühgarten: orders, shipping, returns and products.  
  outcome refused, expected escalated
