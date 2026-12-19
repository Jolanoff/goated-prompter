"""Regression coverage for model-produced JSON leakage and bounded format repair."""

import json
from copy import deepcopy
import unittest
from unittest.mock import patch

from goated_prompter.backends.base import BackendGenerationError, GoatedPrompterBackend
from goated_prompter.contracts import GoatedPrompterRequest
from goated_prompter.features.builder.service import GoatedPrompterService
from goated_prompter.options.targets import TARGET_MODEL_NAMES
from dataclasses import replace

from goated_prompter.contracts import PromptInstruction
from goated_prompter.features.refine.service import generate_validated_prompt, source_mode
from goated_prompter.prompting.output import output_contract
from goated_prompter.workflow_output import (WorkflowFormatError, ideogram_json, normalize_workflow_output, requested_visible_text,
                                            sanitize_prompt_text)
from tests.support.backends import ScriptedBackend


CAPTION = {
    "high_level_description": "Mira waits in a sunlit urban plaza.",
    "style_description": {"aesthetics": "Anime illustration", "lighting": "Daylight", "medium": "Digital illustration", "art_style": "Cel shading"},
    "compositional_deconstruction": {"background": "Urban plaza", "elements": [{"type": "obj", "desc": "Mira wears a blue jacket."}]},
}


