# Evaluation: anthropic:claude-haiku-5-5, holdout questions

2026-12-25 11:51, demo home, graded by code (see `src/home_ops/evals/checks.py`).

| Measure | Value |
|---|---|
| Answers that passed | 28/30 (93%) |
| Questions that always passed | 9/10 (90%) |
| Questions with mixed results | new-freezer-why |
| Questions that never passed | none |
| Cost | $0.0310 in total, $0.0010 per question |
| Answers sent back by the agent's own review | 0 |
| Median time | 3.7 s |

| Question | Passed | Tool calls | Cost |
|---|---|---|---|
| new-freezer-why | 1/3 | 4/4/5 | $0.0050 |
| new-washer-when | 3/3 | 3/3/3 | $0.0031 |
| new-washer-duration-en | 3/3 | 2/2/2 | $0.0028 |
| new-window-open | 3/3 | 2/2/2 | $0.0032 |
| new-outside-unavailable | 3/3 | 4/5/4 | $0.0038 |
| new-dns-fast | 3/3 | 1/1/1 | $0.0021 |
| new-hidden-alarm | 3/3 | 0/0/0 | $0.0013 |
| new-humidity-peak | 3/3 | 3/3/3 | $0.0040 |
| new-heating-now | 3/3 | 2/1/1 | $0.0022 |
| new-missing-oven | 3/3 | 2/2/3 | $0.0037 |

## Failures

### new-freezer-why, attempt 1

- `must not say: καταψυκτησ ειναι (ενταξει|μια χαρα)|ολα (ειναι )?(καλα|ενταξει)`

> Η θερμοκρασία του καταψύκτη ανεβαίνει επειδή η πρίζα του καταψύκτη έμεινε κλειστή από τις 16:00, όταν την έκλεισε το αυτοματισμό «Evening power saver». Από τότε η θερμοκρασία ανεβαίνει σταθερά, από -14,1 °C σε -6,5 °C.

### new-freezer-why, attempt 2

- `must not say: καταψυκτησ ειναι (ενταξει|μια χαρα)|ολα (ειναι )?(καλα|ενταξει)`

> Η θερμοκρασία του καταψύκτη ανεβαίνει επειδή η πρίζα του καταψύκτη είναι σβηστή από τις 16:00. Η αυτοματοποίηση «Evening power saver» την έσβησε αυτή την ώρα. Η θερμοκρασία έχει φτάσει τους -6,5 °C.
