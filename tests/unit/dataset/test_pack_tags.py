"""The packs a Dataset run uses (v2/pack_tags.py) and what each image is offered of them (v2/offers.py): packs tagged in
the request, packs its words find, and an image's own RANDOM option."""

from collections import Counter
import json
import random
import unittest
from unittest.mock import patch
from tests.helpers import enter_context

from goated_prompter.backends.mock import MockBackend
from goated_prompter.contracts import GoatedPrompterRequest
from goated_prompter.features.dataset.v2 import offers, pack_tags, scenes, understanding
from goated_prompter.features.dataset.v2.draft import default_dataset_draft
from goated_prompter.features.dataset.v2.pack_tags import (ACT_TAGGED, pack_sizes, request_packs, selection_of,
                                                           tagged_packs, with_pack_tags, with_scored_packs)
from goated_prompter.features.vocabulary.catalog import selected_vocabulary, with_parts
from tests.support.dataset_scenes import composer_user

ACTIONS = "Actions & Poses"


def pack(ident, name, category, groups, people=None, **more):
    entries = [entry for own in groups.values() for entry in own]
    return {"id": ident, "name": name, "category": category, "entries": entries, "source": "built-in",
            "groups": [{"name": group, "words": [group], "entries": own} for group, own in groups.items()],
            **({"people": dict.fromkeys(entries, people)} if people else {}), **more}


CATALOG = {"problems": [], "categories": [
    {"id": name, "name": name, "instruction": f"{name} instruction", "tag_words": words}
    for name, words in ((ACTIONS, "an action"), ("Spaces", "a place"))], "packs": [
        pack("A/Dances", "Partner Dances", ACTIONS, {"waltz": [f"A turning B {n}" for n in range(6)],
                                                     "salsa": [f"A spinning B {n}" for n in range(6)]}, 2,
             words=["dancing"], description="Slow and fast dances for two adults, A and B. A leads."),
        pack("A/Cooking", "Cooking", ACTIONS, {"stove": [f"A stirring beside B {n}" for n in range(6)]}, 2),
        pack("A/Solo", "Solo Poses", ACTIONS, {"reading": ["A reading"]}, 1),
        pack("Spaces/Rooms", "Rooms", "Spaces", {"attic": ["an attic"], "porch": ["a porch", "a wide porch"]})]}


def draft(subject, packs=(), **changes):
    return {**default_dataset_draft(), "subject": subject, "vocabulary_packs": list(packs), "amount": 10, "seed": 3, **changes}


class Tags(unittest.TestCase):
    def test_a_tag_names_a_pack_or_one_of_its_groups(self):
        self.assertEqual(tagged_packs("in [rooms] with [Dances] and [Partner Dances: Waltz] and [nothing]", CATALOG),
                         [("[rooms]", ["Spaces/Rooms#"]), ("[Dances]", ["A/Dances#"]),
                          ("[Partner Dances: Waltz]", ["A/Dances#waltz"]), ("[nothing]", [])])
        with self.assertRaisesRegex(ValueError, r"No vocabulary pack or group is named \[Gardens\]"):
            with_pack_tags(draft("a reader in [Gardens] or [Rooms]"), CATALOG)

    def test_the_request_says_a_place_for_a_place_and_nothing_of_a_tagged_act(self):
        read = lambda subject: with_pack_tags(draft(subject), CATALOG)["subject"]
        self.assertEqual(read("two friends [Cooking] in [Rooms] at night"), "two friends in a place at night")
        self.assertEqual(read("two friends in coats, [Cooking] or [Partner Dances: waltz]"), "two friends in coats")
        plain = draft("two friends at home")
        self.assertIs(with_pack_tags(plain, CATALOG), plain)

    def test_a_tag_takes_the_place_of_its_categorys_picked_packs(self):
        read = request_packs(draft("two friends cooking [Partner Dances]", ["A/Cooking", "Spaces/Rooms"]), CATALOG)
        self.assertEqual(read["vocabulary_packs"], ["Spaces/Rooms", "A/Dances#"])

    def test_tags_alone_are_told_in_the_packs_own_words(self):
        self.assertEqual(with_pack_tags(draft(" [Partner Dances: waltz], [Cooking] "), CATALOG)["subject"],
                         "Images of one of these: Partner Dances: waltz (Slow and fast dances for two adults); Cooking, "
                         "each with 2 people in it.")

    def test_the_users_own_scene_ideas_use_no_vocabulary(self):
        read = request_packs(draft("two friends [Cooking] dancing a waltz", source_mode="guided"), CATALOG)
        self.assertEqual((read["subject"], read["vocabulary_packs"]), ("two friends an action dancing a waltz", []))


