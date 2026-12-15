"""A vocabulary pack tagged in the Dataset request ("[Pack name]") joins the run's vocabulary, and the models read the
request with the tag in its category's words. A set written directly also takes the Actions & Poses packs whose own
words its request says."""

import unittest

from goated_prompter.features.dataset.v2.pack_tags import tagged_packs, with_pack_tags, with_pack_words

CATALOG = {
    "categories": [{"id": "Spaces", "tag_words": "a place"}, {"id": "Objects & Props", "tag_words": "an object"},
                   {"id": "Lighting", "tag_words": ""}],
    "packs": [{"id": "Spaces/Everyday-Places", "name": "Everyday Places", "category": "Spaces"},
              {"id": "Objects/Kitchen-and-Dining", "name": "Kitchen & Dining", "category": "Objects & Props"},
              {"id": "Lighting/Soft", "name": "Soft Light", "category": "Lighting"}],
}


def draft(subject, packs=()):
    return {"subject": subject, "vocabulary_packs": list(packs), "amount": 4}


class PackTagTests(unittest.TestCase):
    def test_a_tag_names_a_pack_by_its_name_or_file_name_in_any_case(self):
        found = tagged_packs("a reader in [everyday places] with [Kitchen-and-Dining] under [nothing]", CATALOG)
        self.assertEqual(found, [("[everyday places]", ["Spaces/Everyday-Places"]),
                                 ("[Kitchen-and-Dining]", ["Objects/Kitchen-and-Dining"]), ("[nothing]", [])])

    def test_tagged_packs_join_the_run_and_the_request_reads_their_category_words(self):
        read = with_pack_tags(draft("A reader in [Everyday Places] holding [kitchen and dining] in [Soft Light]",
                                    ["Lighting/Soft"]), CATALOG)
        self.assertEqual(read["subject"], "A reader in a place holding an object in one of its entries")
        self.assertEqual(read["vocabulary_packs"], ["Lighting/Soft", "Spaces/Everyday-Places", "Objects/Kitchen-and-Dining"])
        self.assertEqual(read["amount"], 4, "every other field is kept")

    def test_a_request_without_tags_is_read_as_written(self):
        plain = draft("A reader in a quiet room", ["Spaces/Everyday-Places"])
        self.assertIs(with_pack_tags(plain, CATALOG), plain)

    def test_a_tag_that_names_no_pack_stops_the_run(self):
        with self.assertRaisesRegex(ValueError, r"No vocabulary pack is named \[Gardens\], \[Rooms\]"):
            with_pack_tags(draft("A reader in [Gardens] or [Rooms] near [Everyday Places]"), CATALOG)


ACTIONS = "Actions & Poses"
WORDED = {"categories": [], "packs": [
    {"id": "A/Dances", "name": "Partner Dances", "category": ACTIONS, "words": ["dancing", "two people"]},
    {"id": "A/Group-Dances", "name": "Group Dances", "category": ACTIONS, "words": ["dancing"]},
    {"id": "A/Cooking", "name": "Cooking", "category": ACTIONS, "words": ["cooking together"]},
    {"id": "A/Plain", "name": "Plain Poses", "category": ACTIONS},
    {"id": "Spaces/Rooms", "name": "Rooms", "category": "Spaces", "words": ["dancing"]}]}


def direct(subject, packs=(), **changes):
    return {**draft(subject, packs), "target": "Krea 2", "source_mode": "random", **changes}


class PackWordTests(unittest.TestCase):
    def test_with_none_selected_the_pack_whose_words_cover_most_of_the_request_is_used(self):
        read = with_pack_words(direct("two people dancing in a hall", ["Spaces/Rooms"]), WORDED)
        self.assertEqual(read["vocabulary_packs"], ["Spaces/Rooms", "A/Dances"],
                         "it says both words of one pack and one of the other; packs of other categories stay")
        self.assertEqual(with_pack_words(direct("a couple dancing"), WORDED)["vocabulary_packs"],
                         ["A/Dances", "A/Group-Dances"], "packs that cover as much are used together")
        self.assertEqual(with_pack_words(direct("plain poses of a dancer"), WORDED)["vocabulary_packs"], ["A/Plain"],
                         "a pack's name counts as its words")

    def test_a_packs_words_are_said_in_any_form(self):
        for request in ("a couple dances in a hall", "they danced all night", "two friends dance"):
            with self.subTest(request=request):
                self.assertEqual(with_pack_words(direct(request, ["A/Group-Dances", "A/Cooking"]), WORDED)["vocabulary_packs"],
                                 ["A/Group-Dances"])

    def test_with_packs_selected_only_they_compete_and_the_best_said_one_stays(self):
        read = with_pack_words(direct("two people dancing", ["A/Group-Dances", "A/Cooking"]), WORDED)
        self.assertEqual(read["vocabulary_packs"], ["A/Group-Dances"], "a pack it does not select is never added")
        kept = direct("two people reading", ["A/Group-Dances", "A/Cooking"])
        self.assertIs(with_pack_words(kept, WORDED), kept, "no selected pack's words are said: the selection stays")

    def test_each_random_option_of_the_rules_box_may_bring_its_own_pack(self):
        read = with_pack_words(direct("two people dancing", constraints="RANDOM: cooking together | resting"), WORDED)
        self.assertEqual(read["vocabulary_packs"], ["A/Dances", "A/Cooking"])
        must = with_pack_words(direct("two people", constraints="MUST: dancing"), WORDED)
        self.assertEqual(must["vocabulary_packs"], ["A/Dances"], "a must line counts with the request")

    def test_a_selected_pack_that_is_not_installed_leaves_the_selection_to_the_runs_own_check(self):
        gone = direct("two people dancing", ["A/Removed"])
        self.assertIs(with_pack_words(gone, WORDED), gone, "never read as nothing selected")

    def test_a_set_the_scene_writer_writes_keeps_its_selection(self):
        for other in (direct("two people dancing", target="Flux"), direct("two people dancing", source_mode="guided")):
            with self.subTest(other=other):
                self.assertIs(with_pack_words(other, WORDED), other)


if __name__ == "__main__":
    unittest.main()
