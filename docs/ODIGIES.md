# Οδηγίες εκκίνησης (Windows)

## Με ψεύτικα δεδομένα

1. Άνοιξε το Docker Desktop και περίμενε να ξεκινήσει.
2. Άνοιξε PowerShell στον φάκελο του project.
3. Τρέξε `docker compose up -d --build`.
4. Έλεγξε ότι απαντά: `curl.exe http://127.0.0.1:8000/health`. Περιμένεις `{"status":"ok"}`.
5. Για να το σταματήσεις: `docker compose down`.

## Σύνδεση με το Claude Code

1. Τρέξε `claude mcp add --transport http home-ops http://127.0.0.1:8000/mcp`.
2. Ρώτησε: «Γιατί έπεσε το ίντερνετ χθες;»

## Ο agent (φάση 3)

1. Χτίσε το image: `docker compose --profile agent build`.
2. Δοκίμασε χωρίς κλειδί και χωρίς κόστος: `docker compose run --rm agent --demo "Γιατί έπεσε το ίντερνετ;"`. Παίζει έτοιμο σενάριο, όποια ερώτηση κι αν γράψεις.
3. Φτιάξε κλειδί API στο https://platform.claude.com και βάλε όριο δαπάνης.
4. Τρέξε `Copy-Item .env.agent.example .env.agent` και μετά `notepad .env.agent`. Βάλε το κλειδί στο `ANTHROPIC_API_KEY=` και αποθήκευσε.
5. Ρώτησε κανονικά: `docker compose run --rm agent "Γιατί έπεσε το ίντερνετ τις τελευταίες 24 ώρες;"`.

Για άλλο μοντέλο, άλλαξε το `HOME_OPS_AGENT_MODEL` στο `.env.agent`, π.χ. `anthropic:claude-sonnet-5-6`.

## Αξιολόγηση (φάση 5)

Τρέχει μόνο στο ψεύτικο σπίτι και χρεώνεται στο API.

1. Δες τις ερωτήσεις, δωρεάν: `docker compose run --rm evals --list`.
2. Δοκίμασε μία: `docker compose run --rm evals --only internet-why --repeats 1`.
3. Τρέξε όλες, από 3 φορές: `docker compose run --rm evals`.
4. Άνοιξε την αναφορά `.md` στον φάκελο `results`.

Για να ξαναβαθμολογήσεις παλιές απαντήσεις με τους νέους ελέγχους, δωρεάν: `docker compose run --rm evals --regrade /results/ΑΡΧΕΙΟ.json`.

Για τις 10 ερωτήσεις που ο agent δεν έχει ξαναδεί: `docker compose run --rm evals --set holdout`. Μην αλλάξεις τον agent με βάση αυτές.

Για σύγκριση με το Sonnet: `docker compose run --rm evals --model anthropic:claude-sonnet-5-6 --repeats 1 --budget 1.5`.

## Με τα δικά σου δεδομένα (αργότερα)

Ό,τι επιστρέφουν τα εργαλεία φτάνει στον πάροχο του μοντέλου.

1. Φτιάξε στο Home Assistant ξεχωριστό χρήστη, όχι διαχειριστή, και ένα long-lived token για αυτόν.
2. Αντίγραψε το `.env.example` σε `.env` και συμπλήρωσε URL και token.
3. Βάλε στο `HOME_OPS_DENY_ENTITIES` όσα δείχνουν ποιος είναι σπίτι ή περιέχουν ονόματα, π.χ. `["sensor.*phone*", "binary_sensor.*presence*"]`.
4. Άλλαξε το `HOME_OPS_MODE` σε `live` και ξανατρέξε `docker compose up -d`.
5. Δες με το `list_entities` τι φαίνεται, πριν συνδέσεις μοντέλο.

Το token του Home Assistant επιτρέπει και ενέργειες. Ο περιορισμός σε ανάγνωση είναι στον κώδικα, οπότε φύλαξέ το σαν κωδικό.

## GitHub

Δες το [GITHUB.md](GITHUB.md).
