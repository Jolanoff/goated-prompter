"""Prompt Variations: distribution, brainstorm reading, duplicate detection, message assembly and contracts."""

from collections import Counter
import random
import unittest

from goated_prompter.features.refine.contract import (
    default_variations_draft, validate_packs, validate_variation_request, validate_variations_draft,
)
from goated_prompter.features.refine.prompting import (
    build_brainstorm_messages, build_variation_messages, builtin_variation_instructions, variation_item_text,
)
from goated_prompter.features.refine.variations import resolve_target, should_brainstorm
from goated_prompter.features.refine.variety import (
    already_used, distribute, find_duplicate, parse_ideas, used_summary,
)
from goated_prompter.options.variations import CHANGE_REQUESTED, INHERIT_CONCEPT, INHERIT_STRUCTURE

REFERENCE = ("A reader sits in a wooden chair beside a tall window, an open book on her knee. Soft window light "
             "falls from the left. Shot on 35mm film, 50mm lens, shallow depth of field, gentle grain.")


def request(**overrides):
    payload = {"reference": REFERENCE, "instructions": "Different rooms each time.", "usage": INHERIT_CONCEPT,
               "count": 3}
    payload.update(overrides)
    return validate_variation_request(payload)


class DistributionTests(unittest.TestCase):
    def pack(self, distribution, entries=("a", "b", "c")):
        return {"name": "Rooms", "description": "", "entries": list(entries), "distribution": distribution}

    def picks(self, assigned):
        return [item[0]["entry"] for item in assigned]

    def test_ordered_walks_the_list_and_starts_again(self):
        self.assertEqual(self.picks(distribute([self.pack("Ordered")], 5)), ["a", "b", "c", "a", "b"])

    def test_shuffle_uses_every_entry_once_before_repeating(self):
        picks = self.picks(distribute([self.pack("Shuffle")], 6, random.Random(3)))
        self.assertEqual(sorted(picks[:3]), ["a", "b", "c"])
        self.assertEqual(sorted(picks[3:]), ["a", "b", "c"])

    def test_random_picks_each_variation_independently_from_the_list(self):
        picks = self.picks(distribute([self.pack("Random", ("a", "b"))], 40, random.Random(7)))
        expected = random.Random(7)
        self.assertEqual(picks, [expected.choice(["a", "b"]) for _ in range(40)])
        self.assertNotEqual(Counter(picks)["a"], 20)  # not dealt evenly like Shuffle

    def test_each_variation_gets_one_entry_from_every_list(self):
        lists = [self.pack("Ordered"), {**self.pack("Ordered", ("x", "y")), "name": "Light", "description": "Time"}]
        assigned = distribute(lists, 3)
        self.assertEqual([[item["entry"] for item in row] for row in assigned], [["a", "x"], ["b", "y"], ["c", "x"]])
        self.assertEqual(assigned[0][1]["description"], "Time")

    def test_no_lists_leave_every_variation_without_entries(self):
        self.assertEqual(distribute([], 3), [[], [], []])

    def test_unknown_distribution_is_rejected(self):
        with self.assertRaises(ValueError):
            distribute([self.pack("Sometimes")], 2)


