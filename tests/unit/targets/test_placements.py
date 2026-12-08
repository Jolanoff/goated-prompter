"""Whole-body placements shared by every target (goated_prompter/targets/shared/): the catalog, the pick request
and how placements are dealt; scripted, no model."""

import random
import re
import unittest

from goated_prompter.features.dataset import understanding
from goated_prompter.features.dataset.draft import default_dataset_draft
from goated_prompter.features.dataset.safety import adult_text, explicit_text
from goated_prompter.targets.shared import deal as dealing, pick, placements


def person(label, **fields):
    return {"label": label, "kind": "human", "gender": "", "custom": "", "pronoun": "", "count": 1, **fields}


class PlacementTests(unittest.TestCase):
    def setUp(self):
        self.data = {**default_dataset_draft(), "subject": "A reader reading a book", "amount": 6, "seed": 41,
                     "seed_mode": "fixed", "target": "Krea 2"}
        self.value = {"path": "character", "summary": "A reader reading a book", "fixed": "", "randomized": "",
                      "must": [], "avoid": [], "characters": [person("reader")],
                      "acts": [{"who": ["reader"], "act": "reading a book", "to": []}]}

    def test_unstated_genders_follow_the_body_parts_the_idea_names(self):
        brief = understanding.apply_rules({**self.value, "characters": [person("reader", gender="male"),
                                                                        person("guest")]},
                                          {**self.data, "subject": "A reader reading to a guest", "nsfw": True})
        offered = [entry for entry in placements.PLACEMENTS if entry["people"] == 2]
        instruction = pick.placement_instruction(brief, ["reader", "guest"], offered, 4)
        self.assertIn("Every body part the idea names belongs to someone", instruction.system_message)
        self.assertEqual(instruction.json_schema["required"][0], "genders", "decided before the placements")

    def test_every_placement_is_complete_and_worded_neutrally(self):
        ids = [entry["id"] for entry in placements.PLACEMENTS]
        self.assertEqual(len(ids), len(set(ids)))
        for entry in placements.PLACEMENTS:
            letters = placements.LETTERS[:entry["people"]]
            self.assertIn(entry["people"], (2, 3, 4))
            self.assertTrue(entry["views"] and set(entry["views"]) <= set(placements.VIEWS), entry["id"])
            texts = [entry["name"], *(entry[letter] for letter in letters)]
            self.assertFalse(any(explicit_text(text) or adult_text(text) for text in texts), entry["id"])
            names = lambda text: set(re.findall(r"\b([A-D])\b", text))
            for letter in letters:  # each person is placed against another: their text names one, or one names them
                self.assertTrue(names(entry[letter]) - {letter} or any(letter in names(entry[other])
                                                                       for other in letters if other != letter),
                                f"{entry['id']}: {letter}")
                self.assertLessEqual(names(entry[letter]), set(letters), f"{entry['id']}: {letter}")
            self.assertNotIn(placements.LETTERS[entry["people"]] if entry["people"] < 4 else "E", " ".join(texts).split())
        for size in (2, 3, 4):
            self.assertGreaterEqual(sum(entry["people"] == size for entry in placements.PLACEMENTS), 6)

    def test_every_placement_has_a_meeting_and_positions_without_one(self):
        for entry in placements.PLACEMENTS:
            cast = {letter: f"person {index}" for index, letter in enumerate(placements.LETTERS[:entry["people"]], 1)}
            dealt = dealing.deal_placements([(entry, cast)], 1, random.Random(0))[1]
            self.assertTrue(dealt["meetings"], entry["id"])
            self.assertTrue(all(text.startswith(tuple(cast.values())) for text in dealt["meetings"]), dealt["meetings"])
            for text in dealt["people"].values():
                self.assertNotRegex(text, r"\b(?:groin|buttocks|mouth)\b|\s[,;]|^[,;]", entry["id"])

    def test_a_meeting_says_what_a_man_does_and_who_acts_from_below(self):
        by_id = {entry["id"]: entry for entry in placements.PLACEMENTS}
        deal = lambda key, cast, men=frozenset(): dealing.deal_placements([(by_id[key], cast)], 1, random.Random(0), men)[1]
        cast = {"A": "reader", "B": "guest"}
        self.assertEqual(deal("kneeling-close-before-standing", cast)["meetings"], ["guest's mouth between reader's legs"])
        self.assertEqual(deal("kneeling-close-before-standing", cast, {"reader"})["meetings"],
                         ["reader entering guest's mouth"])
        self.assertEqual(deal("astride-upright", cast)["meetings"], ["reader entering guest from below"],
                         "the one beneath acts")
        trio = {"A": "reader", "B": "guest", "C": "host"}
        self.assertEqual(deal("kneeling-between-two-standing", trio, {"guest", "host"})["meetings"],
                         ["guest entering reader's mouth", "reader holding host in one hand"])

    def test_an_answer_keeps_offered_placements_each_once_with_every_person_given_a_letter(self):
        offered = [entry for entry in placements.PLACEMENTS if entry["people"] == 2]
        first, second = offered[0]["id"], offered[1]["id"]
        value = {"placements": [{"id": first, "A": "guest", "B": "reader"}, {"id": first, "A": "reader", "B": "guest"},
                                {"id": "unknown", "A": "reader", "B": "guest"}, {"id": second, "A": "reader", "B": "reader"}]}
        found = pick.chosen_placements(value, offered, ["reader", "guest"])
        self.assertEqual([(entry["id"], cast) for entry, cast in found], [(first, {"A": "guest", "B": "reader"})])
        with self.assertRaises(ValueError):
            pick.chosen_placements({"placements": []}, offered, ["reader", "guest"])

    def test_placements_are_dealt_each_once_and_mirrored_on_every_second_image(self):
        offered = [entry for entry in placements.PLACEMENTS if entry["people"] == 2][:2]
        found = [(entry, {"A": "reader", "B": "guest"}) for entry in offered]
        dealt = dealing.deal_placements(found, 4, random.Random(2))
        self.assertEqual({dealt[1]["id"], dealt[2]["id"]}, {entry["id"] for entry in offered})
        self.assertEqual(dealt[1]["id"], dealt[3]["id"])
        self.assertRegex(" ".join(dealt[1]["people"].values()), r"\b(left|right)\b")
        self.assertEqual(dealt[3]["people"], {label: dealing._mirrored(text) for label, text in dealt[1]["people"].items()},
                         "a placement that comes round again is seen from the other side")
        self.assertTrue(all("A's" not in text and "B's" not in text for slot in dealt.values()
                            for text in slot["people"].values()), "the letters become the people")


if __name__ == "__main__":
    unittest.main()
