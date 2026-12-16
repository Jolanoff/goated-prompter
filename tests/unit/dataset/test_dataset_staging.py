"""Staging: a cast of two or more gets its moments and their bodies planned once and dealt per image; scripted, no model."""

import json
import random
import re
import unittest
from unittest.mock import patch

from goated_prompter.backends.mock import MockBackend
from goated_prompter.contracts import GoatedPrompterRequest
from goated_prompter.features.dataset.v2 import scenes, understanding
from goated_prompter.features.dataset.v2.draft import default_dataset_draft
from goated_prompter.features.dataset.v2.scenes import staging
from goated_prompter.local_jobs import JobCancelled
from tests.helpers import enter_context
from tests.support.dataset_scenes import composer_user, without_looks, without_places

MOMENTS = ("handing over the cup", "pouring the tea", "a toast with both cups", "sitting down together",
           "wiping a spill", "laughing over the tray")


def person(support="standing", side="left", depth="level", facing="toward reader", hands="both hands at the sides",
           pose="upright, head turned to the left"):
    return {"support": support, "pose": pose, "side": side, "depth": depth, "facing": facing, "hands": hands}


def arrangement(moment, reader, guest):
    return {"moment": moment, "people": {"reader": reader, "guest": guest}}


def answer(count=staging.VARIANTS):
    sides = (("left", "right"), ("right", "left"), ("centre", "left"))
    return {"stagings": [arrangement(MOMENTS[index],
                                     person("sitting", sides[index % 3][0], facing="toward guest",
                                            hands=f"left hand holds a cup, right hand on the {sides[index % 3][1]} knee"),
                                     person(staging.SUPPORTS[index], sides[index % 3][1],
                                            "front" if index % 2 else "level", "toward reader",
                                            "right hand on the reader's shoulder"))
                         for index in range(count)]}


