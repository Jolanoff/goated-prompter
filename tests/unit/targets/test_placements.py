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
        self.assertEqual(instruction.json_schema["required"], ["named", "genders", "placements"],
                         "the named way and the genders are decided before the placements")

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
        deal = lambda key, cast, genders=None: dealing.deal_placements([(by_id[key], cast)], 1, random.Random(0),
                                                                       genders)[1]
        cast = {"A": "reader", "B": "guest"}
        self.assertEqual(deal("astride-upright", cast)["meetings"], ["reader entering guest from below"],
                         "the one beneath acts")
        # One form for every gender: said as a whole act ("B entering A's mouth", "entering A's backside") meetings
        # were copied word for word, and the renders showed a kiss and no act; the writer names each part.
        for genders in ({}, {"reader": "male"}, {"reader": "male", "guest": "male"}, {"reader": "female"}):
            self.assertEqual(deal("kneeling-close-before-standing", cast, genders)["meetings"],
                             ["guest's mouth between reader's legs"], genders)
            self.assertEqual(deal("lying-back-kneeling-between", cast, genders)["meetings"],
                             ["guest entering reader from the front"], genders)
            self.assertEqual(deal("all-fours-kneeling-behind", cast, genders)["meetings"],
                             ["guest entering reader from behind"], genders)
        # A man's genitals are held, not reached between his legs: that came back as a hand resting on him.
        trio = {"A": "reader", "B": "guest", "C": "host"}
        self.assertEqual(deal("kneeling-between-two-standing", trio, {"guest": "male", "host": "male"})["meetings"],
                         ["reader's mouth between guest's legs", "reader's hand wrapped around host's genitals"])

    def test_gender_only_fills_the_words_of_a_placement(self):
        by_id = {entry["id"]: entry for entry in placements.PLACEMENTS}
        deal = lambda key, genders: dealing.deal_placements([(by_id[key], {"A": "reader", "B": "guest"})], 1,
                                                            random.Random(0), genders)[1]
        her = deal("all-fours-kneeling-behind", {"reader": "female", "guest": "male"})
        him = deal("all-fours-kneeling-behind", {"reader": "male", "guest": "male"})
        self.assertEqual(her["roles"], {"reader": "the woman on all fours", "guest": "the man behind"})
        self.assertEqual(him["roles"], {"reader": "the man on all fours", "guest": "the man behind"})
        self.assertEqual((her["people"], her["meetings"]), (him["people"], him["meetings"]))
        self.assertEqual(him["entered"], ["reader"])
        # Where an entered man's own genitals are is dealt for him only (left to the writer, a man sitting up had none
        # in the render).
        self.assertEqual(him["own"], {"reader": "hard, hanging down between his thighs, below where their bodies join"})
        self.assertEqual(her["own"], {})
        self.assertTrue(all(set(entry.get("own", {})) <= placements.receivers(entry) for entry in placements.PLACEMENTS))
        self.assertTrue(all(entry.get("own") for entry in placements.PLACEMENTS
                            if "male" in entry.get("entered", ()) and pick.entered(entry, {"A": "A", "B": "B"})))
        # The cameras proven with a man receiving are his; she is seen from the sides proven with a woman.
        self.assertEqual(her["cameras"], [])
        self.assertTrue(him["cameras"])
        pov = next(camera for camera in him["cameras"] if camera.get("pov"))
        self.assertEqual((pov["camera"], pov["pov"]), ("looking down from the man behind", "guest"))
        self.assertIn("over his shoulder", pov["people"]["reader"])
        lap = deal("lap-facing-the-camera", {"reader": "male", "guest": "female"})
        self.assertIn("hands on her own knees", lap["people"]["guest"])
        self.assertEqual(lap["roles"], {"guest": "the woman in front", "reader": "the man behind"})
        # Proven only with a woman receiving, or only with a man.
        woman, man = {"A": "reader", "B": "guest"}, {"A": "guest", "B": "reader"}
        genders = {"reader": "female", "guest": "male"}
        self.assertTrue(placements.fits(by_id["lying-back-kneeling-between"], woman, genders))
        self.assertFalse(placements.fits(by_id["lying-back-kneeling-between"], man, genders))
        self.assertTrue(placements.fits(by_id["prone-side-perpendicular"], man, genders))
        self.assertFalse(placements.fits(by_id["prone-side-perpendicular"], woman, genders))
        self.assertTrue(placements.fits(by_id["lying-back-kneeling-between"], man, {}), "genders not known yet")
        self.assertFalse(placements.could_fit(by_id["lying-back-kneeling-between"], ["reader", "guest"],
                                              {"reader": "male", "guest": "male"}))

    def test_a_dealt_placement_says_whose_body_below_the_waist_and_whose_mouth_the_act_uses(self):
        # A live set kept "underwear on" on someone being entered and gave a busy mouth a grin.
        by_id = {entry["id"]: entry for entry in placements.PLACEMENTS}
        deal = lambda key, cast: dealing.deal_placements([(by_id[key], cast)], 1, random.Random(0))[1]
        pair, trio = {"A": "reader", "B": "guest"}, {"A": "reader", "B": "guest", "C": "host"}
        self.assertEqual({key: (deal(key, pair)["bare"], deal(key, pair)["mouths"]) for key in (
            "kneeling-close-before-standing", "astride-upright", "all-fours-kneeling-behind")},
                         {"kneeling-close-before-standing": (["reader"], ["guest"]),
                          "astride-upright": (["guest", "reader"], []),
                          "all-fours-kneeling-behind": (["guest", "reader"], [])})
        knees = deal("sitting-two-kneeling-at-the-knees", trio)
        self.assertEqual((knees["bare"], knees["mouths"]), (["reader"], ["guest"]), "a hand uses no body of its owner's")

    def test_seated_and_held_ideas_have_several_placements_to_spread_over(self):
        # A live chair set of three found three seated placements, every one an act of the mouth, and repeated them.
        seated = lambda size: [entry for entry in placements.PLACEMENTS
                               if entry["people"] == size and "chair" in entry["A"]]
        self.assertGreaterEqual(len(seated(3)), 6)
        self.assertGreaterEqual(len(seated(2)), 4)
        kinds = {tuple(sorted(dealing.deal_placements([(entry, {"A": "a", "B": "b", "C": "c"})], 1, random.Random(0))[1]
                              ["mouths"])) for entry in seated(3)}
        self.assertIn((), kinds, "a seated placement whose act uses no mouth")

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