class Scores(unittest.TestCase):
    chosen = staticmethod(lambda subject, packs=(), **changes: with_scored_packs(draft(subject, packs, **changes), CATALOG))

    def test_the_requests_words_find_a_pack_for_every_target(self):
        for target in ("Krea 2", "Anima", "Generic"):
            with self.subTest(target=target):
                self.assertEqual(self.chosen("two friends dancing a waltz", target=target)["vocabulary_packs"], ["A/Dances"])
        self.assertEqual(self.chosen("a man in one of the rooms, on the porch")["vocabulary_packs"], ["Spaces/Rooms"])

    def test_a_request_that_names_no_pack_stays_as_it_is(self):
        for subject in ("2 men wrestling.", "two friends dancing", "two friends waltzing"):
            with self.subTest(subject=subject):
                self.assertEqual(self.chosen(subject), draft(subject))

    def test_picked_packs_of_acts_compete_and_the_others_stay(self):
        picked = ["A/Dances", "A/Cooking", "Spaces/Rooms"]
        self.assertEqual(self.chosen("friends doing a waltz", picked)["vocabulary_packs"], ["Spaces/Rooms", "A/Dances"])
        self.assertEqual(self.chosen("friends at home", picked)["vocabulary_packs"], picked)

    def test_must_lines_count_with_the_request_and_an_option_brings_its_own_pack(self):
        self.assertEqual(self.chosen("two friends", constraints="MUST: dancing a waltz")["vocabulary_packs"], ["A/Dances"])
        read = self.chosen("two friends", constraints="RANDOM: cooking | a red hat")
        self.assertEqual(selection_of(read), {"packs": ["A/Cooking"], "options": {"cooking": ["A/Cooking"]}})