class StagingTests(unittest.TestCase):
    def setUp(self):
        self.data = {**default_dataset_draft(), "subject": "A guest brings a reader tea", "amount": 4, "seed": 73,
                     "seed_mode": "fixed"}
        self.value = {"path": "character", "summary": "A guest brings a reader tea", "fixed": "", "randomized": "",
                      "must": [], "avoid": [], "characters": [
                          {"label": "reader", "kind": "human", "gender": "", "custom": "", "pronoun": "", "count": 1},
                          {"label": "guest", "kind": "human", "gender": "", "custom": "", "pronoun": "", "count": 1}]}
        self.brief = understanding.apply_rules(self.value, self.data)

    def test_only_a_new_moment_with_every_body_complete_and_a_place_per_person_is_kept(self):
        labels = ["reader", "guest"]
        good = arrangement("handing over the cup", person(side="left"), person(side="right"))
        kept = staging.arrangements({"stagings": [
            good,
            arrangement("pouring", person(side="left"), person(side="left")),  # both in one place
            arrangement("a toast", person(support="floating"), person(side="right")),  # an unknown support
            arrangement("a spill", person(side="left", hands=" "), person(side="right")),  # no hands
            arrangement("a pause", person(side="left", pose=""), person(side="right")),  # no body shape
            {"moment": "sitting", "people": {"reader": person(side="left")}},  # someone missing
            arrangement(" ", person(side="left"), person(side="right")),  # no moment
            arrangement("Handing over the cup.", person(side="right"), person(side="left")),  # the same moment again
        ]}, labels)
        self.assertEqual(kept, [good])
        front = arrangement("pouring", person(side="left"), person(side="left", depth="front"))
        self.assertEqual(staging.arrangements({"stagings": [front]}, labels)[0]["people"]["guest"]["depth"], "front",
                         "one in front of the other is two places")
        with self.assertRaises(ValueError):
            staging.arrangements({"stagings": [arrangement("pouring", person(side="left"), person(side="left"))]}, labels)

    def test_a_mirrored_moment_swaps_left_and_right_everywhere(self):
        flipped = staging.mirrored(arrangement("a turn to the left", person(side="left", facing="to the right",
                                                                           hands="left hand on the cup"),
                                               person(side="centre")))
        self.assertEqual(flipped["moment"], "a turn to the right")
        reader = flipped["people"]["reader"]
        self.assertEqual((reader["side"], reader["facing"], reader["hands"], reader["pose"]),
                         ("right", "to the left", "right hand on the cup", "upright, head turned to the right"))
        self.assertEqual(flipped["people"]["guest"]["side"], "centre")

    def test_every_image_is_dealt_a_moment_with_its_bodies_each_used_once_before_any_repeats(self):
        found = staging.arrangements(answer(3), ["reader", "guest"])
        dealt = staging.deal_staging(found, 7, random.Random(1))
        self.assertEqual(sorted(dealt), list(range(1, 8)))
        self.assertEqual(len({dealt[slot]["moment"] for slot in (1, 2, 3)}), 3, "no repeat before all are used")
        for slot in (1, 2, 3):  # the second time round is the same moment seen from the other side
            self.assertEqual(dealt[slot]["moment"], dealt[slot + 3]["moment"])
            first, again = (dealt[number]["people"]["reader"].split("; hands")[0] for number in (slot, slot + 3))
            if "centre" not in first:
                swapped = re.sub(r"\b(left|right)\b", lambda match: {"left": "right", "right": "left"}[match[1]], first)
                self.assertEqual(swapped, again, "whole words only: upright stays upright")
        # A moment keeps its own bodies: the guest's support is the one planned with that moment.
        planned = {item["moment"]: item["people"]["guest"]["support"] for item in found}
        for slot in range(1, 8):
            self.assertTrue(dealt[slot]["people"]["guest"].startswith(planned[dealt[slot]["moment"]] + ", "))
        self.assertTrue(dealt[1]["people"]["reader"].startswith("sitting, upright, head turned to the "))
        self.assertIn("; hands: ", dealt[1]["people"]["reader"])

    def test_people_change_sides_from_image_to_image(self):
        # A live set put the same person on the left in every image: every second image is the other way round.
        found = [arrangement(moment, person(side="left", facing="toward guest"), person(side="right"))
                 for moment in MOMENTS[:3]]
        dealt = staging.deal_staging(found, 6, random.Random(5))
        sides = ["left" if "on the left of the frame" in dealt[slot]["people"]["reader"] else "right"
                 for slot in range(1, 7)]
        self.assertEqual(sides, ["left", "right", "left", "right", "left", "right"])

    def test_depth_is_said_against_the_camera_never_against_another_person(self):
        # A live final prompt turned "behind person 1" into "behind the first person".
        text = staging.staging_text(person(side="right", depth="back"))
        self.assertIn("on the right of the frame, farther from the camera", text)
        self.assertIn("nearer the camera", staging.staging_text(person(depth="front")))
        self.assertNotIn("behind", text)

    def test_staging_is_planned_only_for_two_or_more_people_inventing_scenes_without_an_entry(self):
        self.assertTrue(staging.staging_applies(self.brief, {}, guided=False))
        self.assertFalse(staging.staging_applies(self.brief, {}, guided=True), "the user's own scene ideas")
        self.assertFalse(staging.staging_applies(self.brief, {"dealt": {1: "A hands B a cup"}}, guided=False))
        solo = understanding.apply_rules({**self.value, "characters": self.value["characters"][:1]}, self.data)
        self.assertFalse(staging.staging_applies(solo, {}, guided=False))
        with patch.object(staging, "levels", return_value={"action": "locked"}):
            self.assertFalse(staging.staging_applies(self.brief, {}, guided=False), "image 1's arrangement is copied")

    def test_the_request_asks_for_a_moment_and_every_person_under_a_strict_schema(self):
        instruction = staging.staging_instruction({**self.brief, "_family": "gemma"})
        system = " ".join(instruction.system_message.split())
        self.assertEqual(instruction.diagnostic_stage, "dataset_v2:staging")
        self.assertIn("two people never share both", system)
        self.assertIn("different moments differ in supports, poses and limbs, never only in their names", system)
        self.assertIn("People stand side by side at the same depth (\"level\") unless the moment truly puts one of them "
                      "nearer the camera", system)
        self.assertIn("The dataset is safe for work.", system)
        item = instruction.json_schema["properties"]["stagings"]["items"]
        self.assertEqual(item["required"], ["moment", "people"])
        people = item["properties"]["people"]["properties"]
        self.assertEqual(set(people), {"reader", "guest"})
        self.assertIn("toward guest", people["reader"]["properties"]["facing"]["enum"])
        self.assertIn("pose", people["reader"]["required"])
        self.assertNotIn("toward reader", people["reader"]["properties"]["facing"]["enum"])
        self.assertEqual(json.loads(instruction.user_message)["request"], "A guest brings a reader tea")

    def run_plan(self, *answers, checkpoint=lambda: None):
        backend, calls, messages = MockBackend(), [], []
        replies = list(answers)
        def generate(instruction):
            calls.append(instruction)
            return replies.pop(0)
        with patch.object(backend, "generate", side_effect=generate), backend.generation_session() as session:
            plan = staging.staging_plan(session, {**self.brief, "_family": "gemma"}, 4, random.Random(3),
                                        checkpoint=checkpoint, progress=messages.append)
        return plan, calls, messages

    def test_a_usable_answer_is_dealt_and_an_unusable_one_leaves_the_people_to_the_writer(self):
        plan, calls, _ = self.run_plan(json.dumps(answer()))
        self.assertEqual((sorted(plan), len(calls)), ([1, 2, 3, 4], 1))
        self.assertTrue(all(plan[slot]["moment"] in MOMENTS for slot in plan))
        plan, calls, messages = self.run_plan("not json", json.dumps({"stagings": []}))
        self.assertEqual((plan, len(calls)), ({}, 2))
        self.assertIn("Return 6 complete arrangements", calls[1].system_message, "the retry names the problem")
        self.assertIn("the scenes place the people themselves", messages[-1])

    def test_cancelling_while_planning_ends_the_run(self):
        def cancelled():
            raise JobCancelled("cancelled")
        with self.assertRaises(JobCancelled):
            self.run_plan(json.dumps(answer()), checkpoint=cancelled)

    def test_the_scene_writer_gets_each_images_moment_and_bodies_and_its_rule(self):
        without_places(self)
        without_looks(self)
        backend, composer = MockBackend(), []
        def generate(instruction):
            if instruction.diagnostic_stage == "dataset_v2:staging":
                return json.dumps(answer())
            composer.append(instruction)
            rows = composer_user(instruction.user_message)["images"]
            return json.dumps({"scenes": [{
                "subjects": {label: {field: f"{field} of {label}" for field in scenes.SUBJECT_FIELDS}
                             for label in ("reader", "guest")},
                "actions": "the guest brings the reader tea", "position": {"reader": "seated", "guest": "standing"},
                "space": f"room {row['image']}", "camera": "eye level", "extras": "a cup"} for row in rows]})
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        enter_context(self, patch.object(scenes, "create_backend", return_value=backend))
        result = scenes.write_scenes({"backend": "mock"}, GoatedPrompterRequest(idea="tea", planning_mode="Direct"),
                                     self.brief, progress=lambda _message: None)
        self.assertTrue(result["complete"])
        images = composer_user(composer[0].user_message)["images"]
        self.assertTrue(all(image["staging"]["moment"] in MOMENTS for image in images))
        self.assertTrue(all(set(image["staging"]["people"]) == {"reader", "guest"} for image in images))
        system = " ".join(composer[0].system_message.split())
        self.assertIn("STAGING Every image in IMAGES gives its staging", system)
        # A live dance set staged without moments kept every pair standing while its scenes wrote dips and spins.
        self.assertIn("The actions say the request's act at that moment", system)
        self.assertIn("Staging · moment", result["dealt"][1], "each image keeps the moment it was built from")
        self.assertIn("Staging · guest", result["dealt"][1])


if __name__ == "__main__":
    unittest.main()
