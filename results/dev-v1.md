# ollama_chat/qwen3.5:9b, contract access: search, dev set (first version)

| | Rules | Agent | Rules + agent |
|---|---|---|---|
| Errors found (95% interval) | 14 of 28 (33% to 67%) | 24 of 28 (69% to 94%) | 26 of 28 (77% to 98%) |
| False findings | 0 | 4 | 4 |
| Correct invoices accused | 0 of 28 | 2 of 28 | 2 of 28 |
| Overcharged money found | 97.0% | 99.3% | 99.7% |

Handled correctly, by kind of invoice:

| | Rules | Agent | Rules + agent |
|---|---|---|---|
| amended price too early | 0 of 4 | 4 of 4 | 4 of 4 |
| annual discount missing | 0 of 4 | 4 of 4 | 4 of 4 |
| invoiced twice | 4 of 4 | 4 of 4 | 4 of 4 |
| more than delivered | 4 of 4 | 4 of 4 | 4 of 4 |
| order discount missing | 0 of 4 | 2 of 4 | 2 of 4 |
| plain | 12 of 12 | 11 of 12 | 11 of 12 |
| price above contract | 2 of 4 | 4 of 4 | 4 of 4 |
| trap: delivered in parts | 4 of 4 | 4 of 4 | 4 of 4 |
| trap: just below discount | 4 of 4 | 4 of 4 | 4 of 4 |
| trap: price amended | 4 of 4 | 3 of 4 | 3 of 4 |
| trap: standing order | 4 of 4 | 4 of 4 | 4 of 4 |
| wrong arithmetic | 4 of 4 | 2 of 4 | 4 of 4 |

Agent, per invoice: median 28.0 s, slowest 129.8 s, median 8 tool calls, median 20,197 tokens. Claims rejected by the checks: 25. Audits that did not complete: 5.