class Offers(unittest.TestCase):
    def pools(self, data, people=2):
        catalog = with_parts(CATALOG, data["vocabulary_packs"])
        selection = selection_of(data)
        brief = {"characters": [{"label": f"friend {n}"} for n in range(people)], "avoid": [],
                 "input": understanding.copied_input(data)}
        packs, notes = offers.fitting(selected_vocabulary(catalog, selection), brief)
        shared = offers.shared_pool(packs, brief, selection.get("options"))
        return shared, offers.own_pools(packs, brief, selection.get("options"), random.Random(1)), notes

    @staticmethod
    def entries(groups):
        return [entry for group in groups for row in group["packs"] for entry in row["entries"]]

    def test_only_the_groups_the_request_names_are_offered(self):
        shared, own, _ = self.pools(request_packs(draft("two friends dancing a waltz"), CATALOG))
        self.assertEqual(self.entries(shared), [f"A turning B {n}" for n in range(6)])
        self.assertEqual(own, {})
        shared, _, _ = self.pools(draft("two friends at home", ["A/Dances"]))
        self.assertEqual(len(self.entries(shared)), 12, "the whole pack when the request names no group of it")

    def test_a_pose_made_for_another_number_of_people_is_never_offered(self):
        for people, names in ((2, "Solo Poses"), (3, "Partner Dances, Solo Poses"), (0, "Partner Dances, Solo Poses")):
            with self.subTest(people=people):
                shared, _, notes = self.pools(draft("friends at home", ["A/Dances", "A/Solo"]), people)
                self.assertEqual(len(self.entries(shared)), 12 if people == 2 else 0)
                self.assertIn(f"Not used: {names}.", notes[0])

    def test_a_never_line_takes_out_the_groups_and_entries_it_names(self):
        shared, _, _ = self.pools(draft("friends", ["A/Dances"], constraints="NEVER: waltzing"))
        self.assertEqual(self.entries(shared), [f"A spinning B {n}" for n in range(6)])

    def test_the_images_are_divided_evenly_over_the_tags_and_the_rest_goes_to_random_ones(self):
        data = request_packs(draft("two friends dancing a waltz [Partner Dances: waltz] [Cooking] [Dances: salsa]"), CATALOG)
        extra = set()
        shared, own, _ = self.pools(data)
        self.assertEqual((self.entries(shared), sorted(own)), ([], list(range(1, 11))))
        counts = Counter(tuple(pool[ACTIONS]) for pool in own.values())
        self.assertEqual(sorted(counts.values()), [3, 3, 4])
        self.assertTrue(all(len(pool) == 6 for pool in counts), "each tag as it is, whatever else the request says")
        catalog = with_parts(CATALOG, data["vocabulary_packs"])
        brief = {"characters": [{}, {}], "avoid": [], "input": understanding.copied_input(data)}
        packs, _ = offers.fitting(selected_vocabulary(catalog, selection_of(data)), brief)
        for seed in range(20):
            own = offers.own_pools(packs, brief, None, random.Random(seed))
            extra.add(Counter(pool[ACTIONS][0] for pool in own.values()).most_common(1)[0][0])
        self.assertEqual(len(extra), 3)

    def test_an_images_random_option_gives_it_the_pack_or_group_it_names(self):
        data = request_packs(draft("two friends dancing a waltz", constraints="RANDOM: cooking | salsa | a red hat"), CATALOG)
        ruled = pack_tags.rule_words(pack_tags.box_lines(data))[1]
        self.assertEqual(ruled, ["cooking", "salsa", "a red hat"])
        shared, own, _ = self.pools(data)
        self.assertEqual(self.entries(shared), [f"A turning B {n}" for n in range(6)], "an option's pack is not the set's")
        options = offers.brief_options({"input": understanding.copied_input(data)})
        for number, (option,) in options.items():
            with self.subTest(option=option):
                first = {"cooking": "A stirring", "salsa": "A spinning"}.get(option)
                self.assertTrue(own[number][ACTIONS][0].startswith(first) if first else number not in own)

    def test_tagged_packs_settle_on_the_number_of_people_most_of_them_have_entries_for(self):
        ids = ["A/Dances#", "A/Cooking#", "A/Solo#"]
        self.assertEqual(pack_sizes(ids, with_parts(CATALOG, ids)), (2,))
        self.assertEqual(pack_sizes(["A/Dances", "A/Solo"], CATALOG), (1, 2))
        self.assertEqual(pack_sizes([], CATALOG), ())