class BrainstormReadingTests(unittest.TestCase):
    def test_list_markers_and_headings_are_dropped_and_ideas_keep_their_position(self):
        answer = "Here are the ideas:\n1. A quiet library\n- **A garden bench**\n* a quiet library\n\n2) A night train"
        self.assertEqual(parse_ideas(answer, 5), ["A quiet library", "A garden bench", "a quiet library", "A night train"])

    def test_numbers_that_belong_to_the_idea_stay(self):
        self.assertEqual(parse_ideas("3:2 frame of a quiet library\n1.5 times wider view of a garden", 2),
                         ["3:2 frame of a quiet library", "1.5 times wider view of a garden"])

    def test_an_idea_written_over_several_lines_stays_one_idea(self):
        answer = "tags for a bakery\nA baker at dawn.\n\ntags for a forge\nA smith at night.\n\ntags for a dock\nA sailor at noon."
        self.assertEqual(parse_ideas(answer, 3), ["tags for a bakery A baker at dawn.", "tags for a forge A smith at night.",
                                                  "tags for a dock A sailor at noon."])

    def test_a_heading_block_before_a_list_is_not_an_idea(self):
        self.assertEqual(parse_ideas("Here are the ideas:\n\n1. A library\n2. A garden", 2), ["A library", "A garden"])

    def test_numbering_with_gaps_is_not_used(self):
        self.assertEqual(parse_ideas("1. A library\n3. A garden\n4. A train", 3), [])
        self.assertEqual(parse_ideas("1. A library\n2. A garden", 2), ["A library", "A garden"])

    def test_one_idea_repeated_is_not_enough(self):
        self.assertEqual(parse_ideas("A library\nA library", 2), [])

    def test_more_ideas_than_variations_are_cut(self):
        self.assertEqual(parse_ideas("one room\ntwo room\nthree room", 2), ["one room", "two room"])

    def test_one_paragraph_is_not_read_as_ideas_for_several_variations(self):
        self.assertEqual(parse_ideas("A library, a garden and a train, all at dusk.", 3), [])

    def test_a_single_variation_accepts_one_idea(self):
        self.assertEqual(parse_ideas("A library at dusk", 1), ["A library at dusk"])


class DuplicateTests(unittest.TestCase):
    def variation(self, setting):
        return REFERENCE.replace("beside a tall window", setting)

    def test_identical_text_is_a_duplicate(self):
        text = self.variation("in a busy station hall under a big clock")
        self.assertEqual(find_duplicate(text, {1: text}, REFERENCE), 1)

    def test_wording_kept_from_the_reference_does_not_make_variations_alike(self):
        first = self.variation("in a busy station hall under a big clock")
        second = self.variation("on a stone bench in a walled garden full of roses")
        self.assertIsNone(find_duplicate(second, {1: first}, REFERENCE))

    def test_a_near_copy_of_new_content_is_a_duplicate(self):
        first = self.variation("in a busy station hall under a big brass clock near the ticket windows")
        second = self.variation("in a busy station hall under a big brass clock near the ticket counters")
        self.assertEqual(find_duplicate(second, {1: first}, REFERENCE), 1)

    def test_single_detail_changes_are_not_duplicates(self):
        first = REFERENCE.replace("wooden chair", "red velvet chair")
        second = REFERENCE.replace("wooden chair", "blue canvas chair")
        self.assertIsNone(find_duplicate(second, {1: first}, REFERENCE))

    def test_the_closest_earlier_variation_is_named(self):
        target = self.variation("in a busy station hall under a big brass clock near the ticket windows")
        earlier = {1: self.variation("on a ferry deck at dawn with gulls overhead and ropes coiled nearby"),
                   2: target}
        self.assertEqual(find_duplicate(target + " ", earlier, REFERENCE), 2)


class UsedSummaryTests(unittest.TestCase):
    def test_only_new_phrases_are_listed(self):
        text = "A reader sits on a ferry deck at dawn, gulls overhead. Shot on 35mm film, gentle grain."
        self.assertEqual(used_summary(text, REFERENCE), "ferry deck at dawn; gulls overhead")

    def test_the_new_part_of_a_long_phrase_is_kept(self):
        reference = "Outside the glass, a lawn and a row of birch trees."
        text = "Outside the glass, a lawn and a row of birch trees covered in pink spring blossoms."
        self.assertEqual(used_summary(text, reference), "covered in pink spring blossoms")

    def test_weights_and_numbers_alone_are_not_phrases(self):
        self.assertEqual(used_summary("(1.2), 35mm film, red umbrella", REFERENCE), "red umbrella")

    def test_a_copy_of_the_reference_has_nothing_new(self):
        self.assertEqual(used_summary(REFERENCE, REFERENCE), "")
        self.assertEqual(already_used([REFERENCE, "red umbrella"], REFERENCE), ["red umbrella"])

    def test_only_recent_variations_are_listed(self):
        earlier = [f"room number {word}" for word in ("one", "two", "three", "four")]
        self.assertEqual(already_used(earlier, REFERENCE, limit=2), ["room number three", "room number four"])


