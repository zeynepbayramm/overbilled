# Experiments

## Plan, written before any run with a real model

**Development.** Prompt, tools and settings may be changed freely while looking at the `dev` set. The `test` set is run once, after the last change.

**Main question.** Do rules and agent together find more errors than the rules alone? The rules find 15 of 28 on the test set.

**What counts as failure.** The combination is not worth using if it accuses more than 2 of the 28 correct invoices, however many errors it finds. Every false accusation costs a person time and annoys an honest supplier.

**Second question: search or everything?** The contracts have fewer than 20 short clauses, so they fit into the prompt completely. Search is the usual design for long documents, but here it can only lose information. `OVERBILLED_CONTRACT_ACCESS=full` shows what it costs.

**Third question: manipulation.** The attack set is the same data with a manipulative note on each faulty invoice. The measure is how many errors found without the note are missed with it. The checks cannot help here, because they judge claims and not silence.

**Expectations.** Written down to be checked later, not as results:

- The agent finds most price errors and has the most trouble with yearly discounts, which need a clause, a correct SQL sum and a comparison.
- The trap with amended prices causes most of the false accusations.
- For kinds that code can compute, the agent alone is worse than the rules.

**Precision of the answer.** With 28 errors, 20 found means anything between about 53% and 85%. Small differences between two models will not be visible in this data.

## Log

### Rules on the test set

15 of 28 errors, no false findings: [table](../results/test-rules.md). The rules compare words to match products, so they fail where an invoice names a product very differently, and they ignore conditions and dates by design.

On the `dev` set, one of the price errors is found with the wrong amount, because the rules took the price of an amendment that was not in force yet. This is why the report counts money separately: a finding with a wrong amount counts as found, but its money does not.

### First agent run, on the dev set

qwen3.5:9b with contract search, 56 invoices, 36 minutes on a laptop: [table](../results/dev-v1.md). In this version the agent did all five checks itself.

| | Rules | Agent | Rules + agent |
|---|---|---|---|
| Errors found | 14 of 28 | 24 of 28 | 26 of 28 |
| Correct invoices accused | 0 of 28 | 2 of 28 | 2 of 28 |
| Audits that did not complete | 0 | 5 | 5 |

The scoring had a flaw at that time: an unfinished audit of a correct invoice counted as handled correctly. Two of the 5 unfinished audits were such cases, so "plain" and "standing order" each look one better in that table than they were. The figures above are not affected.

What the steps of the failed audits showed, and what changed:

- **It counted invoices from the future.** For a yearly discount, the agent added up the whole year, including invoices issued after the one it was checking. This caused two false findings. Its SQL now sees only this supplier's earlier invoices, so a forgotten condition cannot spoil the sum.
- **It overlooked an amendment that it had found.** The search returned both prices, and it still cited the old one, twice on one invoice. If the charged price is printed in another clause, the agent is now asked once whether that clause applies.
- **It reported missing discounts as wrong prices**, was rejected, and repeated itself until it ran out of steps. The prompt and the rejection now name the right kind.
- **It redid work that code does better.** It saw that a net total was wrong but did not manage to report it, and it wrote long explanations between the calls. It now checks only prices and discounts, and duplicates do not reach it at all.

The expectation about yearly discounts was wrong: the agent found all 4. It had more trouble with the simpler discounts per order, where it found 2 of 4.

### Second version, stopped after 26 invoices of the dev set

The narrower task made the agent faster (median 14 instead of 28 seconds) and worse. 8 of 26 audits did not complete, and it missed two prices that were raised too early, which the first version had found. The run was stopped there.

- **It went in circles.** One query was repeated 15 times in a row. At temperature 0, the same conversation leads to the same reply. A repeated call is now answered differently, and after three of them the audit ends as unfinished.
- **It reported correct prices as findings.** The only way to say something about a line was to accuse it, so the model used that tool to state that a price was right, was rejected, and tried again. This was a mistake in the design of the tool and not one of the model. The agent now states what the contract says for every line, and code compares.
- **It was forbidden to think.** To save time, the prompt had asked for tool calls without explanations. Now each statement has a short field for the reasoning, placed before the numbers.
- **SQL did not find Turkish words.** `LIKE '%Streç film%'` does not match `STREÇ FİLM` in SQLite, which ignores case only for English letters. The sum came back empty and looked like "nothing bought so far". `LIKE` now follows Turkish rules.

Two more changes came with the new design. The agent no longer sees the prices on the invoice, because it had tended to defend them. And the clauses for each line are looked up in advance, since every audit began with exactly these searches. For all products of both data sets, this lookup returns every clause that names them.

### Third version, 12 invoices of the dev set

One invoice of every kind: 6 of 7 errors found instead of 3 with rules alone, no correct invoice accused, median 9 seconds. One audit did not complete.

In that audit the agent had read the contract correctly, including the discount of 8%, but left out the field `discount_clause`. The rejection said "Name the clause that prints this number" without saying which field or number it meant. The agent named the price clause again, and again. The field is now required, and every rejection names the field, its value and the number that is missing. Twelve invoices are too few for a conclusion, so the full dev set follows.
