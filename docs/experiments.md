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