class BrainstormDecisionTests(unittest.TestCase):
    def test_auto_runs_for_open_requests(self):
        self.assertTrue(should_brainstorm(request(), [[], [], []]))

    def test_auto_skips_change_only_single_variations_and_full_lists(self):
        self.assertFalse(should_brainstorm(request(usage=CHANGE_REQUESTED), [[], [], []]))
        self.assertFalse(should_brainstorm(request(count=1), [[]]))
        lists = [{"name": "Rooms", "entries": ["a"], "distribution": "Ordered"}]
        entry = [{"name": "Rooms", "description": "", "entry": "a"}]
        self.assertFalse(should_brainstorm(request(lists=lists), [entry, entry, entry]))

    def test_on_and_off_are_followed(self):
        self.assertTrue(should_brainstorm(request(usage=CHANGE_REQUESTED, brainstorm="On"), [[], [], []]))
        self.assertFalse(should_brainstorm(request(brainstorm="Off"), [[], [], []]))

    def test_regenerate_never_brainstorms(self):
        workflow = request(brainstorm="On", regenerate={"number": 2, "idea": "A library", "entries": [], "others": []})
        self.assertFalse(should_brainstorm(workflow, [[]]))


class TargetTests(unittest.TestCase):
    def test_match_reference_keeps_the_reference_target_without_conversion(self):
        self.assertEqual(resolve_target(request(reference_target="Krea 2")), ("Krea 2", False))
        self.assertEqual(resolve_target(request()), ("Generic", False))
        self.assertEqual(resolve_target(request(reference_target="Anima", target="Anima")), ("Anima", False))

    def test_another_target_converts(self):
        self.assertEqual(resolve_target(request(reference_target="Krea 2", target="Z-Image")), ("Z-Image", True))


class MessageTests(unittest.TestCase):
    def messages(self, item_text, **options):
        return build_variation_messages(REFERENCE, "Different rooms.", INHERIT_CONCEPT, item_text,
                                        builtin_variation_instructions(), **options)

    def test_every_variation_shares_the_message_start(self):
        first = self.messages(variation_item_text(1, 3, idea="A library"))
        second = self.messages(variation_item_text(2, 3, entries=[{"name": "Rooms", "description": "", "entry": "a"}],
                                                   used=["a library"]))
        self.assertEqual(first[0], second[0])
        start = first[1].split("THIS PROMPT")[0]
        self.assertTrue(second[1].startswith(start))
        self.assertLess(first[1].index("REFERENCE PROMPT"), first[1].index("INSTRUCTIONS"))
        self.assertTrue(first[1].endswith("Idea for this prompt: A library"))

    def test_no_target_guide_length_or_locks_by_default(self):
        system, _user = self.messages(variation_item_text(1, 1))
        for absent in ("TARGET MODEL", "LENGTH", "DETAIL LOCKS"):
            self.assertNotIn(absent, system)

    def test_chosen_options_add_their_own_block(self):
        system, _user = self.messages(variation_item_text(1, 1), locks=["lighting"], target="guide text",
                                      length="length text")
        self.assertIn("DETAIL LOCKS", system)
        self.assertIn("TARGET MODEL\nguide text", system)
        self.assertIn("LENGTH\nlength text", system)

    def test_a_chosen_style_is_sent_as_a_requested_change(self):
        system, user = build_variation_messages(REFERENCE, "", CHANGE_REQUESTED, variation_item_text(1, 1),
                                                builtin_variation_instructions(), style="Anime")
        self.assertIn("VISUAL STYLE — Anime\n- ", system)
        self.assertIn("INSTRUCTIONS\nRequested visual style: Anime", user.split("THIS PROMPT")[0])
        self.assertIn("Remove conflicting cues", system)
        plain, _user = self.messages(variation_item_text(1, 1))
        self.assertNotIn("VISUAL STYLE", plain)

    def test_item_text_names_its_lists_with_their_meaning(self):
        text = variation_item_text(2, 4, entries=[{"name": "Rooms", "description": "Where it happens", "entry": "attic"}])
        self.assertIn("This is prompt 2 of 4.", text)
        self.assertIn("use item 2 for this prompt", text)
        self.assertIn("- Rooms (Where it happens): attic", text)

    def test_brainstorm_names_lists_and_the_number_of_ideas(self):
        _system, user = build_brainstorm_messages(REFERENCE, "Different rooms.", INHERIT_CONCEPT, 4,
                                                  builtin_variation_instructions(), ["Rooms (Where it happens)"])
        self.assertIn("- Rooms (Where it happens)", user)
        self.assertTrue(user.endswith("Number of ideas: 4"))


