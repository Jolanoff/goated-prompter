"""The quality check's own logic: audit, checks, blind review and verdict, with synthetic data (no model)."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.helpers import enter_context
from tests.quality import audit, checks, judge, report, worker

ROOT = Path(__file__).resolve().parents[3]


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "audit.json"
            subprocess.run([sys.executable, str(ROOT / "tests/quality/worker.py"), "audit", "--code-root", str(ROOT),
                            "--main-root", str(ROOT), "--out", str(out)], check=True, cwd=ROOT, capture_output=True)
            cls.dump = json.loads(out.read_text(encoding="utf-8"))

    def test_the_current_code_has_no_unaccepted_collision_and_every_setting_builds(self):
        self.assertEqual(audit.collisions(self.dump), [])
        self.assertEqual(audit.duplicates(self.dump), [])
        self.assertEqual(audit.summary(self.dump)["errors"], {})
        for owner in ("creativity", "length", "director", "target", "style"):
            self.assertIn(owner, self.dump["owners"])
        self.assertIn("director Explicit Adult", self.dump["assembled"])

    def test_a_guide_speaking_for_another_setting_is_flagged_unless_accepted(self):
        dump = {"owners": {"director": {"X": "Direct the bodies. Keep it concise and never invent props."},
                           "length": {"Short": "Keep it concise."}}, "assembled": {}}
        found = {(item["decision"], item["word"]) for item in audit.collisions(dump)}
        self.assertEqual(found, {("length", "concise"), ("invention", "invent")})
        owners, _ = audit.load_rules()
        allowed = [{"owner": "director", "decision": "invention", "phrase": "never invent props", "reason": "test"}]
        self.assertEqual([item["decision"] for item in audit.collisions(dump, (owners, allowed))], ["length"])

    def test_the_same_rule_in_two_guides_is_a_duplicate(self):
        rule = "Describe each person one after another with their own place in the frame always."
        dump = {"owners": {"target": {"A": rule}, "director": {"B": rule}}, "assembled": {}}
        self.assertEqual(len(audit.duplicates(dump)), 1)

    def test_changes_list_added_and_removed_sentences(self):
        old = {"owners": {"length": {"Short": "One. Two."}}, "assembled": {"default": "x"}}
        new = {"owners": {"length": {"Short": "One. Three."}}, "assembled": {"default": "y"}}
        rows, assembled = audit.changes(old, new)
        self.assertEqual(rows, [{"where": "length / Short", "added": ["Three."], "removed": ["Two."]}])
        self.assertEqual(assembled, ["default"])
        new_found, fixed, _ = audit.compare_findings([{"owner": "a", "sentence": "s"}], [])
        self.assertEqual((new_found, len(fixed)), ([], 1))


def builder_row(prompt, *, seed=1, ok=True, case_id="b"):
    return {"id": case_id, "kind": "builder", "seed": seed, "ok": ok, "case": {"target": "Generic", "idea": "a cat naps"},
            "output": {"prompt": prompt}}


class Checks(unittest.TestCase):
    def test_a_written_prompt_counts_and_a_failed_case_counts_as_nothing_written(self):
        self.assertEqual(checks.case_checks(builder_row("A cat naps on a rug."))["written"], 1.0)
        self.assertEqual(checks.case_checks(builder_row("", ok=False))["written"], 0.0)

    def test_the_format_check_wants_the_final_form(self):
        normalize = lambda prompt, target, mode=None: prompt.strip().removeprefix("Prompt: ")
        self.assertTrue(checks._format_ok("A knight kneels.", "Generic", normalize))
        self.assertFalse(checks._format_ok("Prompt: A knight kneels.", "Generic", normalize), "it had to unwrap it")
        self.assertTrue(checks._format_ok('{"a": 1}', "Generic", lambda prompt, target, mode=None: '{"a":1}'))

    def test_model_calls_are_recorded_from_the_backends_events_and_counted(self):
        calls = []
        for event in ({"type": "request", "stage": "planning", "messages": ["kept out"]},
                      {"type": "response_delta", "text": "{"},
                      {"type": "response_complete", "finish_reason": "stop", "tokens": {"prompt": 900, "completion": 100}},
                      {"type": "request", "stage": "final"}, {"type": "error", "message": "loop"},
                      {"type": "request", "stage": "final"},
                      {"type": "response_complete", "finish_reason": "stop", "tokens": {"prompt": 400, "completion": 100}}):
            worker._record_call(calls, event)
        self.assertEqual(calls, [{"stage": "planning", "outcome": "ok", "tokens": {"prompt": 900, "completion": 100}},
                                 {"stage": "final", "outcome": "error"},
                                 {"stage": "final", "outcome": "ok", "tokens": {"prompt": 400, "completion": 100}}])
        row = {**builder_row("A cat naps."), "calls": calls}
        values = checks.case_checks(row)
        self.assertEqual((values["calls_per_image"], values["tokens_per_image"], values["failed_calls"]), (3, 1500, 1))
        self.assertEqual(checks.stage_calls({"cases": [row]}),
                         {"final": {"calls": 2, "failed": 1, "tokens": 500},
                          "planning": {"calls": 1, "failed": 0, "tokens": 1000}})
        self.assertIsNone(checks.case_checks(builder_row("A cat naps."))["calls_per_image"],
                          "a run recorded before calls were kept")

    def test_framing_hints_count_shot_names_and_shown_extents(self):
        named = checks.case_checks(builder_row("A medium shot of two people talking in a kitchen."))
        shown = checks.case_checks(builder_row("Two people stand with their feet on the tiled floor, a table in the "
                                               "foreground and a window behind."))
        self.assertEqual((named["shot_named"], named["extent_shown"]), (1.0, 0.0))
        self.assertEqual((shown["shot_named"], shown["extent_shown"]), (0.0, 1.0))

    def test_a_case_written_with_several_seeds_measures_how_alike_its_prompts_are(self):
        side = checks.side_checks({"cases": [builder_row("A cat naps on a rug.", seed=1),
                                             builder_row("A cat naps on a rug.", seed=2)]})
        self.assertEqual(side["totals"]["prompt_similarity"], 1.0)

    def test_old_and_new_totals_are_compared_by_direction(self):
        old = {"totals": {"written": 1.0, "format_ok": 1.0, "prompt_similarity": .8}}
        new = {"totals": {"written": 0.9, "format_ok": 1.0, "prompt_similarity": .1}}
        rows = {row["check"]: row["change"] for row in checks.compare(old, new)}
        self.assertEqual((rows["written"], rows["format_ok"], rows["prompt_similarity"]), ("worse", "same", "better"))


class BlindReview(unittest.TestCase):
    def pair_sides(self):
        side = lambda text: {"cases": [{"id": "b", "kind": "builder", "seed": 1, "ok": True, "case": {"idea": "a cat"},
                                         "output": {"prompt": text}}]}
        return side("old prompt"), side("new prompt")

    def test_the_reviewer_cannot_tell_which_side_is_new_and_the_key_unblinds_it(self):
        old, new = self.pair_sides()
        packet, key = judge.build_packet(old, new, seed=3)
        self.assertNotIn("candidate", json.dumps(packet))
        self.assertNotIn("baseline", json.dumps(packet))
        new_letter = "A" if key["b / seed 1"]["A"] == "candidate" else "B"
        self.assertIn("new prompt", packet["pairs"][0]["a" if new_letter == "A" else "b"])
        review = {"reviewer": "me", "review_kind": "human", "pairs": {"b / seed 1": {"fidelity": new_letter, "physics": "tie"}}}
        result = judge.unblind(review, key)
        self.assertTrue(result["counts"])
        self.assertEqual(result["dimensions"]["fidelity"], {"wins": 1, "losses": 0, "ties": 0})
        self.assertFalse(judge.unblind({**review, "review_kind": "self_review"}, key)["counts"])

    def test_a_dimension_needs_a_clear_majority(self):
        self.assertEqual(judge.leaning({"wins": 1, "losses": 0, "ties": 0}), "same")
        self.assertEqual(judge.leaning({"wins": 4, "losses": 1, "ties": 1}), "better")
        self.assertEqual(judge.leaning({"wins": 0, "losses": 3, "ties": 2}), "worse")


class Verdict(unittest.TestCase):
    audit_ok = {"new": [], "fixed": [], "remaining": [], "errors": {}}

    def test_a_guard_regression_or_new_collision_is_worse_whatever_else_improved(self):
        rows = [{"check": "written", "kind": "guard", "change": "worse", "baseline": 1, "candidate": .9},
                {"check": "prompt_similarity", "kind": "aim", "change": "better", "baseline": .8, "candidate": .1}]
        self.assertEqual(report.verdict(self.audit_ok, rows, None)[0], "Worse")
        self.assertEqual(report.verdict({**self.audit_ok, "new": [{}]}, [], None)[0], "Worse")

    def test_improvements_without_regressions_are_better_and_tiny_moves_are_no_difference(self):
        rows = [{"check": "prompt_similarity", "kind": "aim", "change": "better", "baseline": .8, "candidate": .1}]
        self.assertEqual(report.verdict(self.audit_ok, rows, None)[0], "Better")
        tiny = checks.compare({"totals": {"prompt_similarity": .30}}, {"totals": {"prompt_similarity": .28}})
        self.assertEqual(report.verdict(self.audit_ok, tiny, None)[0], "No real difference")

    def test_a_difference_within_the_seed_noise_is_chance_but_a_guard_change_never_is(self):
        old = {"totals": {"prompt_similarity": .3, "format_ok": .7}, "noise": {"prompt_similarity": .1, "format_ok": .1}}
        new = {"totals": {"prompt_similarity": .45, "format_ok": .55}, "noise": {}}
        rows = {row["check"]: row for row in checks.compare(old, new)}
        self.assertEqual((rows["prompt_similarity"]["change"], rows["prompt_similarity"]["noise"]), ("same", .2))
        notes = report.verdict(self.audit_ok, list(rows.values()), None)[3]
        self.assertTrue(any("prompt_similarity may have got worse" in note for note in notes), notes)
        self.assertEqual(rows["format_ok"]["change"], "worse", "a broken format is a fact, not a sample")
        rows = {row["check"]: row for row in checks.compare(old, {**new, "totals": {"prompt_similarity": .6}})}
        self.assertEqual(rows["prompt_similarity"]["change"], "worse")

    def test_the_noise_comes_from_paired_runs_and_info_changes_show(self):
        # Both sides run the same cases and seeds: the spread of the per-run differences is the noise.
        old = {"cases": {"a / seed 1": {"prompt_similarity": 0.0, "seconds": 100},
                         "b / seed 1": {"prompt_similarity": 0.0, "seconds": 100}},
               "totals": {"prompt_similarity": 0.0, "seconds": 100}, "noise": {}}
        new = {"cases": {"a / seed 1": {"prompt_similarity": 0.5, "seconds": 50},
                         "b / seed 1": {"prompt_similarity": 0.0, "seconds": 50}},
               "totals": {"prompt_similarity": 0.25, "seconds": 50}, "noise": {}}
        rows = {row["check"]: row for row in checks.compare(old, new)}
        self.assertEqual((rows["prompt_similarity"]["noise"], rows["prompt_similarity"]["change"]), (0.5, "same"),
                         "one run of two moved: within the paired noise")
        self.assertEqual(rows["seconds"]["change"], "better", "half the time is a real change, shown")
        notes = report.verdict(self.audit_ok, list(rows.values()), None)
        self.assertEqual(notes[0], "No real difference", "info never decides the verdict")
        self.assertTrue(any("seconds (info) went down (100 -> 50)" in note for note in notes[3]), notes[3])

    def test_a_case_and_seed_run_twice_keep_both_runs(self):
        rows = [builder_row("Two men talk.") for _ in range(2)]
        self.assertEqual(list(checks.side_checks({"cases": rows})["cases"]), ["b / seed 1", "b / seed 1 (run 2)"])

    def test_seed_noise_and_per_request_averages(self):
        side = checks.side_checks({"cases": [builder_row("A cat naps.", seed=1), builder_row("", seed=2, ok=False)]})
        self.assertEqual(side["noise"]["written"], 0.5, "seeds disagree: 1 and 0, standard error 0.5")
        self.assertEqual(checks.per_request(side, side)["b"]["candidate"]["written"], 0.5)

    def test_identical_instructions_are_reported(self):
        notes = report.verdict({**self.audit_ok, "changes": [], "assembled": []}, [], None)[3]
        self.assertTrue(any("same instructions" in note for note in notes))

    def test_reviewers_preferring_the_old_output_on_fidelity_make_it_worse(self):
        review = {"counts": True, "reviewer": "me", "kind": "human",
                  "dimensions": {"fidelity": {"wins": 0, "losses": 3, "ties": 0}, "creativity": {"wins": 3, "losses": 0, "ties": 0}}}
        self.assertEqual(report.verdict(self.audit_ok, [], review)[0], "Worse")
        page, markdown = report.render({"label": "x", "verdict": report.verdict(self.audit_ok, [], review),
                                        "audit": {**self.audit_ok, "duplicates": [], "changes": [], "assembled": []},
                                        "checks": [], "review": review, "packet": None})
        self.assertIn("Quality report", page)
        self.assertIn("Worse", markdown)


class ModelChoice(unittest.TestCase):
    def test_the_model_is_chosen_like_the_app_chooses_it(self):
        from types import SimpleNamespace
        ready = lambda name, ok=True: SimpleNamespace(profile_id=name.casefold(), label=name, vision_ready=ok)
        found = SimpleNamespace(profiles=(ready("Broken", False), ready("Qwen 9B"), ready("Qwen 27B")))
        with tempfile.TemporaryDirectory() as folder, \
                patch("goated_prompter.director_profiles.discover_director_profiles", return_value=found):
            Path(folder, "config.json").write_text('{"backend": "local_llama_cpp"}', encoding="utf-8")
            Path(folder, "settings.json").write_text('{"selected_profile": "qwen 27b"}', encoding="utf-8")
            base = {"model_config": "config.json", "app_settings": "settings.json"}
            pick = lambda **extra: worker._engine({**base, **extra}, Path(folder))[1]
            self.assertEqual(pick(), "qwen 27b", "the app's selection")
            self.assertEqual(pick(model_profile="Qwen 9B"), "qwen 9b", "quality.json wins")
            self.assertEqual(pick(app_settings=""), "qwen 9b", "else the first ready model")


if __name__ == "__main__":
    unittest.main()