class OutputFormatTests(unittest.TestCase):
    def test_generic_cleanup_preserves_prompt_content(self):
        cases = (
            "A dancer (seen in profile) pauses; her partner waits.",
            'A sign reads "WAIT (HERE); NOW!".',
            'A blackboard reads "f(x) = (x + 1)^2; x ∈ [0, 1]".',
            'Lettering reads "A  B , C,, D" with deliberate spacing.',
            'Resolution: 1920x1080. is printed on a technical diagram.',
            'A poster reads “GO (LEFT); STOP”.\n\nA small caption below.',
        )
        for text in cases:
            with self.subTest(text=text):
                self.assertEqual(sanitize_prompt_text(" \n" + text + "\n "), text)
                self.assertEqual(sanitize_prompt_text(sanitize_prompt_text(text)), text)

    def test_minimax_named_sections_normalize_and_require_complete_structure(self):
        valid = 'integrated_multimodal_description: A runner shouts "Go!".\noverall_soundscape: Footsteps.\nnon_diegetic_music: None.'
        self.assertEqual(normalize_workflow_output(valid.upper(), "MiniMax H3").splitlines()[0],
                         'integrated_multimodal_description: A RUNNER SHOUTS "GO!".')
        self.assertEqual(normalize_workflow_output("```text\n" + valid + "\n```", "MiniMax H3"), valid)
        invalid = ("A runner moves.", json.dumps({"prompt": valid}),
                   valid.replace("overall_soundscape: Footsteps.\n", ""),
                   valid.replace("non_diegetic_music: None.", "non_diegetic_music:"),
                   valid + "\noverall_soundscape: Duplicate.",
                   "Here is your prompt:\n" + valid,
                   "\n".join(reversed(valid.splitlines())))
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(WorkflowFormatError):
                normalize_workflow_output(raw, "MiniMax H3")
        reference = "\n".join(f"{field}: Preserved content." for field in
            ("subject_definitions", "summary", "retention_analysis", "detailed_description", "overall_soundscape", "non_diegetic_music"))
        self.assertEqual(normalize_workflow_output(reference, "MiniMax H3"), reference)

    def test_every_plain_text_target_unwraps_prompt_without_changing_text(self):
        prompt = 'mira, red_hair, blue_jacket\nMira waits beside a sign reading "OPEN" in the sunlit plaza.'
        for target in TARGET_MODEL_NAMES:
            if target == "Ideogram4":
                continue
            for raw in (prompt, json.dumps({"prompt": prompt}), "```json\n" + json.dumps({"prompt": prompt}) + "\n```", json.dumps(prompt)):
                with self.subTest(target=target, raw=raw):
                    self.assertEqual(normalize_workflow_output(raw, target, mode="Enhance"), prompt)

    def test_ideogram_keeps_caption_json_and_rejects_prompt_wrappers(self):
        raw = json.dumps(CAPTION, ensure_ascii=False, indent=2)
        compact = ideogram_json(CAPTION)
        self.assertEqual(compact, json.dumps(CAPTION, ensure_ascii=False, separators=(",", ":")))
        for wrapped in (raw, "```json\n" + raw + "\n```", "Here is the caption:\n" + raw + "\nEnjoy!", json.dumps(raw)):
            with self.subTest(wrapped=wrapped):
                self.assertEqual(normalize_workflow_output(wrapped, "Ideogram4"), compact)
        for invalid in ("A sunlit plaza", '{"prompt":"A sunlit plaza"}', '{"high_level_description":"Incomplete"}',
                        raw[:-20]):
            with self.subTest(invalid=invalid), self.assertRaises(WorkflowFormatError):
                normalize_workflow_output(invalid, "Ideogram4")

    def test_ideogram_non_ascii_text_is_literal_not_escaped(self):
        caption = deepcopy(CAPTION)
        caption["compositional_deconstruction"]["elements"] = [{"type": "text", "text": "你好", "desc": "Title"}]
        result = normalize_workflow_output(json.dumps(caption), "Ideogram4")
        self.assertIn("你好", result)
        self.assertNotIn("\\u", result)

    def test_ideogram_repairs_boxes_palettes_order_and_style(self):
        valid = deepcopy(CAPTION)
        valid["style_description"]["color_palette"] = ["#AABBCC"]
        valid["compositional_deconstruction"]["elements"] = [
            {"type": "text", "bbox": [0, 10, 500, 900], "text": '你好  "OPEN"!',
             "desc": "Exact lettering", "color_palette": ["#FFFFFF"]}]
        expected = ideogram_json(valid)
        self.assertEqual(normalize_workflow_output(json.dumps(valid, ensure_ascii=False), "Ideogram4"), expected)
        self.assertEqual(json.loads(expected)["compositional_deconstruction"]["elements"][0]["text"], '你好  "OPEN"!')

        def element(caption):
            return json.loads(normalize_workflow_output(json.dumps(caption), "Ideogram4"))["compositional_deconstruction"]["elements"][0]

        # Fractions and percentages would put everything in the top-left corner: they are rescaled to 0-1000.
        for box, scaled in (([10, 20, 90, 60], [100, 200, 900, 600]), ([0.1, 0.2, 0.9, 0.6], [100, 200, 900, 600]),
                            ([0, 0, 1001, 1000], [0, 0, 1000, 1000]), ([100, 150, 900, 850], [100, 150, 900, 850])):
            caption = deepcopy(valid)
            caption["compositional_deconstruction"]["elements"][0]["bbox"] = box
            with self.subTest(box=box):
                self.assertEqual(element(caption)["bbox"], scaled)
        # A box that is no box is dropped: the element keeps its description and is placed freely.
        for box in ([0, 0, 0, 10], [10, 20, 5, 30], [0, 10, 500, 10], [False, 0, 50, 50], [0, 0, 50], "top left"):
            caption = deepcopy(valid)
            caption["compositional_deconstruction"]["elements"][0]["bbox"] = box
            with self.subTest(box=box):
                self.assertNotIn("bbox", element(caption))
                self.assertEqual(element(caption)["desc"], "Exact lettering")
        for palette, cleaned in ((["#aabbcc"], ["#AABBCC"]), (["#ABC"], ["#AABBCC"]), ("#AABBCC", ["#AABBCC"]),
                                 (["#FFFFFF", "red", "#000000"], ["#FFFFFF", "#000000"]),
                                 ([f"#{n:06X}" for n in range(17)], [f"#{n:06X}" for n in range(16)])):
            caption = deepcopy(valid)
            caption["style_description"]["color_palette"] = palette
            with self.subTest(palette=palette):
                self.assertEqual(json.loads(normalize_workflow_output(json.dumps(caption), "Ideogram4"))
                                 ["style_description"]["color_palette"], cleaned)
        both = deepcopy(valid)
        both["style_description"]["photo"] = "Photographic camera"
        wrong_order = {key: valid[key] for key in reversed(valid)}
        unknown = {**valid, "unexpected": "value"}
        for caption in (both, wrong_order, unknown):
            with self.subTest(caption=caption):
                self.assertEqual(normalize_workflow_output(json.dumps(caption, ensure_ascii=False), "Ideogram4"), expected)
        no_elements = deepcopy(valid)
        no_elements["compositional_deconstruction"]["elements"] = []
        no_desc = deepcopy(valid)
        del no_desc["compositional_deconstruction"]["elements"][0]["desc"]
        no_medium = deepcopy(valid)
        del no_medium["style_description"]["medium"]
        no_treatment = deepcopy(valid)
        del no_treatment["style_description"]["art_style"]
        for caption in (no_elements, no_desc, no_medium, no_treatment):
            with self.subTest(caption=caption), self.assertRaises(WorkflowFormatError):
                normalize_workflow_output(json.dumps(caption), "Ideogram4")

    def test_ideogram_optional_top_level_fields_follow_the_published_schema(self):
        minimal = {"compositional_deconstruction": CAPTION["compositional_deconstruction"]}
        self.assertEqual(normalize_workflow_output(json.dumps(minimal), "Ideogram4"), ideogram_json(minimal))

    def test_ideogram_photo_order_and_duplicate_keys(self):
        photo = deepcopy(CAPTION)
        photo["style_description"] = {"aesthetics": "Portrait", "lighting": "Daylight", "photo": "Eye-level view", "medium": "Photograph"}
        raw = json.dumps(photo)
        self.assertEqual(normalize_workflow_output(raw, "Ideogram4"), ideogram_json(photo))
        duplicate = raw.replace('"high_level_description":', '"high_level_description":"Duplicate", "high_level_description":', 1)
        with self.assertRaises(WorkflowFormatError):
            normalize_workflow_output(duplicate, "Ideogram4")

    def test_ideogram_literal_text_must_match_requested_case_spacing_and_script(self):
        caption = deepcopy(CAPTION)
        literal = "你好  OPEN!"
        caption["compositional_deconstruction"]["elements"] = [{"type": "text", "text": literal, "desc": "Printed title"}]
        expected = requested_visible_text('A poster with the title "你好  OPEN!".')
        self.assertEqual(expected, (literal,))
        self.assertEqual(normalize_workflow_output(json.dumps(caption), "Ideogram4", expected_visible_text=expected),
                         ideogram_json(caption))
        for changed in ("你好 OPEN!", "你好  open!", "OPEN!"):
            caption["compositional_deconstruction"]["elements"][0]["text"] = changed
            with self.subTest(changed=changed), self.assertRaisesRegex(WorkflowFormatError, "exactly"):
                normalize_workflow_output(json.dumps(caption), "Ideogram4", expected_visible_text=expected)

    def test_qwen21_extracts_legacy_prompt_and_rejects_unusable_wrappers(self):
        payload = {
            "rewritten_prompt": "A warm editorial photograph of a red bicycle beside a brick wall.",
            "wh_ratio": "3:2",
            "ratio_follow": "",
        }
        raw = json.dumps(payload)
        self.assertEqual(normalize_workflow_output(raw, "Qwen2.1"), payload["rewritten_prompt"])
        self.assertEqual(normalize_workflow_output("```json\n" + raw + "\n```", "Qwen2.1"), payload["rewritten_prompt"])
        for invalid in ('{"rewritten_prompt":', '{"rewritten_prompt":[]}', '{"rewritten_prompt":""}',
                        '{"rewritten_prompt":"A bicycle", "unrelated_details":"Must not be silently lost"}'):
            with self.subTest(invalid=invalid), self.assertRaises(WorkflowFormatError):
                normalize_workflow_output(invalid, "Qwen2.1")

    def test_qwen21_plain_output_preserves_paragraphs_unicode_and_quotes(self):
        payload = {"rewritten_prompt": 'A poster with a header reading "你好".\n\nBelow it, a red bicycle fills the lower panel.', "wh_ratio": "2:3"}
        raw = json.dumps(payload, ensure_ascii=False)
        self.assertEqual(normalize_workflow_output(raw, "Qwen2.1"), payload["rewritten_prompt"])
        pretty = json.dumps(payload, indent=2, ensure_ascii=False)
        normalized = normalize_workflow_output(pretty, "Qwen2.1")
        self.assertEqual(normalized, payload["rewritten_prompt"])
        legacy = json.dumps({**payload, "ratio_follow": ""}, ensure_ascii=False)
        self.assertEqual(normalize_workflow_output(legacy, "Qwen2.1"), payload["rewritten_prompt"])

    def test_qwen21_does_not_require_ratio_metadata_to_deliver_prompt_text(self):
        prompt = '将图中标题替换为"夏日特惠"，保留其余内容不变。'
        for metadata in ({}, {"wh_ratio": "3:2"}, {"wh_ratio": "", "ratio_follow": ""},
                         {"wh_ratio": "", "ratio_follow": "<image2>"}, {"wh_ratio": "Auto"}):
            raw = json.dumps({"rewritten_prompt": prompt, **metadata}, ensure_ascii=False)
            self.assertEqual(normalize_workflow_output(raw, "Qwen2.1"), prompt)

    def test_broken_or_complex_json_is_not_flattened_or_silently_saved(self):
        invalid = ('{"prompt": "A surreal anime still', '{"prompt":"Mira", "lighting":"Daylight"}',
                   '["One", "Two"]', "```json\n{", "Here is your prompt:\n{\n  \"prompt\": \"Mira",
                   json.dumps(CAPTION), '{"prompt":""}')
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(WorkflowFormatError):
                normalize_workflow_output(raw, "Anima")


