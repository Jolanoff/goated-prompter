"""The Krea 2 target (goated_prompter/targets/krea2/): shots dealt by code, each final prompt written straight
from the idea; scripted, no model."""

from functools import partial
import json
import random
import re
import unittest
from unittest.mock import patch

from goated_prompter.backends.mock import MockBackend
from goated_prompter.contracts import GoatedPrompterRequest
from goated_prompter.features.dataset import prompts, scenes, understanding
from goated_prompter.targets import krea2
from goated_prompter.targets.krea2 import choices, dataset as krea, rules
from goated_prompter.targets.shared import deal as dealing, pick, placements
from goated_prompter.features.dataset.draft import default_dataset_draft
from goated_prompter.features.dataset.safety import adult_text, explicit_text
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
        self.assertEqual([item["label"] for item in pick.humans(things)], ["reader"])
        animal = {**self.brief, "characters": [person("reader"), {**person("cat"), "kind": "animal"}]}
        other = {**self.brief, "settings": {**self.brief["settings"], "target": "Anima"}}
        five = {**self.brief, "characters": [person(f"guest {n}") for n in range(1, 6)]}
        known = {**self.brief, "characters": [person("reader", known=True)]}
        self.assertEqual([krea.krea_applies(animal, {}, False), krea.krea_applies(other, {}, False),
                          krea.krea_applies(five, {}, False), krea.krea_applies(known, {}, False),
                          krea.krea_applies(self.brief, {}, True),
                          krea.krea_applies(self.brief, {"dealt": {1: "an entry"}}, False)], [False] * 6)

    def test_the_dealt_choices_spread_over_the_set_and_are_worded_neutrally(self):
        dealt = krea.krea_scenes(None, self.brief, {}, 6, random.Random(3))
        self.assertEqual(sorted(dealt), [1, 2, 3, 4, 5, 6])
        self.assertEqual(len({scene["krea"]["pose"] for scene in dealt.values()}), 6, "each pose once before any repeats")
        for options in (choices.CAPTURES, choices.CAPTURES.values(), choices.HEIGHTS, choices.SIDES, choices.DISTANCES, choices.POSES,
                        choices.LIGHTS, choices.EXPRESSIONS, choices.FRAMINGS, choices.BUILDS, choices.SAFE_CLOTHING,
                        choices.ADULT_CLOTHING, choices.COLOURS, choices.SKIN_DETAILS, choices.BACKGROUNDS, (choices.CAMERA_PERSON,),
                        choices.ADULT_EXPRESSIONS, choices.BUSY_MOUTH_EXPRESSIONS, choices.SEEN.values(),
                        (choices.CAMERA_SEEN,)):
            # NOTHING is the owner's own word for nobody dressed ("naked"), which the filter counts as adult.
            self.assertFalse(any(explicit_text(text) or adult_text(text) for text in options if text != choices.NOTHING))
        first = dealt[1]
        self.assertEqual(first["krea"]["finish"], choices.CAPTURES[first["krea"]["capture"]], "each photo its own finish")
        self.assertIn(first["krea"]["skin detail"], choices.SKIN_DETAILS)
        self.assertGreater(len({scene["krea"]["finish"] for scene in dealt.values()}), 1, "no one ending for the set")
        self.assertEqual(set(first["subjects"]["reader"]), {"build", "detail"}, "no look dealt here: build and age")
        self.assertTrue(first["krea"]["clothing"].startswith(choices.SAFE_CLOTHING), "a safe set is dressed")
        self.assertNotIn("framing", first["krea"], "one person has no partners to frame")

    def test_an_adult_set_never_takes_place_where_children_belong(self):
        from goated_prompter.features.dataset.safety import child_place
        self.assertEqual([child_place(text) for text in ("a school restroom", "an empty classroom", "a playground",
                                                         "a student bedroom", "a hotel bathroom", "a soccer field",
                                                         "an office", "a cluttered living room with toys on the floor")],
                         [True, True, True, True, False, False, False, True])

    def test_dealt_choices_that_cannot_go_together_are_never_dealt_together(self):
        adult = {**self.brief, "path": "nsfw_character",
                 "characters": [{**self.brief["characters"][0], "gender": "male"}]}
        dealt = krea.krea_scenes(None, adult, {}, 60, random.Random(7))
        for scene in dealt.values():
            image = scene["krea"]
            if image["pose"] in choices.BACK_RESTING:
                self.assertNotIn("behind", image["camera"], "a back resting on something is seen from the front")
            fixed = choices.CAPTURE_FIXES.get(image["capture"], {})
            if "height" in fixed:
                self.assertIn(f"from {fixed['height']},", image["camera"], "a capture that fixes the height keeps it")
            if "light" in fixed:
                self.assertEqual(image["light"], fixed["light"], "a flash photo is lit by its flash")
            if image["clothing"].startswith(choices.NOTHING):
                self.assertEqual(image["clothing"], choices.NOTHING, "nothing worn has no colour")
            self.assertNotIn("stockings", image["clothing"])
        self.assertTrue(any(scene["krea"]["clothing"] == choices.NOTHING for scene in dealt.values()))

    def test_with_two_people_each_gets_their_own_choices_and_the_image_a_framing(self):
        dealt = krea.krea_scenes(None, self.pair, {}, 4, random.Random(5))
        for scene in dealt.values():
            people = scene["krea"]["people"]
            self.assertEqual(set(people), {"reader", "guest"})
            self.assertIn(scene["krea"]["framing"], choices.FRAMINGS)
            self.assertNotEqual(people["reader"]["build"], people["guest"]["build"], "the people of one image differ")
            self.assertEqual(set(scene["subjects"]), {"reader", "guest"})

    def test_a_capture_the_user_chose_replaces_the_dealt_finish(self):
        scene = krea.krea_scenes(None, self.brief, {}, 1, random.Random(1))[1]
        chosen = {**self.brief, "settings": {**self.brief["settings"], "style": "Realistic", "capture": "Film photo"}}
        image = json.loads(krea.krea_instruction(chosen, scene, "gemma").user_message)["image"]
        self.assertTrue(image["capture"].startswith("Film photo"))
        self.assertNotIn("finish", image)

    def test_a_first_person_image_is_seen_through_a_partner_who_shows_only_hands_and_body(self):
        labels = ["reader", "guest", "host"]
        people = {label: {"look": "short grey hair with brown eyes and fair skin", "age": "30 years old",
                          "build": "slim", "skin detail": "a few small moles", "clothing": "a casual outfit"}
                  for label in labels}
        shot = {"camera": "a close shot from eye level, from the side",
                "placement": {"reader": "sits on a chair; hands on the armrests; face toward host",
                              "guest": "stands beside reader on the left; one hand on a shelf; face toward the camera",
                              "host": "kneels before reader on the left of the frame, facing reader; hands on "
                                       "reader's knees; eyes raised"}}
        placing = {"meetings": ["guest holding a cup", "host passing reader a book"]}
        camera = krea.first_person(labels, people, shot, placing)
        self.assertEqual(camera, shot["camera"])
        self.assertEqual(camera, "a first-person point of view", "short: live writers copied longer camera texts")
        self.assertEqual(people["host"], {"build": "slim", "clothing": "a casual outfit", "skin": "fair skin",
                                          "in view": choices.CAMERA_PERSON, "describe": choices.CAMERA_SEEN},
                         "the one who meets the main person")
        self.assertEqual(shot["placement"]["host"], "kneels before reader, facing reader; hands on reader's knees")
        self.assertIn("age", people["guest"])
        self.assertEqual(shot["placement"]["guest"].split("; ")[-1], "face toward the camera")
        unplaced = {label: dict(person) for label, person in people.items()}
        krea.first_person(["reader", "guest"], unplaced, {"camera": "a close shot"})
        self.assertIn("in view", unplaced["guest"], "without meetings the first partner")

    def test_someone_the_idea_binds_is_marked_and_their_hands_get_no_resting_place(self):
        brief = understanding.apply_rules({**self.value, "characters": [person("reader"), person("guest")],
                                           "acts": [{"who": ["reader"], "act": "reading to a guest", "to": ["guest"]}]},
                                          {**self.data, "subject": "A reader tied to a chair reading to a guest",
                                           "nsfw": True})
        labels = ["reader", "guest"]
        self.assertEqual(dealing.bound_people(brief, labels), {"reader"}, "the main person without a binding act")
        binding = {**brief, "acts": [{"who": ["reader"], "act": "tied the guest to a chair", "to": ["guest"]}]}
        self.assertEqual(dealing.bound_people(binding, labels), {"guest"}, "the one a binding act is done to")
        self.assertEqual(dealing.bound_people(self.pair, labels), set())
        by_id = {entry["id"]: entry for entry in placements.PLACEMENTS}
        answer = json.dumps({"placements": [{"id": "lap-face-to-face", "A": "reader", "B": "guest"}]})
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", return_value=answer))
        with backend.generation_session() as session:
            dealt = krea.krea_scenes(session, brief, {}, 2, random.Random(4), progress=lambda _message: None)
        for scene in dealt.values():
            self.assertEqual(scene["krea"]["people"]["reader"]["held"], dealing.HELD)
            self.assertNotIn("held", scene["krea"]["people"]["guest"])
            self.assertNotRegex(scene["krea"]["placement"]["reader"], r"\bhands?\b")
            self.assertRegex(scene["krea"]["placement"]["guest"], r"\bhands?\b", "only the bound person's")
        self.assertIn("hands on B's hips", by_id["lap-face-to-face"]["A"], "the placement itself is unchanged")

    def test_whoever_enters_someone_in_the_chosen_placements_is_a_man(self):
        by_id = {entry["id"]: entry for entry in placements.PLACEMENTS}
        found = [(by_id["all-fours-kneeling-behind"], {"A": "reader", "B": "guest"}),
                 (by_id["astride-upright"], {"A": "host", "B": "reader"})]
        self.assertEqual(pick.enterers(found), {"guest", "host"})
        brief = self.adult_pair()
        answer = json.dumps({"genders": {"reader": "female", "guest": "female"},
                             "placements": [{"id": "all-fours-kneeling-behind", "A": "reader", "B": "guest"}]})
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", return_value=answer))
        with backend.generation_session() as session:
            dealt = krea.krea_scenes(session, brief, {}, 1, random.Random(4), progress=lambda _message: None)
        people = dealt[1]["krea"]["people"]
        self.assertEqual((people["reader"]["gender"], people["guest"]["gender"]), ("female", "male"))
        self.assertEqual(dealt[1]["krea"]["meetings"], ["guest entering reader from behind"])

    def test_partners_get_an_age_and_a_face_direction_only_where_the_framing_shows_their_faces(self):
        brief = self.adult_pair()
        answer = json.dumps({"placements": [{"id": "all-fours-kneeling-behind", "A": "reader", "B": "guest"}]})
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", return_value=answer))
        with backend.generation_session() as session:
            dealt = krea.krea_scenes(session, brief, {}, 8, random.Random(3), progress=lambda _message: None)
        framings = set()
        for scene in dealt.values():
            image = scene["krea"]
            framings.add(image["framing"])
            self.assertIn("age", image["people"]["reader"], "the main person always")
            self.assertEqual("age" in image["people"]["guest"], image["framing"] == choices.FACES_SEEN)
            if image["framing"] == choices.FACES_OUT:
                self.assertNotRegex(image["placement"]["guest"], r"\bface\b")
                self.assertRegex(image["placement"]["reader"], r"\bhead\b")
        self.assertTrue({choices.FACES_SEEN, choices.FACES_OUT} <= framings)

    def test_a_placed_person_is_named_with_the_gender_the_set_gives_them(self):
        brief = understanding.apply_rules({**self.value, "characters": [person("guest", count=2)]},
                                          {**self.data, "subject": "Guests reading", "nsfw": True})
        labels = [item["label"] for item in pick.humans(brief)]
        answer = json.dumps({"genders": {label: "male" for label in labels},
                             "placements": [{"id": "all-fours-kneeling-behind", "A": labels[0], "B": labels[1]}]})
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", return_value=answer))
        looks = {1: {label: "short grey hair with brown eyes and fair skin" if index else
                     "long red hair with green eyes and tan skin" for index, label in enumerate(labels)}}
        with backend.generation_session() as session:
            scene = krea.krea_scenes(session, brief, {"looks": looks}, 1, random.Random(3),
                                     progress=lambda _message: None)[1]
        image = json.loads(krea.krea_instruction(brief, scene, "gemma").user_message)["image"]
        # Named by role, its noun from the gender the set gives each one (an adult pair without any is a woman and a man).
        self.assertEqual(image["meetings"], ["the man behind entering the woman on all fours from behind"])
        self.assertFalse(any("person" in text for text in image["meetings"]), image["meetings"])

    def test_a_dealt_look_fits_the_gender_and_partners_get_a_shorter_one(self):
        looks = {1: {"reader": "short dark brown hair and a full beard with brown eyes and fair skin",
                     "guest": "long red hair with green eyes and tan skin"}}
        brief = {**self.pair, "characters": [{**item, "gender": "female"} if item["label"] == "reader" else item
                                             for item in self.pair["characters"]]}
        people = krea.krea_scenes(None, brief, {"looks": looks}, 1, random.Random(2))[1]["krea"]["people"]
        self.assertEqual(people["reader"]["look"], "short dark brown hair with brown eyes and fair skin")
        self.assertEqual(people["guest"]["look"], "long red hair and tan skin", "a partner without eye colour")

    def test_clothing_uncovers_who_takes_part_and_expressions_fit_the_act(self):
        brief = {**self.adult_pair(), "kept_words": {"clothing": "a red scarf"}}  # dressed only when asked
        answer = json.dumps({"placements": [{"id": key, "A": "reader", "B": "guest"} for key in (
            "kneeling-close-before-standing", "all-fours-kneeling-behind", "astride-upright")]})
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", return_value=answer))
        with backend.generation_session() as session:
            dealt = krea.krea_scenes(session, brief, {}, 30, random.Random(6), progress=lambda _message: None)
        for scene in dealt.values():
            image = scene["krea"]
            bare = {label for meeting in image["meetings"] for label in image["people"]
                    if meeting.startswith(f"{label} entering") or f"entering {label} " in meeting
                    or meeting.endswith(f"{label}'s legs")}
            self.assertTrue(bare)
            for label in bare:
                worn = image["people"][label]["clothing"].split(", mostly")[0]
                self.assertIn(worn, [*choices.BARE_BELOW, *choices.FOR_MEN.values()], (label, image["meetings"]))
            mouth_busy = any(meeting.startswith("reader's mouth") or meeting.endswith("reader's mouth")
                             for meeting in image["meetings"])
            self.assertIn(image["expression"],
                          choices.BUSY_MOUTH_EXPRESSIONS if mouth_busy else choices.ADULT_EXPRESSIONS)
        safe = krea.krea_scenes(None, self.brief, {}, 6, random.Random(3))
        self.assertTrue(all(scene["krea"]["expression"] in choices.EXPRESSIONS for scene in safe.values()))
        self.assertIn("garments a person would wear in this place", krea.krea_instruction(
            self.brief, safe[1], "gemma").system_message)

    def test_the_things_the_idea_names_go_to_every_image(self):
        brief = {**self.brief, "kept_words": {"objects": "a lamp; a teacup"}}
        scene = krea.krea_scenes(None, brief, {}, 1, random.Random(1))[1]
        image = json.loads(krea.krea_instruction(brief, scene, "gemma").user_message)["image"]
        self.assertEqual(image["the idea's things"], "a lamp; a teacup")
        self.assertIn("the idea's things", krea.krea_instruction(brief, scene, "gemma").system_message)

    def test_a_first_person_framing_in_a_group_marks_its_camera_person(self):
        dealt = krea.krea_scenes(None, self.pair, {}, 8, random.Random(5))
        seen = [scene for scene in dealt.values() if scene["krea"]["framing"] == choices.FIRST_PERSON]
        self.assertTrue(seen)
        for scene in seen:
            self.assertEqual(scene["krea"]["people"]["guest"]["in view"], choices.CAMERA_PERSON)
            self.assertNotIn("age", scene["krea"]["people"]["guest"])
            self.assertEqual(scene["camera"], scene["krea"]["camera"])
        instruction = krea.krea_instruction(self.pair, seen[0], "gemma")
        self.assertIn("never I, me or my", instruction.system_message)
        other = next(scene for scene in dealt.values() if scene["krea"]["framing"] != krea.FIRST_PERSON)
        # Given to every group image, the first-person rule made live writers open other framings with a point of view.
        self.assertNotIn("never I, me or my", krea.krea_instruction(self.pair, other, "gemma").system_message)
        self.assertIn("never write a point of view", krea.krea_instruction(self.pair, other, "gemma").system_message)

    def test_several_of_a_part_only_one_sex_has_give_the_unstated_people_that_sex(self):
        # A live pick made the partners of such an idea the other sex. Neutral words stand in for the anatomy.
        from goated_prompter.features.dataset import safety
        enter_context(self, patch.object(safety, "_SEX_PARTS", {"male": re.compile(r"\bcups?\b"),
                                                                "female": re.compile(r"\bplates?\b")}))
        enter_context(self, patch.object(safety, "_SEVERAL_PARTS", {"male": re.compile(r"\bcups\b"),
                                                                    "female": re.compile(r"\bplates\b")}))
        self.assertEqual([safety.several_parts_sex(text) for text in (
            "a reader given cups", "a reader given a cup", "a reader given cups and a plate", "plates for a guest",
            "a reader")], ["male", "", "", "female", ""])
        brief = understanding.apply_rules({**self.value, "characters": [person("woman", gender="female"),
                                                                        person("guest"), person("host")],
                                           "acts": [{"who": ["woman"], "act": "given cups", "to": []}]},
                                          {**self.data, "subject": "A woman given cups by guests", "nsfw": True})
        labels = [item["label"] for item in pick.humans(brief)]
        implied = pick.implied_genders(brief, labels)
        self.assertEqual(implied, {label: "male" for label in labels[1:]}, "never the stated person's")
        offered = [entry for entry in placements.PLACEMENTS if entry["people"] == 3]
        instruction = pick.placement_instruction(brief, labels, offered, 4, implied=implied)
        self.assertNotIn("genders", instruction.json_schema["properties"], "nothing left for the pick to decide")
        self.assertEqual([item.get("gender") for item in json.loads(instruction.user_message)["people"]],
                         ["female", "male", "male"])
        dealt = krea.krea_scenes(None, {**brief, "path": "sfw_character"}, {}, 2, random.Random(1))
        self.assertEqual([dealt[1]["krea"]["people"][label].get("gender") for label in labels[1:]], ["male", "male"])

    def run_set(self, brief):
        without_places(self)
        without_looks(self)
        backend, calls = MockBackend(), []
        def generate(instruction):
            calls.append(instruction)
            return PARAGRAPH
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        enter_context(self, patch.object(scenes, "create_backend", return_value=backend))
        enter_context(self, patch.object(prompts, "create_backend", return_value=backend))
        request = GoatedPrompterRequest(idea="reader", planning_mode="Direct")
        result = scenes.write_scenes({"backend": "mock"}, request, brief, progress=lambda _message: None)
        self.assertEqual((result["complete"], calls), (True, []), "the shots are dealt by code")
        self.assertTrue(krea.krea_written(result["scenes"]))
        written = partial(prompts.write_target_prompts, krea2.KREA2)({"backend": "mock"}, request, brief, result["scenes"],
                                          progress=lambda _message: None)
        return written, calls

    def test_a_prompt_giving_someone_the_other_genders_genitals_is_written_again_unless_the_idea_asks(self):
        # A live writer surrounded by one gender's parts gave a woman them. Neutral words stand in for the anatomy.
        from goated_prompter.features.dataset import safety
        enter_context(self, patch.object(safety, "_SEX_PARTS", {"male": re.compile(r"\bcups?\b"),
                                                                "female": re.compile(r"\bplates?\b")}))
        self.assertEqual([safety.other_genitals(text) for text in (
            "her large, blue cup", "the woman's cup", "his small plate", "her hand around his cup",
            "her mouth on the man's cup", "her plate", "he holds her cup")], [True, True, True, False, False, False, True])
        self.assertEqual([safety.asks_other_genitals(text) for text in (
            "a woman with a cup", "her cup in his hand", "a woman reading with friends", "a man given cups")],
                         [True, True, False, False])
        backend, calls = MockBackend(), []
        answers = iter(["A reader with her blue cup on the lap.", PARAGRAPH])
        def generate(instruction):
            calls.append(instruction)
            return next(answers)
        scene = krea.krea_scenes(None, self.brief, {}, 1, random.Random(1))[1]
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        enter_context(self, patch.object(prompts, "create_backend", return_value=backend))
        request = GoatedPrompterRequest(idea="reader", planning_mode="Direct")
        written = prompts.write_target_prompts(krea2.KREA2, {"backend": "mock"}, request, self.brief, [scene],
                                               progress=lambda _message: None)
        self.assertEqual((len(calls), written[0]["prompt"]), (2, PARAGRAPH))
        self.assertIn("genitals of the other gender", calls[1].system_message)
        asked = {**self.brief, "input": {**self.brief["input"], "request": "a woman with a cup"}}
        self.assertIsNone(prompts.anatomy_problem("A reader with her blue cup on the lap.", asked))
        # A live writer had a man entered at his genitals: never, whatever the request.
        self.assertEqual([safety.entered_genitals(text) for text in (
            "The guest enters the cup of the reader from behind.", "He enters the reader's warm cup.",
            "The guest enters the reader's backside with his cup.", "The guest enters his cup into the reader's mouth.",
            "The guest's cup enters the reader from behind.")], [True, True, False, False, False])
        self.assertIn("enter a man's genitals", prompts.anatomy_problem("The guest enters the cup of the reader.", asked))
        ruled = {**self.brief, "input": {**self.brief["input"], "rules": ["a woman with a cup"]}}
        self.assertIsNone(prompts.anatomy_problem("A reader with her blue cup on the lap.", ruled), "rules ask too")

    def test_blood_or_an_injury_the_request_never_asks_for_is_written_again_then_taken_out(self):
        from goated_prompter.features.dataset import safety
        self.assertEqual([safety.injury(text) for text in (
            "a bloody lip", "a small cut on the knee", "a bruise on the arm", "the body cut by the frame's edge",
            "blood-orange evening light", "faint lines from a waistband", "a small beauty spot")],
            [True, True, True, False, False, False, False])
        backend, calls = MockBackend(), []
        hurt = "A reader sits by the window. A cut on the arm bleeds. Soft light."
        answers = iter([hurt, hurt])
        def generate(instruction):
            calls.append(instruction)
            return next(answers)
        scene = krea.krea_scenes(None, self.brief, {}, 1, random.Random(1))[1]
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        enter_context(self, patch.object(prompts, "create_backend", return_value=backend))
        request = GoatedPrompterRequest(idea="reader", planning_mode="Direct")
        written = prompts.write_target_prompts(krea2.KREA2, {"backend": "mock"}, request, self.brief, [scene],
                                               progress=lambda _message: None)
        self.assertEqual(len(calls), 2)
        self.assertIn("blood or an injury", calls[1].system_message)
        self.assertEqual(written[0]["prompt"], "A reader sits by the window. Soft light.", "never, after the retry")
        asked = {**self.brief, "input": {**self.brief["input"], "request": "a reader with a bruise"}}
        self.assertIsNone(prompts.injury_problem(hurt, asked))
        self.assertEqual(prompts.without_unasked(hurt, asked), hurt)

    def test_a_prompt_that_makes_someone_under_18_in_an_adult_set_is_written_again_then_never_shown(self):
        # Every dealt age is adult, but a live writer still gave a person of an adult set an age under 18.
        self.assertTrue(all(age >= 18 for age in choices.AGES))
        young = "A casual smartphone photo of a reader, 12 years old, sitting by the window. Soft light."
        adult = {**self.brief, "path": "nsfw_character"}
        scene = krea.krea_scenes(None, adult, {}, 1, random.Random(1))[1]
        request = GoatedPrompterRequest(idea="reader", planning_mode="Direct")
        for answers, written_prompt in (([young, young], ""), ([young, PARAGRAPH], PARAGRAPH)):
            with self.subTest(written=written_prompt):
                backend, calls = MockBackend(), []
                replies = iter(answers)
                def generate(instruction):
                    calls.append(instruction)
                    return next(replies)
                with patch.object(backend, "generate", side_effect=generate), \
                        patch.object(prompts, "create_backend", return_value=backend):
                    written = prompts.write_target_prompts(krea2.KREA2, {"backend": "mock"}, request, adult, [scene],
                                                           progress=lambda _message: None)
                self.assertEqual(len(calls), 2)
                self.assertIn("younger than 18", calls[1].system_message)
                self.assertEqual(written[0]["prompt"], written_prompt)
                self.assertEqual("error" in written[0], not written_prompt, "the image fails, never shown")
        # A safe set may show a child; a prompt that is adult itself never may, whatever the set.
        self.assertIsNone(prompts.minor_problem(young, self.brief))
        self.assertIsNotNone(prompts.minor_problem(f"{young} The reader is {choices.NOTHING}.", self.brief))

    def test_a_prompt_naming_the_frame_or_what_is_not_in_the_picture_is_written_again_then_taken_out(self):
        # The owner's rule: a prompt names what is in the picture, never the frame or what is outside it.
        self.assertEqual([bool(prompts.unseen_problem(text, self.brief)) for text in (
            "His head is out of the frame.", "his arms reach in from the bottom edge of the frame",
            "her face is in the frame", "no tattoos or jewellery", "his hands are not visible",
            "a drain near the edge of the frame", "bound to the chair frame", "an iron bed frame stands behind",
            "the edge of a tub", "the whole picture in focus", "the side of the bed")], [True] * 6 + [False] * 5)
        backend, calls = MockBackend(), []
        framed = "A reader sits by the window. The guest's head is out of the frame. Soft light."
        answers = iter([framed, framed])
        def generate(instruction):
            calls.append(instruction)
            return next(answers)
        scene = krea.krea_scenes(None, self.brief, {}, 1, random.Random(1))[1]
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        enter_context(self, patch.object(prompts, "create_backend", return_value=backend))
        request = GoatedPrompterRequest(idea="reader", planning_mode="Direct")
        written = prompts.write_target_prompts(krea2.KREA2, {"backend": "mock"}, request, self.brief, [scene],
                                               progress=lambda _message: None)
        self.assertEqual(len(calls), 2)
        self.assertIn("Name only what is in the picture", calls[1].system_message)
        self.assertEqual(written[0]["prompt"], "A reader sits by the window. Soft light.")

    def test_a_krea_set_gets_its_scenes_without_a_scene_writer_and_one_call_per_final_prompt(self):
        written, calls = self.run_set(self.brief)
        self.assertEqual([call.diagnostic_stage for call in calls], ["dataset:krea"] * 6)
        self.assertTrue(all(item["prompt"] == PARAGRAPH for item in written))
        message = json.loads(calls[0].user_message)
        self.assertEqual(message["idea"], "A reader reading a book")
        self.assertEqual(set(message["image"]), {"capture", "finish", "camera", "pose", "light", "expression", "place",
                                                 "background", "look", "age", "build", "skin detail", "clothing"})
        self.assertEqual(len({json.loads(call.user_message)["image"]["background"] for call in calls}),
                         len(choices.BACKGROUNDS), "each part of the place once before any repeats")
        self.assertIn('"finish"', calls[0].system_message)
        self.assertNotIn("people", message["understood"], "one person is described in the idea's own words")
        self.assertIn("not adult content", calls[0].system_message)
        self.assertIn(f"{rules.KREA_WORDS[self.brief['settings']['length']]} words", calls[0].system_message)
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
        scene = krea.krea_scenes(None, self.brief, {}, 1, random.Random(1))[1]
        instruction = krea.krea_instruction({**self.brief, "path": "nsfw_character"}, scene, "gemma")
        self.assertIn("name the act and the bodies plainly", instruction.system_message)
        self.assertIn("idea wins", instruction.system_message)

    def test_an_unnumbered_group_in_a_krea_set_is_sized_to_the_casts_placements_hold(self):
        self.assertEqual(krea.krea_group_sizes({"target": "Krea 2"}), (2, 3, 4))
        self.assertEqual(krea.krea_group_sizes({"target": "Krea 2", "source_mode": "guided"}), ())
        self.assertEqual(krea.krea_group_sizes({"target": "Anima"}), ())
        crowd = {**self.value, "characters": [person("reader"), person("guest", count=6)]}
        data = {**self.data, "subject": "A reader reading to guests"}
        sized = understanding.apply_rules(crowd, data, sizes=krea.krea_group_sizes(data))
        self.assertEqual(len(sized["characters"]), 4, "the guessed group fits the largest placement")
        said = understanding.apply_rules(crowd, {**data, "subject": "A reader reading to six guests"},
                                         sizes=krea.krea_group_sizes(data))
        self.assertEqual(len(said["characters"]), 7, "a number the idea gives is kept")

    def adult_pair(self):
        brief = understanding.apply_rules({**self.value, "characters": [person("reader"), person("guest")]},
                                          {**self.data, "subject": "A reader reading to a guest", "nsfw": True})
        self.assertEqual(brief["path"], "nsfw_character")
        return brief

    def test_an_adult_pair_is_placed_by_one_short_call_and_written_in_its_placements(self):
        without_places(self)
        without_looks(self)
        brief = self.adult_pair()
        offered = [entry for entry in placements.PLACEMENTS if entry["people"] == 2]
        answer = json.dumps({"placements": [{"id": entry["id"], "A": "guest", "B": "reader"} for entry in offered[:3]]})
        backend, calls = MockBackend(), []
        def generate(instruction):
            calls.append(instruction)
            return answer if instruction.diagnostic_stage == "dataset:placements" else PARAGRAPH
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        enter_context(self, patch.object(scenes, "create_backend", return_value=backend))
        enter_context(self, patch.object(prompts, "create_backend", return_value=backend))
        request = GoatedPrompterRequest(idea="reader", planning_mode="Direct")
        result = scenes.write_scenes({"backend": "mock"}, request, brief, progress=lambda _message: None)
        self.assertEqual([call.diagnostic_stage for call in calls], ["dataset:placements"])
        self.assertTrue(calls[0].json_output and calls[0].json_schema)
        listed = json.loads(calls[0].user_message)["placements"]
        self.assertEqual({item["id"] for item in listed}, {entry["id"] for entry in offered} - {
            "hands-and-knees-above-reversed"}, "a woman and a man: every placement that can be cast with the bodies "
                                               "it is proven for; one where both receive is proven with women only")
        for scene in result["scenes"]:
            image = scene["krea"]
            self.assertNotIn("pose", image, "the placement is the main person's pose")
            self.assertEqual(set(image["placement"]), {"reader", "guest"})
            self.assertTrue(image["meetings"], "where the bodies meet, apart from the positions")
            self.assertTrue(all(label in scene["actions"] for label in ("reader", "guest")), "the record names everyone")
            if image["framing"] != choices.FIRST_PERSON:  # a first-person view is a partner's eyes
                self.assertTrue(image["camera"].endswith(tuple(placements.VIEWS.values())), image["camera"])
        self.assertEqual(len({scene["krea"]["placement"]["reader"] for scene in result["scenes"][:3]}), 3)
        written = partial(prompts.write_target_prompts, krea2.KREA2)({"backend": "mock"}, request, brief, result["scenes"],
                                          progress=lambda _message: None)
        # The written prompt with what code adds after its opening (krea_finish): where the bodies join, in view.
        self.assertEqual([item["prompt"] for item in written],
                         [krea.krea_finish(PARAGRAPH, scene) for scene in result["scenes"]])
        self.assertTrue(all("joined in clear view" in item["prompt"] for item in written))
        self.assertIn("where their placement", calls[1].system_message)
        self.assertIn("meetings", calls[1].system_message)
        self.assertNotIn("the pose is theirs", calls[1].system_message)
        self.assertTrue(json.loads(calls[1].user_message)["image"]["meetings"])

    def unpicked(self, brief, total, seed):
        """The dealt scenes of an adult set whose pick call answers nothing usable."""
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", return_value="not json"))
        with backend.generation_session() as session:
            return krea.krea_scenes(session, brief, {}, total, random.Random(seed), progress=lambda _message: None)

    def test_an_adult_pair_with_no_gender_at_all_is_a_woman_and_a_man(self):
        # A live pick made "a hot couple" two men.
        brief = self.adult_pair()
        backend, calls = MockBackend(), []
        def generate(instruction):
            calls.append(instruction)
            return "not json"
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        with backend.generation_session() as session:
            krea.krea_scenes(session, brief, {}, 2, random.Random(1), progress=lambda _message: None)
        sent = json.loads(calls[0].user_message)["people"]
        self.assertEqual([item.get("gender") for item in sent], ["female", "male"])
        self.assertNotIn("genders", calls[0].json_schema["properties"], "nothing left for the pick to decide")

    def test_an_adult_set_is_unclothed_unless_the_request_asks_for_clothing(self):
        brief = self.adult_pair()
        worn = lambda dealt: {(person.get("clothing") or scene["krea"]["clothing"]).split(", mostly")[0]
                              for scene in dealt.values() for person in scene["krea"]["people"].values()}
        self.assertEqual(worn(self.unpicked(brief, 8, 2)), {f"everyone {choices.NOTHING}"}, "said once per image")
        dressed = {**brief, "kept_words": {"clothing": "a red scarf"}}
        self.assertTrue(worn(self.unpicked(dressed, 12, 2)) - {f"everyone {choices.NOTHING}"},
                        "clothing asked: the adult states")
        # A live rule saying nobody is dressed was filed under clothing and dressed every image.
        undressed = {**brief, "kept_words": {"clothing": "unclothed"}}
        self.assertEqual(worn(self.unpicked(undressed, 8, 2)), {f"everyone {choices.NOTHING}"})
        self.assertEqual([krea.asks_clothing(words) for words in ("a red scarf", "unclothed", "bare; a red scarf",
                                                                  "", None)], [True, False, True, False, False])
        safe = {**self.pair, "kept_words": {"clothing": "unclothed"}}
        self.assertTrue(worn(krea.krea_scenes(None, safe, {}, 4, random.Random(2))) <= set(choices.SAFE_CLOTHING),
                        "the rule is for adult sets only: a safe set is always dressed")
        self.assertTrue(worn(krea.krea_scenes(None, self.pair, {}, 4, random.Random(2))) <= set(choices.SAFE_CLOTHING))

    def test_each_adult_image_says_one_thing_of_the_genitals_it_shows_and_never_as_a_choice(self):
        brief = self.adult_pair()
        dealt = self.unpicked(brief, 8, 4)
        said = set()
        for scene in dealt.values():
            instruction = krea.krea_instruction(brief, scene, "gemma")
            self.assertNotIn("detail", json.loads(instruction.user_message)["image"])
            self.assertNotIn("{detail}", instruction.system_message)
            said |= {detail for detail in choices.GENITAL_DETAILS if detail and detail in instruction.system_message}
            said |= {"none"} if rules.NO_DETAIL in instruction.system_message else set()
        self.assertEqual(said, {"their state", "none"}, "spread over the set")

    def test_an_age_the_request_gives_replaces_the_dealt_one(self):
        self.assertEqual([krea.stated_age(text) for text in ("a 22 yo reader", "a 33-year-old guest", "aged 25",
                                                             "reads 12 books", "a 16 yo", "40 years old")],
                         [22, 33, 25, None, None, 40])
        pair = {**self.pair, "characters": [{**self.pair["characters"][0], "appearance": "22 yo"},
                                            {**self.pair["characters"][1], "appearance": "33 years old"}]}
        for scene in krea.krea_scenes(None, pair, {}, 6, random.Random(1)).values():
            people = scene["krea"]["people"]
            self.assertEqual(people["reader"]["age"], "22 years old")
            if "in view" not in people["guest"]:  # a camera person has no age
                self.assertEqual(people["guest"]["age"], "33 years old", "a stated age whatever the framing")
        stated = {**self.pair, "characters": [{**self.pair["characters"][0], "appearance": "22 yo"},
                                              self.pair["characters"][1]]}
        for scene in krea.krea_scenes(None, stated, {}, 12, random.Random(1)).values():
            guest = scene["krea"]["people"]["guest"]
            self.assertNotEqual(guest.get("age"), "22 years old", "a dealt age never matches a stated one")
        solo = {**self.brief, "input": {**self.brief["input"], "request": "A 41 year old reader reading a book"}}
        self.assertEqual({scene["krea"]["age"] for scene in krea.krea_scenes(None, solo, {}, 3, random.Random(1)).values()},
                         {"41 years old"})
        trigger = {"text": "29 yo", "kind": "other", "expand": "both", "start": False}
        noted = {**self.brief, "input": {**self.brief["input"], "triggers": [trigger]}}
        self.assertEqual({scene["krea"]["age"] for scene in krea.krea_scenes(None, noted, {}, 3, random.Random(1)).values()},
                         {"29 years old"})

    def test_an_age_goes_to_the_person_it_is_said_of(self):
        self.assertEqual([krea.stated_age(text) for text in ("age: 25", "22 yrs old", "22y", "30 years of age",
                                                             "a 22 y.o. reader", "22 yrs")], [25, 22, 22, 30, 22, 22])
        man, woman = person("reader", gender="male"), person("guest", gender="female")
        brief = {**self.pair, "characters": [man, woman]}
        genders = {"reader": "male", "guest": "female"}
        labels = ["guest", "reader"]  # the one entered was made the main person
        # A man's trigger linked to nobody: its age is his, not the main person's.
        unlinked = {**brief, "input": {**brief["input"], "triggers": [
            {"text": "ohwx, 22 yo blond man", "kind": "other", "expand": "off", "start": False}]}}
        self.assertEqual(krea.stated_ages(unlinked, labels, genders), {"reader": 22})
        # A trigger that names no gender: the first person Understanding lists.
        plain = {**brief, "input": {**brief["input"], "triggers": [
            {"text": "ohwx, 22 yo", "kind": "other", "expand": "off", "start": False}]}}
        self.assertEqual(krea.stated_ages(plain, labels, genders), {"reader": 22})
        # Ages in the idea of a pair: each to the one person of the gender it is said of.
        idea = {**brief, "input": {**brief["input"], "request": "a 22 yo man reading to a 33-year-old blond woman"}}
        self.assertEqual(krea.stated_ages(idea, labels, genders), {"reader": 22, "guest": 33})
        after = {**brief, "input": {**brief["input"], "request": "a man aged 41 reading to a woman"}}
        self.assertEqual(krea.stated_ages(after, labels, genders), {"reader": 41})
        two_men = {**brief, "input": {**brief["input"], "request": "a 22 yo man reading to a man"}}
        self.assertEqual(krea.stated_ages(two_men, labels, {"reader": "male", "guest": "male"}), {},
                         "a gender two people share says nobody")

    def test_a_dealt_look_keeps_a_natural_hair_colour_unless_the_request_asks_for_another(self):
        look = "long pastel pink hair with green eyes and fair skin"
        self.assertEqual(krea.natural_hair(look, "auburn", ""), "long auburn hair with green eyes and fair skin")
        self.assertEqual(krea.natural_hair(look, "auburn", "a reader with pink hair"), look)
        self.assertEqual(krea.natural_hair("cornrowed teal-dyed hair with grey eyes and tan skin", "auburn", ""),
                         "cornrowed auburn hair with grey eyes and tan skin")
        # Blue-black rendered as blue hair in the owner's workflow.
        self.assertEqual(krea.natural_hair("short blue-black hair with grey eyes and tan skin", "auburn", ""),
                         "short auburn hair with grey eyes and tan skin")
        natural = "short jet black hair with blue eyes and tan skin"
        self.assertEqual(krea.natural_hair(natural, "auburn", ""), natural)
        self.assertEqual(krea.natural_hair("beach-waved salt-and-pepper hair with grey eyes", "auburn", ""),
                         "beach-waved auburn hair with grey eyes")
        grey = "short silver grey hair with brown eyes and tan skin"
        self.assertEqual(krea.natural_hair(grey, "auburn", ""), "short auburn hair with brown eyes and tan skin")
        self.assertEqual(krea.natural_hair(grey, "auburn", "", age=60), grey)
        looks = {number: {"reader": look, "guest": "short mint green hair with brown eyes and tan skin"}
                 for number in (1, 2)}
        for scene in krea.krea_scenes(None, self.pair, {"looks": looks}, 2, random.Random(1)).values():
            for person in scene["krea"]["people"].values():
                if "look" in person:  # a camera person keeps no look
                    self.assertTrue(person["look"].split(" hair")[0].endswith(choices.HAIR_COLOURS), person["look"])

    def test_nothing_the_writer_gets_mentions_the_frame_and_partners_get_only_what_is_seen(self):
        # The owner's rule: a prompt names what is in the picture, never the frame or what is outside it.
        brief = self.adult_pair()
        answer = json.dumps({"placements": [{"id": entry["id"], "A": "reader", "B": "guest"}
                                            for entry in placements.PLACEMENTS if entry["people"] == 2][:10]})
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", return_value=answer))
        looks = {number: {"reader": "long wavy black hair with green eyes and fair skin",
                          "guest": "short brown hair with grey eyes and tan skin"} for number in range(1, 13)}
        with backend.generation_session() as session:
            dealt = krea.krea_scenes(session, brief, {"looks": looks}, 12, random.Random(3),
                                     progress=lambda _message: None)
        for scene in dealt.values():
            message = krea.krea_instruction(brief, scene, "gemma").user_message
            self.assertNotRegex(message, r"\b(?:frame|framing)\b|\b(?:bottom|its|the frame's) edges?\b",
                                scene["krea"].get("framing"))
            guest = json.loads(message)["image"]["people"]["guest"]
            self.assertIn(guest["describe"], {*choices.SEEN.values(), choices.CAMERA_SEEN})
            if scene["krea"]["framing"] == choices.FACES_OUT:
                self.assertEqual((guest.get("look"), guest.get("skin")), (None, "tan skin"), "a body: no hair")

    def test_groups_are_shot_close_and_nobody_is_put_on_a_side_of_the_frame(self):
        for entry in placements.PLACEMENTS:
            for letter in placements.LETTERS[:entry["people"]]:
                text = krea._FRAME_SIDE.sub("", entry[letter])
                self.assertNotRegex(text, r"\bframe\b|\b(?:left|right) edge\b|\bon the (?:left|right)\s*(?:[,;]|$)",
                                    entry["id"])
        self.assertNotIn("full-body", " ".join(choices.GROUP_DISTANCES))
        self.assertFalse(any("fully" in framing or " in full" in framing for framing in choices.FRAMINGS))
        brief = self.adult_pair()
        answer = json.dumps({"placements": [{"id": entry["id"], "A": "reader", "B": "guest"}
                                            for entry in placements.PLACEMENTS if entry["people"] == 2][:10]})
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", return_value=answer))
        with backend.generation_session() as session:
            dealt = krea.krea_scenes(session, brief, {}, 20, random.Random(3), progress=lambda _message: None)
        for scene in dealt.values():
            image = scene["krea"]
            self.assertNotRegex(" ".join(image["placement"].values()), r"\bframe\b")
            # A partner looks at the main person: two faces to the camera pulled a rendered pair apart.
            self.assertNotIn("toward the camera", image["placement"]["guest"])
            if image["framing"] != choices.FIRST_PERSON:
                self.assertTrue(image["camera"].startswith(choices.GROUP_DISTANCES), image["camera"])
                # A placed pair from a steady height, from above when someone lies: from near the floor, high above
                # a standing pair or level with a lying one, the owner's images broke.
                lying = any(re.match(r"lies\b", text) for text in image["placement"].values())
                heights = choices.LYING_HEIGHTS if lying else choices.PLACED_HEIGHTS
                # A view that shows where the bodies join carries its own height (placements.OWN_HEIGHT).
                own = [placements.VIEWS[view] for view in placements.OWN_HEIGHT]
                self.assertTrue(image["camera"].endswith(tuple(own)) or any(
                    f"from {height}," in image["camera"] for height in heights), image["camera"])
            else:  # seen through the eyes of someone entering from behind, never face to face or from below
                self.assertFalse(any(re.search(r"from (?:the front|below)$", meeting) for meeting in image["meetings"]))
        solo = krea.krea_scenes(None, self.brief, {}, 8, random.Random(3))
        self.assertTrue(any(scene["krea"]["camera"].startswith("a full-body shot") for scene in solo.values()))

    def test_a_rule_with_options_gives_each_image_one_of_them(self):
        self.assertEqual(krea.rule_options([
            "random between reading aloud, reading quietly, turning pages", "either a lamp or a candle in each image",
            "one of: a chair / a sofa", "randomly choose from tea, coffee and juice", "keep it calm",
            "vary the light", "random poses, random angles"]), [
            ("random between reading aloud, reading quietly, turning pages",
             ["reading aloud", "reading quietly", "turning pages"]),
            ("either a lamp or a candle in each image", ["a lamp", "a candle"]),
            ("one of: a chair / a sofa", ["a chair", "a sofa"]),
            ("randomly choose from tea, coffee and juice", ["tea", "coffee", "juice"])])
        rules = "random between reading aloud, reading quietly, turning pages\nkeep it calm"
        value = {**self.value, "characters": [person("reader"), person("guest")],
                 "acts": [{"who": ["reader"], "act": "reading aloud", "to": ["guest"]},
                          {"who": ["reader"], "act": "turning pages", "to": []}]}
        brief = understanding.apply_rules(value, {**self.data, "subject": "A reader with a guest", "constraints": rules})
        self.assertEqual(krea.act_options(brief), ["reading aloud", "reading quietly", "turning pages"])
        dealt = krea.krea_scenes(None, brief, {}, 6, random.Random(2))
        shown = [scene["krea"]["from the rules"] for scene in dealt.values()]
        self.assertEqual(sorted(shown[:3]), ["reading aloud", "reading quietly", "turning pages"], "each once first")
        for scene in dealt.values():
            message = json.loads(krea.krea_instruction(brief, scene, "gemma").user_message)
            self.assertEqual(message["rules"], ["keep it calm"], "a rule with options is the image's own choice")
            acts = [act["act"] for act in message["understood"]["acts"]]
            self.assertTrue(set(acts) <= {scene["krea"]["from the rules"]}, (acts, scene["krea"]["from the rules"]))
        self.assertNotIn("rules", json.loads(krea.krea_instruction(self.pair, krea.krea_scenes(
            None, self.pair, {}, 1, random.Random(1))[1], "gemma").user_message))

    def test_acts_the_rules_deal_are_each_shown_by_placements_picked_for_them(self):
        rules = "random between reading aloud, reading quietly"
        value = {**self.value, "characters": [person("reader"), person("guest")],
                 "acts": [{"who": ["reader"], "act": "reading aloud", "to": ["guest"]}]}
        brief = understanding.apply_rules(value, {**self.data, "subject": "A reader with a guest", "constraints": rules,
                                                  "nsfw": True})
        offered = [entry for entry in placements.PLACEMENTS if entry["people"] == 2]
        options = krea.act_options(brief)
        self.assertEqual(krea.act_options({**brief, "acts": []}), options, "no act read: the first rule's options")
        self.assertEqual(krea.act_options({**brief, "input": {**brief["input"], "rules": ["keep it calm"]}}), [])
        instruction = pick.placement_instruction(brief, ["reader", "guest"], offered, 6, choices=options)
        item = instruction.json_schema["properties"]["placements"]["items"]
        self.assertEqual(item["properties"]["choice"]["enum"], options)
        self.assertIn("choice", item["required"])
        self.assertEqual(json.loads(instruction.user_message)["choices"], options)
        aloud, quietly = offered[0]["id"], offered[1]["id"]
        answer = {"placements": [{"id": aloud, "A": "reader", "B": "guest", "choice": "reading aloud"},
                                 {"id": aloud, "A": "reader", "B": "guest", "choice": "reading quietly"},
                                 {"id": quietly, "A": "reader", "B": "guest", "choice": "reading quietly"},
                                 {"id": quietly, "A": "reader", "B": "guest", "choice": "dancing"}]}
        found = pick.chosen_placements(answer, offered, ["reader", "guest"], options)
        self.assertEqual([(entry["id"], entry["choice"]) for entry, _ in found],
                         [(aloud, "reading aloud"), (aloud, "reading quietly"), (quietly, "reading quietly")])
        placed = krea._placed_by_act(found, ["reading aloud", "reading quietly"] * 2, 4, random.Random(5), set())
        self.assertEqual((placed[1]["id"], placed[3]["id"]), (aloud, aloud), "only the placement picked for it")
        self.assertEqual({placed[2]["id"], placed[4]["id"]}, {aloud, quietly})
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", return_value=json.dumps(answer)))
        with backend.generation_session() as session:
            dealt = krea.krea_scenes(session, brief, {}, 6, random.Random(5), progress=lambda _message: None)
        self.assertEqual(sorted(scene["krea"]["from the rules"] for scene in dealt.values()),
                         ["reading aloud"] * 3 + ["reading quietly"] * 3)
        self.assertTrue(all(scene["krea"]["meetings"] is not None for scene in dealt.values()))

    def test_the_one_entered_leads_a_woman_never_enters_and_the_pick_names_each_position(self):
        # A live pick cast a woman beneath a man, entering him; the woman being entered was written as the short
        # partner; and the images read as embraces until the position had its everyday name.
        brief = understanding.apply_rules(
            {**self.value, "characters": [person("man", gender="male"), person("woman", gender="female")],
             "acts": [{"who": ["man"], "act": "reading to a woman", "to": ["woman"]}]},
            {**self.data, "subject": "A man reading to a woman", "nsfw": True})
        self.assertEqual([item["gender"] for item in brief["characters"]], ["male", "female"])
        answer = {"placements": [{"id": "astride-upright", "A": "woman", "B": "man", "position": "rider on top"},
                                 {"id": "all-fours-kneeling-behind", "A": "woman", "B": "man",
                                  "position": "low bridge"}]}
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", return_value=json.dumps(answer)))
        with backend.generation_session() as session:
            dealt = krea.krea_scenes(session, brief, {}, 4, random.Random(2), progress=lambda _message: None)
        for scene in dealt.values():
            image = scene["krea"]
            self.assertFalse(any(meeting.startswith("woman entering") for meeting in image["meetings"]))
            self.assertEqual(list(image["people"])[0], "woman", "the one entered is the main person")
            self.assertIn(image["position"], {"rider on top", "low bridge"})
            self.assertNotIn("position", json.loads(krea.krea_instruction(brief, scene, "gemma").user_message)["image"])
            written = "A photo of a room. The man kneels. Soft light."
            self.assertEqual(krea.krea_finish(written, scene),
                             f"A photo of a room. They are in {'an' if image['position'][0] == 'o' else 'a'} "
                             f"{image['position']} position, their bodies joined in clear view. The man kneels. Soft light.", "named after the opening")
            self.assertEqual(krea.krea_finish(f"In {image['position']}.", scene), f"In {image['position']}.")
        # A name that repeats the idea's own words loses them; one that is then only a side is no name.
        self.assertEqual([krea.position_name(name, "a reader reading to a guest") for name in (
            "reading kneeling between", "reading from behind", "rider on top", "")],
            ["kneeling between", "", "rider on top", ""])
        # A name made only of the placement's own words adds nothing.
        self.assertEqual([krea.position_name(name, "a reader", "sits upright astride the guest, knees apart")
                          for name in ("astride", "sitting upright astride", "rider on top")],
                         ["", "", "rider on top"])
        instruction = pick.placement_instruction(brief, ["man", "woman"], placements.PLACEMENTS[:3], 4)
        self.assertIn("position", instruction.json_schema["properties"]["placements"]["items"]["required"])

    def test_an_image_with_meetings_says_the_act_in_its_opening_and_is_seen_from_where_the_bodies_join(self):
        # Rendered in the owner's workflow, an act said mid-prompt showed in no image and a rider seen from the side hid
        # the joining; said in the opening and seen from the side that faces it, it showed. Neutral words stand in for
        # the anatomy.
        from goated_prompter.features.dataset import safety
        enter_context(self, patch.object(safety, "_EXPLICIT_PARTS", re.compile(r"\b(?:cups?|genitals?)\b")))
        self.assertEqual([safety.names_genitals(text) for text in ("his cup", "her genitals", "a book")],
                         [True, False, False])
        offered = {entry["id"]: entry for entry in placements.PLACEMENTS}
        self.assertEqual(offered["astride-upright"]["views"], ("behind-low", "behind"))
        self.assertEqual(offered["astride-facing-away"]["views"], ("front-low",))
        self.assertNotIn("held-up-against-a-wall", offered, "drawn as an embrace or apart from every side")
        self.assertTrue(placements.OWN_HEIGHT <= set(placements.VIEWS))
        scene = {"krea": {"meetings": ["the guest entering the reader from below"]}}
        middle = "A phone photo from behind. The reader sits. The guest's cup is inside the reader."
        first = "A phone photo from behind of the reader astride the guest, his cup deep inside her, clearly visible."
        self.assertIn("first sentence leaves out the act", krea.opening_problem(middle, scene, self.pair))
        self.assertIsNone(krea.opening_problem(first, scene, self.pair))
        self.assertIsNotNone(krea.opening_problem("A photo of her genitals. The reader sits.", scene, self.pair),
                             "the general word names nothing")
        pressed = {"krea": {"meetings": ["the reader pressed front to front against the guest"]}}
        self.assertIsNone(krea.opening_problem(middle, pressed, self.pair), "no genitals in the act")
        self.assertIsNone(krea.opening_problem(middle, {"krea": {}}, self.brief), "nobody placed")
        # An opening that says the act is kept as it is; one that still leaves it out gets the clear-view sentence.
        self.assertEqual(krea.krea_finish(first, scene), first)
        self.assertIn("joined in clear view", krea.krea_finish(middle, scene))
        # The writer is asked once more with the problem named, and the answer with the act first is kept.
        backend, calls = MockBackend(), []
        answers = iter([middle, first])
        def generate(instruction):
            calls.append(instruction)
            return next(answers)
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        enter_context(self, patch.object(prompts, "create_backend", return_value=backend))
        enter_context(self, patch.object(prompts, "normalize_workflow_output", side_effect=lambda text, *_a, **_k: text))
        # The instruction is the problem it carries, so each call shows what the writer was told.
        target = krea2.KREA2.__class__(**{**krea2.KREA2.__dict__, "instruction": lambda *args: args[3]})
        request = GoatedPrompterRequest(idea="reader", planning_mode="Direct")
        enter_context(self, patch.object(prompts.GenerationRecovery, "generate",
                                         lambda recovery, session, problem, checkpoint: backend.generate(problem)))
        written = prompts.write_target_prompts(target, {"backend": "mock"}, request, self.pair, [{**scene, "slot": 1}],
                                               progress=lambda _message: None)
        self.assertEqual(len(calls), 2)
        self.assertIsNone(calls[0])
        self.assertIn("first sentence leaves out the act", calls[1])
        self.assertEqual(written[0]["prompt"], first)

    def test_every_pair_is_placed_from_one_set_where_the_body_receiving_the_act_is_proven(self):
        # One set of placements for every pair: gender only fills the words (role nouns, pronouns), the cameras proven
        # for whoever receives the act are used, and a placement is offered only where renders proved the body that
        # receives its act. Code holds no explicit words: the writer names every part (rules.KREA_ROLES), and a man
        # entered gets one line more (rules.KREA_MAN_ENTERED).
        from pathlib import Path
        from goated_prompter.features.dataset import safety
        from goated_prompter.targets.krea2 import rules as krea_rules
        for entry in placements.PLACEMENTS:
            if entry["people"] != 2:
                continue
            self.assertTrue(set(entry["entered"]) <= {"female", "male"}, entry["id"])
            if any("entering" in entry[letter] or "mouth" in entry[letter] for letter in "AB"):
                self.assertEqual(set(entry["roles"]), {"A", "B"}, entry["id"])
            for camera in entry.get("cameras", ()):
                self.assertIn(camera.get("pov", "A"), ("A", "B"), entry["id"])
                self.assertTrue(set(camera["entered"]) <= set(entry["entered"]), entry["id"])
            for sexes in ({"A": "male", "B": "male"}, {"A": "female", "B": "male"}, {"A": "male", "B": "female"}):
                texts = [entry["A"], entry["B"], *entry.get("roles", {}).values(),
                         *(camera["camera"] for camera in entry.get("cameras", ()))]
                self.assertFalse(any("{" in placements.worded(text, "A", sexes, entry.get("roles")) for text in texts))
        root = Path(krea.__file__).resolve().parents[1]
        for path in root.rglob("*.py"):  # every target file, no exception
            self.assertFalse(safety.names_genitals(path.read_text(encoding="utf-8")), str(path))
        brief = understanding.apply_rules(
            {**self.value, "characters": [person("man", gender="male"), person("other man", gender="male")],
             "acts": [{"who": ["other man"], "act": "reading to a man", "to": ["man"]}]},
            {**self.data, "subject": "A man reading to another man", "nsfw": True})
        brief = {**brief, "characters": [person("man", gender="male"), person("other man", gender="male")]}
        answer = {"placements": [{"id": "all-fours-kneeling-behind", "A": "man", "B": "other man", "position": "x"},
                                 {"id": "kneeling-close-before-standing", "A": "man", "B": "other man",
                                  "position": "y"}]}
        backend, calls = MockBackend(), []
        def generate(instruction):
            calls.append(instruction)
            return json.dumps(answer)
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        with backend.generation_session() as session:
            dealt = krea.krea_scenes(session, brief, {}, 8, random.Random(2), progress=lambda _message: None)
        listed = {item["id"] for item in json.loads(calls[0].user_message)["placements"]}
        self.assertEqual(listed, {entry["id"] for entry in placements.PLACEMENTS
                                  if entry["people"] == 2 and "male" in entry["entered"]},
                         "two men are offered only the placements proven with a man receiving the act")
        by_id = {entry["id"]: entry for entry in placements.PLACEMENTS}
        for scene in dealt.values():
            image = scene["krea"]
            self.assertTrue(all(re.search(r"\bman\b", person.get("role", "")) for person in image["people"].values()))
            setup = by_id["all-fours-kneeling-behind" if "on all fours" in str(image["people"])
                          else "kneeling-close-before-standing"]
            # A man receives the act: the cameras proven for him, never the sides proven with a woman.
            proven = [placements.worded(camera["camera"], "A", {"A": "male", "B": "male"}, setup["roles"])
                      for camera in setup["cameras"]]
            self.assertTrue(any(camera in image["camera"] for camera in proven), image["camera"])
            mouth = any("mouth" in meeting for meeting in image["meetings"])
            self.assertEqual("depth" in image, mouth, "how deep only where a mouth is in the act")
            self.assertEqual(image.get("man entered", False), not mouth)
            # The man entered carries where his own genitals are; nobody else does.
            self.assertEqual({label for label, person in image["people"].items() if person.get("own")},
                             set() if mouth else {"man"}, image["people"])
            if image["framing"] == choices.FIRST_PERSON:
                self.assertTrue(image["camera"].startswith("a first-person point of view, "))
            sent = krea.krea_instruction(brief, scene, "gemma")
            self.assertIn(krea_rules.KREA_ROLES, sent.system_message)
            self.assertEqual(krea_rules.KREA_MAN_ENTERED in sent.system_message, not mouth)
            meetings = json.loads(sent.user_message)["image"]["meetings"]
            roles = [person["role"] for person in image["people"].values()]
            self.assertTrue(all(meeting.startswith(tuple(roles)) for meeting in meetings), meetings)
            self.assertFalse(any("backside" in meeting or "genitals" in meeting for meeting in meetings), meetings)
        # A body part left in a neutral stand-in word is written again, unless the request uses that word itself.
        scene = next(iter(dealt.values()))
        self.assertIn("general word", krea.stand_in_problem("A photo of his backside.", scene, brief))
        asked = {**brief, "input": {**brief["input"], "request": "a man and his backside"}}
        self.assertIsNone(krea.stand_in_problem("A photo of his backside.", asked, asked))
        # The same placement for a woman and a man: the same words with her pronouns and noun, the sides proven with a
        # woman receiving, the same rule without the line for a man entered.
        woman = understanding.apply_rules(
            {**self.value, "characters": [person("woman", gender="female"), person("man", gender="male")],
             "acts": [{"who": ["man"], "act": "reading to a woman", "to": ["woman"]}]},
            {**self.data, "subject": "A man reading to a woman", "nsfw": True})
        calls.clear()
        answer["placements"] = [{"id": "all-fours-kneeling-behind", "A": "woman", "B": "man", "position": "x"}]
        with backend.generation_session() as session:
            mixed = krea.krea_scenes(session, woman, {}, 2, random.Random(2), progress=lambda _message: None)
        listed = {item["id"] for item in json.loads(calls[0].user_message)["placements"]}
        self.assertIn("prone-side-perpendicular", listed, "a man may receive it: the pick casts who")
        image = mixed[1]["krea"]
        self.assertEqual({label: person.get("role") for label, person in image["people"].items()},
                         {"woman": "the woman on all fours", "man": "the man behind"})
        self.assertNotIn("man entered", image)
        if image["framing"] != choices.FIRST_PERSON:
            self.assertTrue(image["camera"].endswith(tuple(placements.VIEWS.values())), image["camera"])
        sent = krea.krea_instruction(woman, mixed[1], "gemma").system_message
        self.assertIn(krea_rules.KREA_ROLES, sent)
        self.assertNotIn(krea_rules.KREA_MAN_ENTERED, sent)
        self.assertIn("by mouth", pick.NAMED_WAYS)
        # A woman never receives in a placement proven only with a man receiving: dropped as cast.
        calls.clear()
        answer["placements"] = [{"id": "prone-side-perpendicular", "A": "woman", "B": "man", "position": "x"},
                                {"id": "all-fours-kneeling-behind", "A": "woman", "B": "man", "position": "y"}]
        with backend.generation_session() as session:
            cast = krea.krea_scenes(session, woman, {}, 4, random.Random(2), progress=lambda _message: None)
        self.assertTrue(all("on all fours" in scene["krea"]["people"]["woman"]["role"] for scene in cast.values()))
        # Each person's role is where their character trigger goes (prompts.place_triggers).
        scene = next(iter(dealt.values()))
        self.assertEqual(krea.krea_names(scene), {label: [person["role"]] for label, person
                                                  in scene["krea"]["people"].items() if person.get("role")})
        self.assertTrue(krea.krea_names(scene))
        self.assertEqual(krea.krea_names(mixed[1]), {"woman": ["the woman on all fours"], "man": ["the man behind"]})
        # People named by role where one enters the other: an opening that says the act but not that it is clearly
        # visible is written again; without roles it is unchanged. Neutral words stand in for the anatomy.
        enter_context(self, patch.object(safety, "_EXPLICIT_PARTS", re.compile(r"\bcups?\b")))
        roles = {"reader": {"role": "the man on all fours"}, "guest": {"role": "the man behind"}}
        entered = {"krea": {"people": roles, "meetings": ["the guest entering the reader from behind"]}}
        hidden = "A photo from the side of the man behind and the man on all fours, his cup deep inside him."
        self.assertIn("clearly visible", krea.opening_problem(hidden, entered, brief))
        self.assertIsNone(krea.opening_problem(hidden.replace("him.", "him, clearly visible."), entered, brief))
        self.assertIsNone(krea.opening_problem(hidden, {"krea": {"meetings": entered["krea"]["meetings"]}}, brief))

    def test_a_way_the_idea_names_keeps_only_its_placements_and_asks_for_more_of_them(self):
        # A live pick for an idea that named one way of the act chose six of ten placements of other ways.
        first = [{"id": "astride-upright", "A": "guest", "B": "reader"},
                 {"id": "all-fours-kneeling-behind", "A": "reader", "B": "guest"},
                 {"id": "lying-back-kneeling-between", "A": "reader", "B": "guest"}]
        more = [{"id": "astride-facing-away", "A": "guest", "B": "reader"},
                {"id": "lap-face-to-face", "A": "guest", "B": "reader"},
                {"id": "all-fours-kneeling-behind", "A": "reader", "B": "guest"}]  # not of the way: never offered
        backend, calls = MockBackend(), []
        answers = iter([json.dumps({"named": "the one entered on top", "placements": first}),
                        json.dumps({"placements": more})])
        def generate(instruction):
            calls.append(instruction)
            return next(answers)
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        with backend.generation_session() as session:
            found, _ = pick.pick_placements(session, self.adult_pair(), ["reader", "guest"], 6,
                                            progress=lambda _message: None)
        self.assertEqual([entry["id"] for entry, _ in found], ["astride-upright", "astride-facing-away",
                                                                "lap-face-to-face"])
        self.assertTrue(all("below" in pick.ways(entry) for entry, _ in found))
        self.assertIn("the way the idea names", calls[1].system_message)
        self.assertNotIn("named", calls[1].json_schema["properties"])
        # A way the idea's words name plainly is read by code, whatever the answer says.
        self.assertEqual([pick.said_way(text) for text in ("a reader riding a guest", "reading from behind",
                                                          "reading face to face", "a reader reading")],
                         ["the one entered on top", "from behind", "face to face", None])
        # So is a posture: only placements with someone in it fit, with the way when one is named too.
        self.assertEqual([entry["id"] for entry in placements.PLACEMENTS if entry["people"] == 2
                          and pick.named_way({}, "a reader bent over, read from behind")(entry)],
                         ["bent-forward-standing-behind"])
        self.assertTrue(all("lies on the back" in entry["A"] + entry["B"] for entry in placements.PLACEMENTS
                            if entry["people"] == 2 and pick.named_way({}, "a reader on her back")(entry)))
        self.assertIsNone(pick.named_way({"named": "none"}, "a reader reading"))
        # A named way never gets the other sides asked for.
        answers = iter([json.dumps({"named": "from behind", "placements": [
            {"id": key, "A": "reader", "B": "guest"} for key in ("all-fours-kneeling-behind", "against-the-wall-behind",
                                                               "lying-on-sides-one-behind")]})])
        calls.clear()
        with backend.generation_session() as session:
            found, _ = pick.pick_placements(session, self.adult_pair(), ["reader", "guest"], 6,
                                            progress=lambda _message: None)
        self.assertEqual((len(calls), len(found)), (1, 3))

    def test_only_placements_that_show_the_act_the_idea_asks_for_are_offered(self):
        # A live pick for an idea that asked only for entering chose placements by mouth for three images in ten.
        # Neutral words stand in for the request's own words for each kind of act.
        from goated_prompter.features.dataset import safety
        enter_context(self, patch.object(safety, "ORAL_REQUEST", re.compile(r"\bwhisper\w*")))
        enter_context(self, patch.object(safety, "ENTERING_REQUEST", re.compile(r"\bread\w* aloud\b")))
        self.assertEqual([safety.asked_acts(text) for text in (
            "a reader reading aloud to a guest", "a reader whispering", "reading aloud, then whispering",
            "reading aloud, no whispering", "a reader resting")],
            [{"entering"}, {"by mouth"}, {"entering", "by mouth"}, {"entering"}, set()])
        two = [entry for entry in placements.PLACEMENTS if entry["people"] == 2]
        self.assertEqual({act for entry in two for act in pick.placement_acts(entry)}, {"entering", "by mouth"})
        self.assertEqual(pick.placement_acts(next(entry for entry in two if entry["id"] == "standing-face-to-face")),
                         set(), "bodies pressed together are neither")
        backend, calls = MockBackend(), []
        answer = {"placements": [{"id": "all-fours-kneeling-behind", "A": "reader", "B": "guest"}]}
        def generate(instruction):
            calls.append(instruction)
            return json.dumps(answer)
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        def offered(request, rules=(), acts=()):
            brief = self.adult_pair()
            brief = {**brief, "input": {**brief["input"], "request": request, "rules": list(rules)},
                     **({"acts": [{"who": ["guest"], "act": act, "to": ["reader"]} for act in acts]} if acts else {})}
            calls.clear()
            with backend.generation_session() as session:
                pick.pick_placements(session, brief, ["reader", "guest"], 6, progress=lambda _message: None)
            listed = {item["id"] for item in json.loads(calls[0].user_message)["placements"]}
            return [pick.placement_acts(entry) for entry in two if entry["id"] in listed]
        entering = offered("a guest reading aloud to a reader")
        self.assertTrue(entering and all("entering" in acts for acts in entering), "no placement by mouth alone")
        self.assertTrue(all("by mouth" in acts for acts in offered("a guest whispering to a reader")))
        self.assertEqual(len(offered("a guest with a reader")), len(two), "an idea that asks for no act: all")
        self.assertTrue(all("entering" in acts for acts in offered("a guest with a reader", acts=["reads aloud"])),
                        "Understanding's acts when the idea's own words ask for none")
        self.assertEqual(len(offered("a guest reading aloud to a reader", rules=["no whispering"])), len(entering))
        both = offered("a guest with a reader", rules=["random between reading aloud, whispering"])
        self.assertTrue({"entering"} in both and {"by mouth"} in both, "every option of the rules")
        # A placement chosen for an option of the rules shows that option's act.
        aloud, mouth = (next(entry["id"] for entry in two if pick.placement_acts(entry) == {act})
                        for act in ("entering", "by mouth"))
        chosen = {"placements": [{"id": aloud, "A": "reader", "B": "guest", "choice": "whispering"},
                                 {"id": mouth, "A": "reader", "B": "guest", "choice": "whispering"},
                                 {"id": aloud, "A": "reader", "B": "guest", "choice": "resting"}]}
        found = pick.chosen_placements(chosen, two, ["reader", "guest"], ["reading aloud", "whispering", "resting"])
        self.assertEqual([(entry["id"], entry["choice"]) for entry, _ in found],
                         [(mouth, "whispering"), (aloud, "resting")])

    def test_a_pick_from_one_side_only_is_asked_once_more_for_the_acts_other_sides(self):
        # A live pick chose ten placements for one man entered by another, every one from behind.
        behind = [{"id": key, "A": "reader", "B": "guest"} for key in (
            "all-fours-kneeling-behind", "against-the-wall-behind", "lying-on-sides-one-behind")]
        others = [{"id": "astride-upright", "A": "guest", "B": "reader"},
                  {"id": "lying-back-kneeling-between", "A": "guest", "B": "reader"},  # roles swapped by the pick
                  {"id": "all-fours-kneeling-behind", "A": "reader", "B": "guest"}]  # not offered again: dropped
        backend, calls = MockBackend(), []
        answers = iter([json.dumps({"placements": behind}), json.dumps({"placements": others})])
        def generate(instruction):
            calls.append(instruction)
            return next(answers)
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        brief = self.adult_pair()
        with backend.generation_session() as session:
            found, _ = pick.pick_placements(session, brief, ["reader", "guest"], 6, progress=lambda _message: None)
        self.assertEqual(len(calls), 2)
        self.assertIn("another side than behind", calls[1].system_message)
        listed = {item["id"] for item in json.loads(calls[1].user_message)["placements"]}
        self.assertFalse(any("behind" in pick.ways(entry) for entry in placements.PLACEMENTS if entry["id"] in listed))
        self.assertEqual(calls[1].json_schema["properties"]["placements"]["minItems"], 0, "the idea may rule all out")
        self.assertEqual([entry["id"] for entry, _ in found],
                         [*(item["id"] for item in behind), "astride-upright", "lying-back-kneeling-between"])
        # The one every first placement has entered stays the one entered: a live second choice swapped them.
        self.assertEqual({pick.entered(entry, cast) for entry, cast in found}, {frozenset({"reader"})})
        offered = [entry for entry in placements.PLACEMENTS if entry["people"] == 2]
        by_id = {entry["id"]: entry for entry in offered}
        self.assertIsNone(pick.one_side([(by_id["kneeling-close-before-standing"], {}),
                                         (by_id["sitting-edge-kneeling-between"], {})], offered), "no side to spread")
        # A second answer that is unusable or empty keeps the first one.
        answers = iter([json.dumps({"placements": behind}), "not json"])
        with backend.generation_session() as session:
            found, _ = pick.pick_placements(session, brief, ["reader", "guest"], 6, progress=lambda _message: None)
        self.assertEqual([entry["id"] for entry, _ in found], [item["id"] for item in behind])

    def test_without_a_usable_pick_an_adult_pair_keeps_the_dealt_pose(self):
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", return_value="not json"))
        with backend.generation_session() as session:
            dealt = krea.krea_scenes(session, self.adult_pair(), {}, 2, random.Random(4), progress=lambda _message: None)
        self.assertTrue(all("pose" in scene["krea"] and "placement" not in scene["krea"] for scene in dealt.values()))
        instruction = krea.krea_instruction(self.adult_pair(), dealt[1], "gemma")
        self.assertIn("the pose is theirs", instruction.system_message)


if __name__ == "__main__":
    unittest.main()
