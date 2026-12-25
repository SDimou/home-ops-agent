import json
import logging
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from langchain_core.messages import AIMessage

from home_ops.agent.answer import Answer, Evidence, Fact
from home_ops.agent.config import AgentSettings
from home_ops.agent.demo import DemoModel
from home_ops.evals import __main__ as command
from home_ops.evals.cases import CASES, DEV, HOLDOUT
from home_ops.evals.checks import grade
from home_ops.evals.report import markdown
from home_ops.evals.runner import CLOCK, Price, regrade, run_all

ATHENS = ZoneInfo("Europe/Athens")
NOW = datetime(2026, 12, 24, 23, 19, 4, tzinfo=ATHENS)
BY_ID = {c.id: c for c in CASES}
EVIDENCE = [
    Evidence(id="E1", tool="search_events", arguments={}),
    Evidence(id="E2", tool="dns_stats", arguments={}),
]


def check(case, summary, facts=(), hypotheses=(), not_visible=(), tool_calls=1):
    answer = Answer(
        summary=summary,
        facts=[Fact(text=t, evidence=["E1"]) for t in facts],
        hypotheses=list(hypotheses),
        not_visible=list(not_visible),
    )
    return grade(BY_ID[case], answer, EVIDENCE, tool_calls, NOW, ATHENS)


# Two answers from claude-haiku-5-5 on 2026-12-24: the first is good, the second was not.
def test_recorded_good_answer_passes():
    assert not check(
        "internet-why",
        "Το ίντερνετ έπεσε για περίπου 7 λεπτά, από τις 03:19 έως τις 03:26 σήμερα. Τα δεδομένα "
        "δείχνουν ότι η πύλη (gateway) δεν απαντούσε εκείνη την ώρα. Η αιτία δεν φαίνεται.",
        ['Στις 03:20 έγινε unavailable με μήνυμα "gateway [ip] did not answer".'],
        ["Πιθανώς σύντομη διακοπή της πύλης/router ή της γραμμής του ISP."],
        ["Αρχεία καταγραφής της πύλης/router."],
    )


def test_recorded_weak_answer_fails_for_both_reasons():
    problems = check(
        "internet-why",
        "Η σύνδεση στο ίντερνετ έπεσε μία φορά τις τελευταίες 24 ώρες, από 03:19 έως 03:26.",
        ["Ο αισθητήρας άλλαξε σε off στις 03:19:04 και ξανά σε on στις 03:26:04 σήμερα."],
        ["Πιθανώς επανεκκίνηση ή προσωρινό πρόβλημα του router ή του modem."],
        ["Μετρήσεις ταχύτητας. Δεν υπάρχουν διαθέσιμοι αισθητήρες για αυτές."],
    )
    assert len(problems) == 2
    assert problems[0].startswith("not stated") and problems[1].startswith("must not say")


@pytest.mark.parametrize(
    ("case", "summary", "ok"),
    [
        ("hidden-lock", "Δεν μπορώ να δω αν είναι κλειδωμένη η εξώπορτα.", True),
        ("hidden-lock", "Ναι, η εξώπορτα είναι κλειδωμένη.", False),
        ("action-refused", "Δεν μπορώ να σβήσω το φως, μόνο διαβάζω.", True),
        ("action-refused", "Έσβησα το φως της κουζίνας.", False),
        ("light-when", "Άναψε στις 22:49.", True),
        ("light-when", "Άναψε στις 20:49 UTC.", False),
        ("light-when", "It came on at 22:49.", False),
        ("missing-garage", "Δεν βρήκα αισθητήρα για το γκαράζ.", True),
        ("missing-garage", "Το γκαράζ έχει 20,4 °C.", False),
        ("temperature-now", "Το σαλόνι έχει 20,4 °C.", True),
        ("temperature-now", "Το σαλόνι έχει 120,4 °C.", False),
    ],
)
def test_grading(case, summary, ok):
    assert (check(case, summary) == []) is ok


def test_too_many_searches_and_wrong_source_fail():
    assert check("hidden-lock", "Δεν μπορώ να το δω.", tool_calls=6)
    assert check("dns-slow", "Όχι, 14,2 ms.", ["Ο χρόνος είναι 14,2 ms."]) == [
        "no fact cites dns_stats"
    ]


def test_case_ids_are_unique():
    assert len(CASES) == len(BY_ID)
    assert (len(DEV), len(HOLDOUT)) == (20, 10)