class ContractTests(unittest.TestCase):
    def test_a_chosen_style_makes_instructions_optional(self):
        self.assertEqual(request(instructions="", style="Anime")["instructions"], "")
        with self.assertRaises(ValueError):
            request(instructions="")
        for bad in ({"style": "Neon dreams"}, {"capture": "Telescope"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                request(**bad)
        self.assertEqual(request(style="Realistic", capture="Analog film")["capture"], "Analog film")

    def test_a_style_must_suit_the_target_and_capture_only_counts_for_realistic(self):
        with self.assertRaises(ValueError):
            request(style="Realistic", reference_target="Anima")
        with self.assertRaises(ValueError):
            request(style="Realistic", target="Anima")
        self.assertEqual(request(style="Anime", capture="Analog film")["capture"], "Auto")

    def test_a_saved_batch_needs_instructions_or_a_style(self):
        batch = {"reference": "A room.", "reference_target": None, "instructions": "", "usage": "Same concept",
                 "target": "Match reference", "length": "Inherit", "locks": [], "total": 3}
        with self.assertRaises(ValueError):
            validate_variations_draft({"batch": batch})
        self.assertEqual(validate_variations_draft({"batch": {**batch, "style": "Anime"}})["batch"]["style"], "Anime")

    def test_variations_get_the_style_look_without_builder_wording(self):
        from goated_prompter.prompting.styles import style_guidance, style_section
        look = style_guidance("Realistic", "Analog film")
        self.assertTrue(look.startswith("VISUAL STYLE — Realistic"))
        self.assertNotIn("Director", look)
        self.assertEqual(style_guidance("Auto"), "")
        self.assertTrue(style_section("Realistic", "Krea 2", "Analog film").startswith(look))

    def test_structure_ignores_locks(self):
        self.assertEqual(request(usage=INHERIT_STRUCTURE, locks=["lighting"])["locks"], [])
        self.assertEqual(request(locks=["lighting"])["locks"], ["lighting"])

    def test_old_usage_names_resolve_for_jobs_drafts_and_saved_batches(self):
        for old, new in (("Format only", INHERIT_STRUCTURE), ("Same concept", INHERIT_CONCEPT),
                         ("Change only", CHANGE_REQUESTED)):
            batch = {"reference": REFERENCE, "reference_target": None, "instructions": "New poses.", "usage": old,
                     "target": "Match reference", "length": "Inherit", "locks": [], "total": 2}
            draft = validate_variations_draft({"usage": old, "batch": batch})
            self.assertEqual((request(usage=old)["usage"], draft["usage"], draft["batch"]["usage"]), (new, new, new))
        self.assertEqual(default_variations_draft()["usage"], INHERIT_CONCEPT)

    def test_count_and_choices_are_checked(self):
        for bad in ({"count": 0}, {"count": 51}, {"count": "3"}, {"usage": "Anything"}, {"target": "Nope"},
                    {"length": "Huge"}, {"instructions": " "}, {"brainstorm": "Maybe"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                request(**bad)

    def test_lists_need_entries_and_a_distribution(self):
        with self.assertRaises(ValueError):
            request(lists=[{"name": "Rooms", "entries": [], "distribution": "Ordered"}])
        with self.assertRaises(ValueError):
            request(lists=[{"name": "Rooms", "entries": ["a"], "distribution": "Often"}])
        self.assertEqual(request(lists=[{"name": " Rooms ", "entries": [" a "], "distribution": "Random"}])["lists"],
                         [{"name": "Rooms", "description": "", "entries": ["a"], "distribution": "Random"}])

    def test_regenerate_keeps_one_card_and_its_numbered_neighbours(self):
        workflow = request(regenerate={"number": 2, "idea": "", "entries": [],
                                       "others": [{"number": 1, "prompt": "first"}]})
        self.assertEqual(workflow["count"], 1)
        self.assertEqual(workflow["regenerate"]["others"], [{"number": 1, "prompt": "first"}])
        with self.assertRaises(ValueError):
            request(regenerate={"number": 1, "others": [{"number": 1, "prompt": "first"}]})
        with self.assertRaises(ValueError):
            request(regenerate={"number": 1, "others": ["first"]})

    def test_regenerate_keeps_the_batch_size_and_unique_numbers(self):
        workflow = request(regenerate={"number": 2, "total": 5, "others": [{"number": 1, "prompt": "first"}]})
        self.assertEqual(workflow["regenerate"]["total"], 5)
        with self.assertRaises(ValueError):
            request(regenerate={"number": 3, "total": 2, "others": []})
        with self.assertRaises(ValueError):
            request(regenerate={"number": 3, "others": [{"number": 1, "prompt": "a"}, {"number": 1, "prompt": "b"}]})

    def test_draft_keeps_each_card_once_and_the_batch_settings(self):
        result = {"id": "r1", "number": 1, "status": "done", "prompt": "text"}
        with self.assertRaises(ValueError):
            validate_variations_draft({"results": [result, {**result, "id": "r2"}]})
        with self.assertRaises(ValueError):
            validate_variations_draft({"results": [result, {**result, "number": 2}]})
        batch = {"reference": "A room.", "reference_target": None, "instructions": "Other rooms.",
                 "usage": "Same concept", "target": "Match reference", "length": "Inherit", "locks": [], "total": 3}
        # Batches saved before Style and Capture existed load as "Auto" for both.
        self.assertEqual(validate_variations_draft({"batch": batch})["batch"],
                         {**batch, "usage": INHERIT_CONCEPT, "style": "Auto", "capture": "Auto"})
        with self.assertRaises(ValueError):
            validate_variations_draft({"batch": {**batch, "total": 0}})

    def test_draft_defaults_round_trip_and_unknown_fields_fail(self):
        self.assertEqual(validate_variations_draft(default_variations_draft()), default_variations_draft())
        with self.assertRaises(ValueError):
            validate_variations_draft({**default_variations_draft(), "extra": 1})
        result = {"id": "r1", "number": 1, "status": "done", "prompt": "text", "idea": None, "entries": [],
                  "similar_to": None, "error": None}
        self.assertEqual(validate_variations_draft({"results": [result]})["results"], [result])

    def test_pack_names_are_unique(self):
        pack = {"id": "a", "name": "Rooms", "entries": ["attic"]}
        with self.assertRaises(ValueError):
            validate_packs({"packs": [pack, {**pack, "id": "b", "name": "rooms"}]})
        self.assertEqual(validate_packs({"packs": [pack]})["packs"][0]["description"], "")


if __name__ == "__main__":
    unittest.main()
