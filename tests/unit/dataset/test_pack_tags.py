"""The packs a Dataset run uses (v2/pack_tags.py) and which images are dealt entries of their own (v2/offers.py,
scenes/policies.py): packs tagged in the request, packs its words find, and an image's own RANDOM option."""

from collections import Counter
import random
import unittest

from goated_prompter.features.dataset.v2 import offers, pack_tags, understanding
from goated_prompter.features.dataset.v2.scenes import checks, policies
from goated_prompter.features.dataset.v2.draft import default_dataset_draft
from goated_prompter.features.dataset.v2.pack_tags import (pack_sizes, request_packs, selection_of,
                                                           tagged_packs, with_pack_tags, with_scored_packs)
from goated_prompter.features.vocabulary.catalog import with_parts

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
    @staticmethod
    def pools(data, seed=1):
        selection = selection_of(data)
        catalog = with_parts(CATALOG, [*selection["packs"], *(i for ids in selection.get("options", {}).values() for i in ids)])
        return offers.own_pools(catalog, selection, {"input": understanding.copied_input(data)}, random.Random(seed))

    def test_the_images_are_divided_evenly_over_the_tags_and_the_rest_goes_to_random_ones(self):
        data = request_packs(draft("two friends dancing a waltz [Partner Dances: waltz] [Cooking] [Dances: salsa]"), CATALOG)
        own, only = self.pools(data)
        self.assertEqual((sorted(own), only), (list(range(1, 11)), set()))
        counts = Counter(tuple(pool) for pool in own.values())
        self.assertEqual(sorted(counts.values()), [3, 3, 4])
        self.assertTrue(all(len(pool) == 6 for pool in counts), "each tag as it is, whatever else the request says")
        extra = {Counter(pool[0] for pool in self.pools(data, seed)[0].values()).most_common(1)[0][0] for seed in range(20)}
        self.assertEqual(len(extra), 3)

    def test_an_images_random_option_gives_it_the_pack_or_group_it_names(self):
        data = request_packs(draft("two friends dancing a waltz", constraints="RANDOM: cooking | salsa | a red hat"), CATALOG)
        self.assertEqual(pack_tags.rule_words(pack_tags.box_lines(data))[1], ["cooking", "salsa", "a red hat"])
        own, only = self.pools(data)
        self.assertEqual(only, {f"A stirring beside B {n}" for n in range(6)}, "an option's own pack is not the set's")
        options = offers.brief_options({"input": understanding.copied_input(data)})
        for number, (option,) in options.items():
            with self.subTest(option=option):
                first = {"cooking": "A stirring", "salsa": "A spinning"}.get(option)
                self.assertTrue(own[number][0].startswith(first) if first else number not in own)

    def test_tagged_packs_settle_on_the_number_of_people_most_of_them_have_entries_for(self):
        ids = ["A/Dances#", "A/Cooking#", "A/Solo#"]
        self.assertEqual(pack_sizes(ids, with_parts(CATALOG, ids)), (2,))
        self.assertEqual(pack_sizes(["A/Dances", "A/Solo"], CATALOG), (1, 2))
        self.assertEqual(pack_sizes([], CATALOG), ())


class Dealing(unittest.TestCase):
    """policies._deal_own: what each image is dealt of the fitting entries."""
    POSES = [{"name": "waltz", "entries": [f"A turning B {n}" for n in range(6)]},
             {"name": "stove", "entries": [f"A stirring beside B {n}" for n in range(6)]}]

    def deal(self, own, total=6):
        return policies._deal_own({"own": own, "total": total, "rng": random.Random(2)}, self.POSES, False)

    def test_without_pools_of_their_own_the_whole_set_is_dealt_as_before(self):
        self.assertEqual(self.deal(({}, set())), policies.deal_actions(self.POSES, 6, random.Random(2)))

    def test_each_image_is_dealt_from_its_own_pool_and_an_options_entries_stay_with_its_images(self):
        stove = self.POSES[1]["entries"]
        dealt = self.deal(({1: stove, 4: stove}, set(stove)))
        self.assertEqual(sorted(dealt), list(range(1, 7)))
        self.assertTrue(all((dealt[number] in stove) == (number in (1, 4)) for number in dealt))

    def test_a_pool_none_of_whose_entries_fit_is_dealt_from_all_of_them(self):
        dealt = self.deal(({2: ["a pose that does not fit"]}, set()), total=3)
        self.assertEqual(sorted(dealt), [1, 2, 3])


class Rules(unittest.TestCase):
    def test_a_scene_that_says_what_a_never_line_rules_out_is_asked_again(self):
        found = checks.avoid_patterns({"avoid": [], "input": {"rules": ["two friends", "NEVER: rain"]}})
        self.assertEqual([phrase for phrase, pattern in found if pattern.search("a wet street in the rain")], ["rain"])

    def test_the_packs_say_who_is_in_a_request_of_tags_alone(self):
        friend = {"label": "friend", "custom": "", "gender": "", "pronoun": "", "count": 1}
        self.assertEqual(understanding._tagged_cast([{**friend, "count": 6}], (2,)), [{**friend, "count": 2}])
        self.assertEqual(understanding._tagged_cast([friend], (2,)), [{**friend, "count": 2}])
        self.assertEqual(understanding._tagged_cast([friend], ()), [friend])


if __name__ == "__main__":
    unittest.main()