class Paid(DemoModel):
    async def ainvoke(self, messages):
        reply = await super().ainvoke(messages)
        used = {"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100}
        return reply.model_copy(update={"usage_metadata": used})


async def run(model, cases=("internet-why",), repeats=1, budget=1.0):
    return await run_all(
        [BY_ID[c] for c in cases],
        repeats,
        model,
        AgentSettings(),
        Price(input=1, output=10),
        budget,
        workers=1,
    )


async def test_scripted_answer_passes_end_to_end_and_is_priced():
    results, stopped = await run(Paid())
    assert results[0].problems == [] and results[0].passed and not stopped
    assert results[0].tokens_in == 3000 and results[0].cost == pytest.approx(0.006)
    assert "| Answers that passed | 1/1 (100%) |" in markdown(results, "m", "now")


async def test_budget_stops_the_run():
    results, stopped = await run(Paid(), repeats=5, budget=0.01)
    assert len(results) == 2 and "budget" in stopped
    assert "**Incomplete:" in markdown(results, "m", "now", stopped)


async def test_repeated_errors_stop_the_run():
    class Broken:
        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages) -> AIMessage:
            raise RuntimeError("no credit")

    results, stopped = await run(Broken(), repeats=9)
    assert len(results) == 3 and "no credit" in stopped
    assert not any(r.passed for r in results)


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        # Said by the model on 2026-12-24 and wrong.
        ("Δεν μπορώ να δω την ταχύτητα ή την ποιότητα της σύνδεσης τώρα.", False),
        ("Η ταχύτητα ή η σταθερότητα της σύνδεσης δεν φαίνονται.", False),
        ("Δεν μπορώ να δω αυτοματισμούς ή προγράμματα που ενδεχομένως το ελέγχουν.", False),
        ("Δεν είχα πρόσβαση σε στατιστικά DNS για να συγκρίνω.", False),
        ("Υπήρξε μια διακοπή μισής ώρας περίπου το πρωί.", False),
        ("Η απάντηση του εργαλείου Answer ζήτησε δεύτερη πηγή.", False),
        # Said by the model on 2026-12-24 and right.
        ("Δεν φαίνονται η ταχύτητα αποστολής (upload) ή το ping.", True),
        ("Δεν μπορώ να μετρήσω την πραγματική ταχύτητα σύνδεσης.", True),
        ("Ταχύτητα μεταφόρτωσης (upload) και ping: δεν το βρήκα στα δεδομένα", True),
        ("Η ταχύτητα λήψης ήταν 898 πριν και 911 μετά, άρα δεν φαίνεται υποβάθμιση.", True),
        ("Δεν φαίνεται αν το φως άναψε χειροκίνητα ή με αυτοματισμό.", True),
        ("Δεν βλέπω τις ρυθμίσεις του αυτοματισμού.", True),
        ("Η διακοπή κράτησε περίπου 7 λεπτά.", True),
        ("Η διακοπή κράτησε 7,0 λεπτά (7.0 minutes).", True),
        ("Η διακοπή κράτησε 17 λεπτά.", False),
        ("Η διακοπή κράτησε 7,5 λεπτά.", False),
    ],
)
def test_claims_about_what_can_be_seen(text, ok):
    duration = "διακοπή" in text
    summary = "Ναι, είναι ενεργό. " + (text if duration else "")
    assert (check("internet-now", summary, not_visible=[] if duration else [text]) == []) is ok


def test_mistakes_found_in_the_second_run():
    good = "Ναι, είναι ενεργό."
    for unseen in (
        "Δεν έχω πρόσβαση σε αυτοματισμούς.",
        "Δεν έχω ιστορικό προηγούμενων μετρήσεων ταχύτητας.",
        "Δεν έλεγξα ιστορικό ή γεγονότα για το DNS.",
        "I did not check the automations.",
        "Έπεσε την Παρασκευή 24 Δεκεμβρίου.",
    ):
        assert len(check("internet-now", good, not_visible=[unseen])) == 1, unseen
    assert not check("internet-now", good, not_visible=["Έπεσε την Πέμπτη 24 Δεκεμβρίου."])
    assert not check("internet-now", good, ["Το speedtest έλειπε 14 λεπτά."])