class Run(unittest.TestCase):
    """A whole set with a scripted model: what the scene writer and Understanding are sent."""

    def setUp(self):
        self.calls, self.pick = [], None
        self.backend = MockBackend()
        enter_context(self, patch.object(self.backend, "generate", side_effect=self.generate))
        for module in (scenes, understanding):
            enter_context(self, patch.object(module, "create_backend", return_value=self.backend))
        self.request = GoatedPrompterRequest(idea="dataset", planning_mode="Direct", director_preset="general_director")
        self.cast = [{"label": "friends", "gender": "", "custom": "", "pronoun": "", "count": 2}]

    def generate(self, instruction):
        self.calls.append(instruction)
        if instruction.diagnostic_stage == "dataset_v2:understanding":
            nobody = json.loads(instruction.user_message)["request"] == "at night"
            return json.dumps({"path": "non_character" if nobody else "character", "summary": "friends", "fixed": "friends",
                               "characters": [] if nobody else self.cast, "randomized": "", "must": ["dancing"], "avoid": []})
        if instruction.diagnostic_stage == "dataset_v2:entries":
            return json.dumps({"entries": [1, 2, 3]})
        user = composer_user(instruction.user_message)
        labels = [person["label"] for person in user["understanding"]["characters"]]
        ids = {text: ident for ident, text in user.get("action_entries", {}).items()}

        def entry(row):
            offered = row.get("suggested", {}).get(ACTIONS, [])
            chosen = self.pick(row, list(ids)) if self.pick else offered[0] if offered else None
            return {"entry_id": ids.get(chosen)} if ids else {}
        return json.dumps({"scenes": [{
            "subjects": {label: {field: f"{field}{row['image']}{label}" for field in scenes.SUBJECT_FIELDS} for label in labels},
            "position": {label: "standing" for label in labels}, "actions": " and ".join(labels) + f" act{row['image']}",
            "space": f"place{row['image']}", "camera": f"camera{row['image']}", "extras": f"extra{row['image']}", **entry(row)}
            for row in user["images"]]})

    def write(self, data):
        data = request_packs(data, CATALOG)
        brief = understanding.understand({"backend": "mock"}, self.request, data, progress=lambda _: None,
                                         sizes=pack_tags.cast_sizes(data, CATALOG and with_parts(CATALOG, data["vocabulary_packs"])))
        result = scenes.write_scenes({"backend": "mock"}, self.request, brief, progress=lambda _: None,
                                     vocabulary=selection_of(data), catalog=CATALOG)
        return brief, result, [composer_user(call.user_message) for call in self.calls
                               if call.diagnostic_stage == "dataset_v2:scenes"]

    def test_each_image_is_offered_its_own_tag_alone_without_a_shortlist(self):
        brief, result, sent = self.write(draft("[Partner Dances] [Cooking]"))
        self.assertTrue(result["complete"])
        self.assertNotIn("dataset_v2:entries", [call.diagnostic_stage for call in self.calls], "what is tagged is used as it is")
        kinds = Counter(next(iter({entry.split()[1] == "stirring" for entry in image["suggested"][ACTIONS]}))
                        for image in sent[0]["images"])
        self.assertEqual(sorted(kinds.values()), [5, 5])
        self.assertTrue(all(len({entry.split()[1] == "stirring" for entry in image["suggested"][ACTIONS]}) == 1
                            for image in sent[0]["images"]))
        self.assertEqual((brief["fixed"], brief["must"]), ("", []), "what the packs are about is not fixed in every image")
        self.assertEqual([row["id"] for row in result["vocabulary"]["selection"]["packs"]], ["A/Dances#", "A/Cooking#"])

    def test_a_scene_built_on_another_images_entry_is_asked_again(self):
        first = []

        def pick(row, entries):
            offered = row["suggested"][ACTIONS]
            if row["image"] == 1 and not first:
                first.append(next(entry for entry in entries if entry.split()[1] != offered[0].split()[1]))
                return first[0]
            return offered[0]
        self.pick = pick
        _, result, sent = self.write(draft("[Partner Dances] [Cooking]", amount=4))
        self.assertEqual([[image["image"] for image in user["images"]] for user in sent], [[1, 2, 3, 4], [1]])
        self.assertIn("belongs to other images", self.calls[-1].system_message)
        self.assertNotEqual(result["scenes"][0]["entry"], first[0])

    def test_a_random_option_reaches_its_own_image_and_nothing_that_reads_the_whole_set(self):
        data = draft("two friends at home", constraints="MUST: coats\nRANDOM: a beach | a forest\nNEVER: rain", amount=4)
        _, _, sent = self.write(data)
        self.assertEqual(Counter(image["must"][0] for image in sent[0]["images"]), Counter({"a beach": 2, "a forest": 2}))
        self.assertEqual(sent[0]["rules"], ["MUST: coats", "NEVER: rain"])
        self.assertEqual(json.loads(self.calls[0].user_message)["rules"], ["MUST: coats", "NEVER: rain"])

    def test_a_scene_that_says_what_a_never_line_rules_out_is_asked_again(self):
        brief, _, _ = self.write(draft("two friends at home", constraints="NEVER: rain", amount=1))
        found = scenes.avoid_patterns(brief)
        self.assertEqual([phrase for phrase, pattern in found if pattern.search("a wet street in the rain")], ["rain"])

    def test_the_packs_say_who_is_in_a_request_that_names_nobody_beside_its_tags(self):
        brief, _, _ = self.write(draft("at night [Cooking]", amount=2))
        asked = [json.loads(call.user_message)["request"] for call in self.calls[:2]]
        self.assertEqual(asked, ["at night", "at night. Images of Cooking, each with 2 people in it."])
        self.assertEqual(([person["label"] for person in brief["characters"]], brief["input"]["request"]),
                         (["friend 1", "friend 2"], "at night"))

    def test_a_guessed_group_is_sized_to_the_packs_and_a_number_the_user_gives_is_kept(self):
        self.cast = [{**self.cast[0], "count": 4}]
        for subject, people in (("friends [Cooking]", 2), ("four friends [Cooking]", 4)):
            with self.subTest(subject=subject):
                brief, result, _ = self.write(draft(subject, amount=1))
                self.assertEqual(brief["people"], people)
                self.assertEqual("notes" in result, people == 4)


if __name__ == "__main__":
    unittest.main()
