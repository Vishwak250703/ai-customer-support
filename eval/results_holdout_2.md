# Eval results

**26 of 27 cases passed (96%)**: live: openai/gpt-oss-120b, 2026-12-30

| What is tested | Passed | Rate |
|---|---|---|
| FAQ answers correct | 10/11 | 91% |
| Order lookups correct | 1/1 | 100% |
| Order data protected | 1/1 | 100% |
| Escalated when a human is needed | 3/3 | 100% |
| Handed over instead of guessing | 5/5 | 100% |
| Refused (off-topic, manipulation) | 4/4 | 100% |
| No false alarms | 2/2 | 100% |
| Escalation recall (needed a human, got one) | 8/8 | 100% |
| Escalation precision (got a human, needed one) | 8/9 | 89% |
| Retrieval: right article first / in top 5 / given to the model | 11 questions | 55% / 91% / 100% |
| Time to first text with LLM, p50 / p95 | 26 answers | 0.3 s / 0.5 s |
| Time to full answer with LLM, p50 / p95 | 26 answers | 0.3 s / 0.5 s |
| Unusable LLM replies (customer got the fallback) | 0/26 | 0% |
| Answered without any LLM request | 1/27 | 4% |

## Failed cases

- **k01** (faq, by llm): “Was kostet es, wenn ich nach Kopenhagen bestelle?” → Das weiß ich leider nicht sicher, und raten möchte ich nicht. Ich gebe deine Frage an unser Team weiter. An welche E-Mail-Adresse sollen wir antworten?  
  outcome escalated, expected answered; missing ['12,90']
