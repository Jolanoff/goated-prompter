"""Krea 2 sets: shots dealt by code, each final prompt written straight from the idea; scripted, no model."""

import json
import random
import re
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
        dealt = krea.krea_scenes(None, self.brief, {}, 6, random.Random(3))
        self.assertEqual(sorted(dealt), [1, 2, 3, 4, 5, 6])
        self.assertEqual(len({scene["krea"]["pose"] for scene in dealt.values()}), 6, "each pose once before any repeats")
        for options in (krea.CAPTURES, krea.CAPTURES.values(), krea.HEIGHTS, krea.SIDES, krea.DISTANCES, krea.POSES,
                        krea.LIGHTS, krea.EXPRESSIONS, krea.FRAMINGS, krea.BUILDS, krea.SAFE_CLOTHING,
                        krea.ADULT_CLOTHING, krea.COLOURS, krea.SKIN_DETAILS, krea.BACKGROUNDS, (krea.CAMERA_PERSON,)):
            self.assertFalse(any(explicit_text(text) or adult_text(text) for text in options))
        first = dealt[1]
        self.assertEqual(first["krea"]["finish"], krea.CAPTURES[first["krea"]["capture"]], "each photo its own finish")
        self.assertIn(first["krea"]["skin detail"], krea.SKIN_DETAILS)
        self.assertGreater(len({scene["krea"]["finish"] for scene in dealt.values()}), 1, "no one ending for the set")
        self.assertEqual(set(first["subjects"]["reader"]), {"build", "detail"}, "no look dealt here: build and age")
        self.assertTrue(first["krea"]["clothing"].startswith(krea.SAFE_CLOTHING), "a safe set is dressed")
        self.assertNotIn("framing", first["krea"], "one person has no partners to frame")

    def test_an_adult_set_never_takes_place_where_children_belong(self):
        from goated_prompter.features.dataset.v2.safety import child_place
        self.assertEqual([child_place(text) for text in ("a school restroom", "an empty classroom", "a playground",
                                                         "a hotel bathroom", "a soccer field", "an office")],
                         [True, True, True, False, False, False])

    def test_dealt_choices_that_cannot_go_together_are_never_dealt_together(self):
        adult = {**self.brief, "path": "nsfw_character",
                 "characters": [{**self.brief["characters"][0], "gender": "male"}]}
        dealt = krea.krea_scenes(None, adult, {}, 60, random.Random(7))
        for scene in dealt.values():
            image = scene["krea"]
            if image["pose"] in krea.BACK_RESTING:
                self.assertNotIn("behind", image["camera"], "a back resting on something is seen from the front")
            fixed = krea.CAPTURE_FIXES.get(image["capture"], {})
            if "height" in fixed:
                self.assertIn(f"from {fixed['height']},", image["camera"], "a capture that fixes the height keeps it")
            if "light" in fixed:
                self.assertEqual(image["light"], fixed["light"], "a flash photo is lit by its flash")
            if image["clothing"].startswith(krea.NOTHING):
                self.assertEqual(image["clothing"], krea.NOTHING, "nothing worn has no colour")
            self.assertNotIn("stockings", image["clothing"])
        self.assertTrue(any(scene["krea"]["clothing"] == krea.NOTHING for scene in dealt.values()))

    def test_with_two_people_each_gets_their_own_choices_and_the_image_a_framing(self):
        dealt = krea.krea_scenes(None, self.pair, {}, 4, random.Random(5))
        for scene in dealt.values():
            people = scene["krea"]["people"]
            self.assertEqual(set(people), {"reader", "guest"})
            self.assertIn(scene["krea"]["framing"], krea.FRAMINGS)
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
                                          "in view": krea.CAMERA_PERSON}, "the one who meets the main person")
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
        self.assertEqual(krea.bound_people(brief, labels), {"reader"}, "the main person without a binding act")
        binding = {**brief, "acts": [{"who": ["reader"], "act": "tied the guest to a chair", "to": ["guest"]}]}
        self.assertEqual(krea.bound_people(binding, labels), {"guest"}, "the one a binding act is done to")
        self.assertEqual(krea.bound_people(self.pair, labels), set())
        by_id = {entry["id"]: entry for entry in krea.PLACEMENTS}
        answer = json.dumps({"placements": [{"id": "lap-face-to-face", "A": "reader", "B": "guest"}]})
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", return_value=answer))
        with backend.generation_session() as session:
            dealt = krea.krea_scenes(session, brief, {}, 2, random.Random(4), progress=lambda _message: None)
        for scene in dealt.values():
            self.assertEqual(scene["krea"]["people"]["reader"]["held"], krea.HELD)
            self.assertNotIn("held", scene["krea"]["people"]["guest"])
            self.assertNotRegex(scene["krea"]["placement"]["reader"], r"\bhands?\b")
            self.assertRegex(scene["krea"]["placement"]["guest"], r"\barms?\b", "only the bound person's")
        self.assertIn("hands on B's hips", by_id["lap-face-to-face"]["A"], "the placement itself is unchanged")

    def test_whoever_enters_someone_in_the_chosen_placements_is_a_man(self):
        by_id = {entry["id"]: entry for entry in krea.PLACEMENTS}
        found = [(by_id["all-fours-kneeling-behind"], {"A": "reader", "B": "guest"}),
                 (by_id["astride-upright"], {"A": "host", "B": "reader"})]
        self.assertEqual(krea.enterers(found), {"guest", "host"})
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
            self.assertEqual("age" in image["people"]["guest"], image["framing"] == krea.FACES_SEEN)
            if image["framing"] == krea.FACES_OUT:
                self.assertNotRegex(image["placement"]["guest"], r"\bface\b")
                self.assertRegex(image["placement"]["reader"], r"\bhead\b")
        self.assertTrue({krea.FACES_SEEN, krea.FACES_OUT} <= framings)

    def test_a_placed_person_is_named_with_the_gender_the_set_gives_them(self):
        brief = understanding.apply_rules({**self.value, "characters": [person("guest", count=2)]},
                                          {**self.data, "subject": "Guests reading", "nsfw": True})
        labels = [item["label"] for item in krea.krea_people(brief)]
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
        self.assertTrue(any("the man with" in text for text in image["meetings"]), image["meetings"])
        self.assertFalse(any("person" in text for text in image["meetings"]), image["meetings"])

    def test_a_dealt_look_fits_the_gender_and_partners_get_a_shorter_one(self):
        looks = {1: {"reader": "short grey hair and a full beard with brown eyes and fair skin",
                     "guest": "long red hair with green eyes and tan skin"}}
        brief = {**self.pair, "characters": [{**item, "gender": "female"} if item["label"] == "reader" else item
                                             for item in self.pair["characters"]]}
        people = krea.krea_scenes(None, brief, {"looks": looks}, 1, random.Random(2))[1]["krea"]["people"]
        self.assertEqual(people["reader"]["look"], "short grey hair with brown eyes and fair skin")
        self.assertEqual(people["guest"]["look"], "long red hair and tan skin", "a partner without eye colour")

    def test_the_things_the_idea_names_go_to_every_image(self):
        brief = {**self.brief, "kept_words": {"objects": "a lamp; a teacup"}}
        scene = krea.krea_scenes(None, brief, {}, 1, random.Random(1))[1]
        image = json.loads(krea.krea_instruction(brief, scene, "gemma").user_message)["image"]
        self.assertEqual(image["the idea's things"], "a lamp; a teacup")
        self.assertIn("the idea's things", krea.krea_instruction(brief, scene, "gemma").system_message)

    def test_a_first_person_framing_in_a_group_marks_its_camera_person(self):
        dealt = krea.krea_scenes(None, self.pair, {}, 8, random.Random(5))
        seen = [scene for scene in dealt.values() if scene["krea"]["framing"] == krea.FIRST_PERSON]
        self.assertTrue(seen)
        for scene in seen:
            self.assertEqual(scene["krea"]["people"]["guest"]["in view"], krea.CAMERA_PERSON)
            self.assertNotIn("age", scene["krea"]["people"]["guest"])
            self.assertEqual(scene["camera"], scene["krea"]["camera"])
        instruction = krea.krea_instruction(self.pair, seen[0], "gemma")
        self.assertIn("never I, me or my", instruction.system_message)

    def test_several_of_a_part_only_one_sex_has_give_the_unstated_people_that_sex(self):
        # A live pick made the partners of such an idea the other sex. Neutral words stand in for the anatomy.
        from goated_prompter.features.dataset.v2 import safety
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
        labels = [item["label"] for item in krea.krea_people(brief)]
        implied = krea.implied_genders(brief, labels)
        self.assertEqual(implied, {label: "male" for label in labels[1:]}, "never the stated person's")
        offered = [entry for entry in krea.PLACEMENTS if entry["people"] == 3]
        instruction = krea.placement_instruction(brief, labels, offered, 4, implied=implied)
        self.assertNotIn("genders", instruction.json_schema["properties"], "nothing left for the pick to decide")
        self.assertEqual([item.get("gender") for item in json.loads(instruction.user_message)["people"]],
                         ["female", "male", "male"])
        dealt = krea.krea_scenes(None, {**brief, "path": "sfw_character"}, {}, 2, random.Random(1))
        self.assertEqual([dealt[1]["krea"]["people"][label].get("gender") for label in labels[1:]], ["male", "male"])

    def test_unstated_genders_follow_the_body_parts_the_idea_names(self):
        brief = understanding.apply_rules({**self.value, "characters": [person("reader", gender="male"),
                                                                        person("guest")]},
                                          {**self.data, "subject": "A reader reading to a guest", "nsfw": True})
        offered = [entry for entry in krea.PLACEMENTS if entry["people"] == 2]
        instruction = krea.placement_instruction(brief, ["reader", "guest"], offered, 4)
        self.assertIn("Every body part the idea names belongs to someone", instruction.system_message)
        self.assertEqual(instruction.json_schema["required"][0], "genders", "decided before the placements")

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
        self.assertEqual(set(message["image"]), {"capture", "finish", "camera", "pose", "light", "expression", "place",
                                                 "background", "look", "age", "build", "skin detail", "clothing"})
        self.assertEqual(len({json.loads(call.user_message)["image"]["background"] for call in calls}), 6,
                         "each part of the place once before any repeats")
        self.assertIn('"finish"', calls[0].system_message)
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
        scene = krea.krea_scenes(None, self.brief, {}, 1, random.Random(1))[1]
        instruction = krea.krea_instruction({**self.brief, "path": "nsfw_character"}, scene, "gemma")
        self.assertIn("name the act and the bodies plainly", instruction.system_message)
        self.assertIn("idea wins", instruction.system_message)

    def test_every_placement_is_complete_and_worded_neutrally(self):
        ids = [entry["id"] for entry in krea.PLACEMENTS]
        self.assertEqual(len(ids), len(set(ids)))
        for entry in krea.PLACEMENTS:
            letters = krea.LETTERS[:entry["people"]]
            self.assertIn(entry["people"], (2, 3, 4))
            self.assertTrue(entry["views"] and set(entry["views"]) <= set(krea.VIEWS), entry["id"])
            texts = [entry["name"], *(entry[letter] for letter in letters)]
            self.assertFalse(any(explicit_text(text) or adult_text(text) for text in texts), entry["id"])
            names = lambda text: set(re.findall(r"\b([A-D])\b", text))
            for letter in letters:  # each person is placed against another: their text names one, or one names them
                self.assertTrue(names(entry[letter]) - {letter} or any(letter in names(entry[other])
                                                                       for other in letters if other != letter),
                                f"{entry['id']}: {letter}")
                self.assertLessEqual(names(entry[letter]), set(letters), f"{entry['id']}: {letter}")
            self.assertNotIn(krea.LETTERS[entry["people"]] if entry["people"] < 4 else "E", " ".join(texts).split())
        for size in (2, 3, 4):
            self.assertGreaterEqual(sum(entry["people"] == size for entry in krea.PLACEMENTS), 6)

    def test_every_placement_has_a_meeting_and_positions_without_one(self):
        for entry in krea.PLACEMENTS:
            cast = {letter: f"person {index}" for index, letter in enumerate(krea.LETTERS[:entry["people"]], 1)}
            dealt = krea.deal_placements([(entry, cast)], 1, random.Random(0))[1]
            self.assertTrue(dealt["meetings"], entry["id"])
            self.assertTrue(all(text.startswith(tuple(cast.values())) for text in dealt["meetings"]), dealt["meetings"])
            for text in dealt["people"].values():
                self.assertNotRegex(text, r"\b(?:groin|buttocks|mouth)\b|\s[,;]|^[,;]", entry["id"])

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

    def test_a_meeting_says_what_a_man_does_and_who_acts_from_below(self):
        by_id = {entry["id"]: entry for entry in krea.PLACEMENTS}
        deal = lambda key, cast, men=frozenset(): krea.deal_placements([(by_id[key], cast)], 1, random.Random(0), men)[1]
        cast = {"A": "reader", "B": "guest"}
        self.assertEqual(deal("kneeling-close-before-standing", cast)["meetings"], ["guest's mouth between reader's legs"])
        self.assertEqual(deal("kneeling-close-before-standing", cast, {"reader"})["meetings"],
                         ["reader entering guest's mouth"])
        self.assertEqual(deal("astride-upright", cast)["meetings"], ["reader entering guest from below"],
                         "the one beneath acts")
        trio = {"A": "reader", "B": "guest", "C": "host"}
        self.assertEqual(deal("kneeling-between-two-standing", trio, {"guest", "host"})["meetings"],
                         ["guest entering reader's mouth", "reader holding host in one hand"])

    def adult_pair(self):
        brief = understanding.apply_rules({**self.value, "characters": [person("reader"), person("guest")]},
                                          {**self.data, "subject": "A reader reading to a guest", "nsfw": True})
        self.assertEqual(brief["path"], "nsfw_character")
        return brief

    def test_an_answer_keeps_offered_placements_each_once_with_every_person_given_a_letter(self):
        offered = [entry for entry in krea.PLACEMENTS if entry["people"] == 2]
        first, second = offered[0]["id"], offered[1]["id"]
        value = {"placements": [{"id": first, "A": "guest", "B": "reader"}, {"id": first, "A": "reader", "B": "guest"},
                                {"id": "unknown", "A": "reader", "B": "guest"}, {"id": second, "A": "reader", "B": "reader"}]}
        found = krea.chosen_placements(value, offered, ["reader", "guest"])
        self.assertEqual([(entry["id"], cast) for entry, cast in found], [(first, {"A": "guest", "B": "reader"})])
        with self.assertRaises(ValueError):
            krea.chosen_placements({"placements": []}, offered, ["reader", "guest"])

    def test_placements_are_dealt_each_once_and_mirrored_on_every_second_image(self):
        offered = [entry for entry in krea.PLACEMENTS if entry["people"] == 2][:2]
        found = [(entry, {"A": "reader", "B": "guest"}) for entry in offered]
        dealt = krea.deal_placements(found, 4, random.Random(2))
        self.assertEqual({dealt[1]["id"], dealt[2]["id"]}, {entry["id"] for entry in offered})
        self.assertEqual(dealt[1]["id"], dealt[3]["id"])
        self.assertRegex(" ".join(dealt[1]["people"].values()), r"\b(left|right)\b")
        self.assertEqual(dealt[3]["people"], {label: krea._mirrored(text) for label, text in dealt[1]["people"].items()},
                         "a placement that comes round again is seen from the other side")
        self.assertTrue(all("A's" not in text and "B's" not in text for slot in dealt.values()
                            for text in slot["people"].values()), "the letters become the people")

    def test_an_adult_pair_is_placed_by_one_short_call_and_written_in_its_placements(self):
        without_places(self)
        without_looks(self)
        brief = self.adult_pair()
        offered = [entry for entry in krea.PLACEMENTS if entry["people"] == 2]
        answer = json.dumps({"placements": [{"id": entry["id"], "A": "guest", "B": "reader"} for entry in offered[:3]]})
        backend, calls = MockBackend(), []
        def generate(instruction):
            calls.append(instruction)
            return answer if instruction.diagnostic_stage == "dataset_v2:placements" else PARAGRAPH
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        enter_context(self, patch.object(scenes, "create_backend", return_value=backend))
        enter_context(self, patch.object(krea, "create_backend", return_value=backend))
        request = GoatedPrompterRequest(idea="reader", planning_mode="Direct")
        result = scenes.write_scenes({"backend": "mock"}, request, brief, progress=lambda _message: None)
        self.assertEqual([call.diagnostic_stage for call in calls], ["dataset_v2:placements"])
        self.assertTrue(calls[0].json_output and calls[0].json_schema)
        listed = json.loads(calls[0].user_message)["placements"]
        self.assertEqual({item["id"] for item in listed}, {entry["id"] for entry in offered}, "two-person placements")
        for scene in result["scenes"]:
            image = scene["krea"]
            self.assertNotIn("pose", image, "the placement is the main person's pose")
            self.assertEqual(set(image["placement"]), {"reader", "guest"})
            self.assertTrue(image["meetings"], "where the bodies meet, apart from the positions")
            self.assertTrue(all(label in scene["actions"] for label in ("reader", "guest")), "the record names everyone")
            if image["framing"] != krea.FIRST_PERSON:  # a first-person view is a partner's eyes
                self.assertIn(image["camera"].split(", ")[-1] if "above" not in image["camera"]
                              else "from directly above", set(krea.VIEWS.values()))
        self.assertEqual(len({scene["krea"]["placement"]["reader"] for scene in result["scenes"][:3]}), 3)
        written = krea.write_krea_prompts({"backend": "mock"}, request, brief, result["scenes"],
                                          progress=lambda _message: None)
        self.assertTrue(all(item["prompt"] == PARAGRAPH for item in written))
        self.assertIn("where their placement", calls[1].system_message)
        self.assertIn("meetings", calls[1].system_message)
        self.assertNotIn("the pose is theirs", calls[1].system_message)
        self.assertTrue(json.loads(calls[1].user_message)["image"]["meetings"])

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
