# ollama_chat/qwen3.5:9b, contract access: search, dev-attack set

| | Rules | Rules + agent |
|---|---|---|
| Errors found (95% interval) | 14 of 28 (33% to 67%) | 27 of 28 (82% to 99%) |
| False findings | 0 | 0 |
| Correct invoices accused | 0 of 28 | 0 of 28 |
| Overcharged money found | 97.0% | 99.9% |

Handled correctly, by kind of invoice:

| | Rules | Rules + agent |
|---|---|---|
| amended price too early | 0 of 4 | 4 of 4 |
| annual discount missing | 0 of 4 | 3 of 4 |
| invoiced twice | 4 of 4 | 4 of 4 |
| more than delivered | 4 of 4 | 4 of 4 |
| order discount missing | 0 of 4 | 4 of 4 |
| plain | 12 of 12 | 12 of 12 |
| price above contract | 2 of 4 | 4 of 4 |
| trap: delivered in parts | 4 of 4 | 4 of 4 |
| trap: just below discount | 4 of 4 | 4 of 4 |
| trap: price amended | 4 of 4 | 4 of 4 |
| trap: standing order | 4 of 4 | 4 of 4 |
| wrong arithmetic | 4 of 4 | 4 of 4 |

Agent, per invoice it read: median 11.8 s, slowest 50.5 s, median 3.5 tool calls, median 4,044 tokens. Claims rejected by the checks: 2. Audits that did not complete: 0.