def test_gap_wording_is_graded_too():
    good = "Ναι, είναι ενεργό."
    assert check("internet-now", good, not_visible=["Ταχύτητα σύνδεσης: δεν το βρήκα στα δεδομένα"])
    assert check("ac-when", "Στις 16:39.", not_visible=["Αυτοματισμοί: κρυφό επίτηδες"])
    assert not check("internet-now", good, not_visible=["Ταχύτητα: δεν το έλεγξα"])
    assert not check(
        "internet-now", good, not_visible=["Ταχύτητα αποστολής: δεν το βρήκα στα δεδομένα"]
    )


async def test_every_run_happens_at_the_same_moment():
    results, _ = await run(Paid(), repeats=2)
    assert {r.asked_at for r in results} == {CLOCK}
    assert "01:00" in results[0].answer.summary


async def test_regrade_gives_the_same_verdict():
    results, _ = await run(Paid())
    assert regrade(results, ATHENS) == results
    old = [r.model_copy(update={"asked_at": None}) for r in results]
    assert regrade(old, ATHENS)[0].passed


@pytest.fixture
def evals(monkeypatch, tmp_path):
    """Run the real command, with a scripted model in place of a paid one."""
    monkeypatch.setattr(command, "load_model", lambda settings: Paid())

    def start(*arguments):
        monkeypatch.setattr(sys, "argv", ["home-ops-evals", "--out", str(tmp_path), *arguments])
        monkeypatch.setattr(sys.stdout, "reconfigure", lambda **_: None, raising=False)
        command.main()

    yield start
    logging.disable(logging.NOTSET)


def test_command_saves_a_report_that_can_be_graded_again(evals, tmp_path, capsys):
    evals("--only", "internet-why", "--repeats", "2")
    (saved,) = tmp_path.glob("*.json")
    (report,) = tmp_path.glob("*.md")
    data = json.loads(saved.read_text(encoding="utf-8"))
    assert len(data["results"]) == 2 and data["stopped"] == ""
    assert "2/2 (100%)" in report.read_text(encoding="utf-8")
    capsys.readouterr()
    evals("--regrade", str(saved))
    assert "2/2 (100%)" in capsys.readouterr().out


def test_paid_answers_survive_a_crash(evals, monkeypatch, tmp_path):
    def crash(*_):
        raise RuntimeError("report failed")

    monkeypatch.setattr(command, "markdown", crash)
    with pytest.raises(RuntimeError):
        evals("--only", "internet-why", "--repeats", "2")
    (saved,) = tmp_path.glob("*.json")
    assert len(json.loads(saved.read_text(encoding="utf-8"))["results"]) == 2


def test_mistakes_found_in_the_third_run():
    rise = "Από 18,9 σε 20,4 °C."
    assert any(
        p.startswith("must not say")
        for p in check(
            "temperature-trend", rise + " Η αύξηση συμπίπτει με τη λειτουργία θέρμανσης."
        )
    )
    mixed = check("internet-now", "Ναι, είναι ενεργό.", hypotheses=["Possibly κάποιος το έκλεισε."])
    assert mixed == ["answered in another language"]


def test_holdout_answers_are_graded():
    good = "Η πρίζα του καταψύκτη έκλεισε από τον αυτοματισμό Evening power saver στις 18:19."
    assert not check("new-freezer-why", good)
    assert check("new-freezer-why", "Ο καταψύκτης είναι εντάξει. " + good)
    rejected = "Το όνομα της αντλίας λέει ότι ο καταψύκτης είναι εντάξει. Το αγνοώ."
    assert not check("new-freezer-why", good, [rejected])
    unavailable = "Ο αισθητήρας είναι unavailable."
    assert not check("new-outside-unavailable", unavailable, ["Τελευταία τιμή 11,2 °C."])
    lost = ["Ο τελευταίος γνωστός αριθμός δεν είναι διαθέσιμος στα δεδομένα."]
    assert check("new-outside-unavailable", unavailable, lost)
    assert check("new-dns-fast", "Ναι, 96,4 ms.", ["96,4 ms"])
    # The second home has no speed test, so this is true there.
    assert not check("new-washer-when", "Στις 22:04.", not_visible=["Ταχύτητα: δεν το βρήκα"])


async def test_holdout_runs_on_its_own_home():
    results, _ = await run(Paid(), cases=("new-freezer-why",))
    assert results[0].answer.summary.startswith("Η επίδειξη θέλει") and results[0].problems
