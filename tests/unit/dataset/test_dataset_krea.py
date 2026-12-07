"""Krea 2 sets: shots dealt by code, each final prompt written straight from the idea; scripted, no model."""

import json
import random
import unittest
from unittest.mock import patch

from goated_prompter.backends.mock import MockBackend
from goated_prompter.contracts import GoatedPrompterRequest
from goated_prompter.features.dataset.v2 import krea, scenes, understanding
from goated_prompter.features.dataset.v2.draft import default_dataset_draft
from goated_prompter.features.dataset.v2.safety import adult_text, explicit_text
from tests.helpers import enter_context
from tests.support.dataset_scenes import without_looks, without_places

PARAGRAPH = ("A casual smartphone photo from eye level, from the front, in a quiet reading room lit by window light. "
             "A 30-year-old reader with short grey hair sits in an armchair holding an open book on the lap, "
             "looking up at the camera with a calm smile. Shelves and a lamp stand behind. Soft daylight, real phone "
             "photo quality, natural skin texture.")


def person(label, **fields):
    return {"label": label, "kind": "human", "gender": "", "custom": "", "pronoun": "", "count": 1, **fields}


class KreaSetTests(unittest.TestCase):
    def setUp(self):
        self.data = {**default_dataset_draft(), "subject": "A reader reading a book", "amount": 6, "seed": 41,
                     "seed_mode": "fixed", "target": "Krea 2"}
        self.value = {"path": "character", "summary": "A reader reading a book", "fixed": "", "randomized": "",
                      "must": [], "avoid": [], "characters": [person("reader")],
                      "acts": [{"who": ["reader"], "act": "reading a book", "to": []}]}
        self.brief = understanding.apply_rules(self.value, self.data)
        pair = {**self.value, "summary": "A reader reading to a guest",
                "characters": [person("reader"), person("guest")],
                "acts": [{"who": ["reader"], "act": "reading to a guest", "to": ["guest"]}]}
        self.pair = understanding.apply_rules(pair, {**self.data, "subject": "A reader reading to a guest"})

    def test_a_krea_set_of_one_to_four_humans_with_invented_scenes_and_no_entry_is_written_this_way(self):
        self.assertTrue(krea.krea_applies(self.brief, {}, False))
        self.assertTrue(krea.krea_applies(self.pair, {}, False))
        # A thing Understanding listed as a character is part of the act; an animal is another subject.
        things = {**self.brief, "characters": [person("reader"), {**person("book"), "kind": "object"}]}
        self.assertTrue(krea.krea_applies(things, {}, False))
        self.assertEqual([item["label"] for item in krea.krea_people(things)], ["reader"])
        animal = {**self.brief, "characters": [person("reader"), {**person("cat"), "kind": "animal"}]}
        other = {**self.brief, "settings": {**self.brief["settings"], "target": "Anima"}}
        five = {**self.brief, "characters": [person(f"guest {n}") for n in range(1, 6)]}
        known = {**self.brief, "characters": [person("reader", known=True)]}
        self.assertEqual([krea.krea_applies(animal, {}, False), krea.krea_applies(other, {}, False),
                          krea.krea_applies(five, {}, False), krea.krea_applies(known, {}, False),
                          krea.krea_applies(self.brief, {}, True),
                          krea.krea_applies(self.brief, {"dealt": {1: "an entry"}}, False)], [False] * 6)

    def test_the_dealt_choices_spread_over_the_set_and_are_worded_neutrally(self):
        dealt = krea.krea_scenes(self.brief, {}, 6, random.Random(3))
        self.assertEqual(sorted(dealt), [1, 2, 3, 4, 5, 6])
        self.assertEqual(len({scene["krea"]["pose"] for scene in dealt.values()}), 6, "each pose once before any repeats")
        for options in (krea.CAPTURES, krea.HEIGHTS, krea.SIDES, krea.DISTANCES, krea.POSES, krea.LIGHTS,
                        krea.EXPRESSIONS, krea.FRAMINGS, krea.BUILDS, krea.SAFE_CLOTHING, krea.ADULT_CLOTHING,
                        krea.COLOURS):
            self.assertFalse(any(explicit_text(text) or adult_text(text) for text in options))
        first = dealt[1]
        self.assertEqual(set(first["subjects"]["reader"]), {"build", "detail"}, "no look dealt here: build and age")
        self.assertTrue(first["krea"]["clothing"].startswith(krea.SAFE_CLOTHING), "a safe set is dressed")
        self.assertNotIn("framing", first["krea"], "one person has no partners to frame")

    def test_with_two_people_each_gets_their_own_choices_and_the_image_a_framing(self):
        dealt = krea.krea_scenes(self.pair, {}, 4, random.Random(5))
        for scene in dealt.values():
            people = scene["krea"]["people"]
            self.assertEqual(set(people), {"reader", "guest"})
            self.assertIn(scene["krea"]["framing"], krea.FRAMINGS)
            self.assertNotEqual(people["reader"]["age"], people["guest"]["age"], "the people of one image differ")
            self.assertEqual(set(scene["subjects"]), {"reader", "guest"})

    def run_set(self, brief):
        without_places(self)
        without_looks(self)
        backend, calls = MockBackend(), []
        def generate(instruction):
            calls.append(instruction)
            return PARAGRAPH
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        enter_context(self, patch.object(scenes, "create_backend", return_value=backend))
        enter_context(self, patch.object(krea, "create_backend", return_value=backend))
        request = GoatedPrompterRequest(idea="reader", planning_mode="Direct")
        result = scenes.write_scenes({"backend": "mock"}, request, brief, progress=lambda _message: None)
        self.assertEqual((result["complete"], calls), (True, []), "the shots are dealt by code")
        self.assertTrue(krea.krea_written(result["scenes"]))
        written = krea.write_krea_prompts({"backend": "mock"}, request, brief, result["scenes"],
                                          progress=lambda _message: None)
        return written, calls

    def test_a_krea_set_gets_its_scenes_without_a_scene_writer_and_one_call_per_final_prompt(self):
        written, calls = self.run_set(self.brief)
        self.assertEqual([call.diagnostic_stage for call in calls], ["dataset_v2:krea"] * 6)
        self.assertTrue(all(item["prompt"] == PARAGRAPH for item in written))
        message = json.loads(calls[0].user_message)
        self.assertEqual(message["idea"], "A reader reading a book")
        self.assertEqual(set(message["image"]), {"capture", "camera", "pose", "light", "expression", "place", "look",
                                                 "age", "build", "clothing"})
        self.assertNotIn("people", message["understood"], "one person is described in the idea's own words")
        self.assertIn("not adult content", calls[0].system_message)
        self.assertIn(f"{krea.KREA_WORDS[self.brief['settings']['length']]} words", calls[0].system_message)
        self.assertIn("exactly one person", calls[0].system_message)

    def test_a_pair_is_written_with_its_people_acts_and_the_main_person_rule(self):
        written, calls = self.run_set(self.pair)
        self.assertTrue(all(item["prompt"] == PARAGRAPH for item in written))
        message = json.loads(calls[0].user_message)
        self.assertEqual([item["label"] for item in message["understood"]["people"]], ["reader", "guest"])
        self.assertEqual(message["understood"]["acts"], self.pair["acts"])
        self.assertEqual(set(message["image"]["people"]), {"reader", "guest"})
        self.assertIn("exactly 2 people", calls[0].system_message)
        self.assertIn("never write them", calls[0].system_message)

    def test_an_adult_set_is_told_to_name_the_act_plainly(self):
        scene = krea.krea_scenes(self.brief, {}, 1, random.Random(1))[1]
        instruction = krea.krea_instruction({**self.brief, "path": "nsfw_character"}, scene, "gemma")
        self.assertIn("name the act and the bodies plainly", instruction.system_message)
        self.assertIn("idea wins", instruction.system_message)


if __name__ == "__main__":
    unittest.main()