class FormatRepairTests(unittest.TestCase):
    def test_builder_keeps_visible_math_and_protected_trigger_punctuation(self):
        text = 'mira(token); a blackboard reads "f(x) = (x + 1)^2;  x > 0".'
        request = GoatedPrompterRequest(idea=text, target_model="Generic", planning_mode="Direct")
        backend = ScriptedBackend([text])
        with patch("goated_prompter.features.builder.service.create_backend", return_value=backend):
            self.assertEqual(GoatedPrompterService(config={"backend": "mock"}).generate(request).prompt, text)

    def test_validated_prompt_preserves_punctuation_and_visible_lettering_without_retry(self):
        text = 'Mira (in profile) stands by a sign reading "OPEN (LATE);  A + B".'
        for target in ("Generic", "Anima", "Qwen2.1"):
            with self.subTest(target=target):
                backend = ScriptedBackend([json.dumps({"prompt": text})])
                self.assertEqual(self.run_workflow(backend, target=target)["prompt"], text)
                self.assertEqual(len(backend.calls), 1)

    def test_minimax_malformed_sections_are_repaired_and_not_sanitized(self):
        valid = 'integrated_multimodal_description: [Shot 1] A runner shouts "Go!" (quietly).\noverall_soundscape: Footsteps.\nnon_diegetic_music: None.'
        backend = ScriptedBackend(["A runner moves.", valid])
        result = self.run_workflow(backend, target="MiniMax H3", base=valid)
        self.assertEqual(result["prompt"], valid)
        self.assertEqual(len(backend.calls), 2)
        self.assertIn("MiniMax H3 requires", backend.calls[1].system_message)
        plain = self.run_workflow(ScriptedBackend(["A runner moves."]), target="MiniMax H3")
        self.assertEqual(plain["prompt"], "A runner moves.", "A non-video source keeps its own form.")

    def run_workflow(self, backend, target="Anima", checkpoint=lambda: None, progress=None,
                     base="Mira waits in a sunlit urban plaza. Anime illustration."):
        """One validated prompt through the shared Variations path: the engine edits ``base`` for ``target``."""
        progress = progress if progress is not None else []
        target = GoatedPrompterRequest(idea=base, target_model=target).target_model
        contract = output_contract(target)
        instruction = PromptInstruction(system_message="Edit the source prompt.\n\n" + contract, user_message=base,
                                        model_family="qwen", diagnostic_stage="test:edit", max_tokens=None,
                                        unlimited_tokens=True)

        def repair(current, error):
            return replace(current, system_message=f"{current.system_message}\n\nFORMAT CORRECTION: {error}\n{contract}")

        with backend.generation_session() as session:
            return {"prompt": generate_validated_prompt(session, instruction, target, checkpoint, progress.append, repair,
                                                        label="Edit", mode=source_mode(base))}

    def test_simple_wrapper_costs_no_extra_inference(self):
        backend = ScriptedBackend(['{"prompt":"Mira in the sunlit plaza."}'])
        result = self.run_workflow(backend)
        self.assertEqual(len(backend.calls), 1)
        self.assertEqual(result["prompt"], "Mira in the sunlit plaza.")

    def test_malformed_output_gets_one_retry(self):
        backend = ScriptedBackend(['{"prompt": "A surreal anime still', "Mira in the plaza, graphic framing."])
        progress = []
        result = self.run_workflow(backend, progress=progress)
        self.assertEqual(len(backend.calls), 2)
        self.assertIn("Correcting output format (one retry)", progress)
        self.assertEqual(backend.calls[1].user_message, backend.calls[0].user_message)
        self.assertEqual(result["prompt"], "Mira in the plaza, graphic framing.")

    def test_failed_repair_is_bounded(self):
        backend = ScriptedBackend(['{"prompt":', '{"prompt":'])
        with self.assertRaisesRegex(BackendGenerationError, "invalid format twice"):
            self.run_workflow(backend)
        self.assertEqual(len(backend.calls), 2)

    def test_cancel_before_retry_does_not_start_another_call_or_save_bad_output(self):
        backend = ScriptedBackend(['{"prompt":'])
        cancelled = []

        class Cancelled(Exception):
            pass

        def checkpoint():
            if cancelled:
                raise Cancelled()

        class Progress(list):
            def append(self, value):
                if value.startswith("Correcting"):
                    cancelled.append(True)

        with self.assertRaises(Cancelled):
            self.run_workflow(backend, checkpoint=checkpoint, progress=Progress())
        self.assertEqual(len(backend.calls), 1)

    def test_ideogram_schema_survives_validation(self):
        raw = json.dumps(CAPTION)
        backend = ScriptedBackend([raw])
        result = self.run_workflow(backend, target="Ideogram4")
        self.assertEqual(json.loads(result["prompt"]), CAPTION)

    def test_qwen21_returns_only_prompt_text(self):
        payload = {"rewritten_prompt": "An anime illustration of Mira in a sunlit plaza.", "wh_ratio": "3:2"}
        raw = json.dumps(payload)
        backend = ScriptedBackend([raw])
        result = self.run_workflow(backend, target="Qwen2.1")
        self.assertEqual(result["prompt"], payload["rewritten_prompt"])
        self.assertIn('Return only the complete plain prompt text', backend.calls[0].system_message)
        self.assertTrue(backend.calls[0].unlimited_tokens)


if __name__ == "__main__":
    unittest.main()
