"""Prompt Variations: distribution, brainstorm reading, duplicate detection, message assembly and contracts."""

from collections import Counter
import random
import unittest

from goated_prompter.features.refine.contract import (
    default_variations_draft, validate_packs, validate_profiles, validate_variation_request, validate_variations_draft,
)
from goated_prompter.features.refine.prompting import (
    build_brainstorm_messages, build_panel_messages, build_variation_messages, builtin_variation_instructions,
    variation_item_text,
)
from goated_prompter.features.refine.variations import panel_ideas, resolve_target, should_brainstorm
from goated_prompter.features.refine.variety import (
    distribute, earlier_prompts, find_duplicate, parse_ideas, used_summary, variation_seed,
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

    def test_only_recent_variations_are_shown_in_full_and_in_order(self):
        earlier = {4: "room number four ", 1: "room number one", 3: "room number three", 2: " "}
        self.assertEqual(earlier_prompts(earlier, limit=2), [(3, "room number three"), (4, "room number four")])
        self.assertEqual(earlier_prompts(earlier), [(1, "room number one"), (3, "room number three"),
                                                    (4, "room number four")])

    def test_each_variation_samples_with_its_own_seed_from_the_batch_seed(self):
        self.assertIsNone(variation_seed(None, 1))
        seeds = [variation_seed(41, number) for number in range(0, 6)]
        self.assertEqual(len(set(seeds)), 6)
        self.assertEqual(seeds, [variation_seed(41, number) for number in range(0, 6)])
        self.assertTrue(all(0 <= seed < 2**32 for seed in seeds + [variation_seed(2**32 - 1, 50)]))

    def test_a_seeded_batch_deals_the_same_entries_again(self):
        lists = [{"name": "Rooms", "description": "", "entries": list("abcdef"), "distribution": "Shuffle"}]
        self.assertEqual(distribute(lists, 6, random.Random(9)), distribute(lists, 6, random.Random(9)))

    def test_earlier_prompts_come_after_the_shared_start_in_full(self):
        text = variation_item_text(3, 3, earlier=[(1, "A reader in a chair by the window.")])
        self.assertTrue(text.startswith("THIS PROMPT"))
        self.assertIn("Prompt 1:\nA reader in a chair by the window.", text)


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
                                                   earlier=[(1, "A library")]))
        self.assertEqual(first[0], second[0])
        start = first[1].split("THIS PROMPT")[0]
        self.assertTrue(second[1].startswith(start))
        self.assertLess(first[1].index("REFERENCE PROMPT"), first[1].index("INSTRUCTIONS"))
        self.assertTrue(first[1].endswith("Idea for this prompt: A library"))

    def test_no_target_guide_length_or_image_rules_by_default(self):
        system, _user = self.messages(variation_item_text(1, 1))
        for absent in ("TARGET MODEL", "LENGTH", "Keep exactly as", "drawing depicts", "Recreate the reference image"):
            self.assertNotIn(absent, system)
        self.assertIn("Free to change between prompts: who each person is", system)

    def test_chosen_options_add_their_own_block(self):
        system, _user = self.messages(variation_item_text(1, 1), locks=["lighting"], target="guide text",
                                      length="length text")
        self.assertIn("KEPT DETAILS\nKeep exactly as the reference prompt has them: lighting.", system)
        self.assertNotIn("Free to change between prompts: lighting", system)
        self.assertIn("TARGET MODEL\nguide text", system)
        self.assertIn("LENGTH\nlength text", system)

    def test_kept_details_name_their_source_and_structure_keeps_none(self):
        system, _user = build_variation_messages("", "", CHANGE_REQUESTED, variation_item_text(1, 1),
                                                 builtin_variation_instructions(), locks=["outfit"],
                                                 image_locks=["identity", "pose"], image=True)
        self.assertIn("Keep exactly as the reference image shows them: who each person is (face, hair, build), "
                      "poses and body placement.", system)
        self.assertIn("Keep exactly as the reference prompt has them: clothing and accessories.", system)
        self.assertIn("Recreate the reference image as one finished prompt", system)
        self.assertNotIn("Copy the reference sentence by sentence", system)
        self.assertIn("describe what the drawing depicts", system)
        self.assertIn("natural, believable colours", system)
        structure, _user = build_variation_messages("outline", "New rooms.", INHERIT_STRUCTURE,
                                                    variation_item_text(1, 1), builtin_variation_instructions())
        self.assertNotIn("KEPT DETAILS", structure)

    def test_an_image_alone_sends_no_empty_reference_prompt_and_no_caption_keeping(self):
        system, user = build_variation_messages("", "", CHANGE_REQUESTED, variation_item_text(1, 1),
                                                builtin_variation_instructions(), image=True)
        self.assertNotIn("REFERENCE PROMPT", user)
        self.assertNotIn("Keep them as typographic overlays", user)
        self.assertIn("together with the words written in them", system)
        _system, written = build_variation_messages(REFERENCE, "Add a sign.", CHANGE_REQUESTED, variation_item_text(1, 1),
                                                    builtin_variation_instructions())
        self.assertIn("Keep them as typographic overlays", written)

    def test_a_new_medium_is_decided_and_named_and_ideas_name_only_visible_details(self):
        system, _user = self.messages(variation_item_text(1, 1))
        self.assertIn("a matching word in the reference does not mean the change is already there", system)
        self.assertIn("describe it only in views that face that side", system)
        brainstorm, _user = build_brainstorm_messages(REFERENCE, "New poses.", INHERIT_CONCEPT, 3,
                                                      builtin_variation_instructions())
        self.assertIn("Name a kept detail in an idea only when that idea's pose and viewpoint show it", brainstorm)

    def test_colours_kept_as_drawn_apply_without_an_image_too(self):
        system, _user = self.messages(variation_item_text(1, 1), colors="As drawn")
        self.assertIn("Keep the source's own colours", system)
        self.assertNotIn("drawing depicts", system)

    def test_a_panel_prompt_recreates_only_its_panel(self):
        text = variation_item_text(2, 4, idea="Panel 2: A reader turns a page by the window.", panel=True)
        self.assertIn("recreates only one panel of the reference image. Panel 2: A reader turns a page", text)
        self.assertNotIn("Idea for this prompt", text)

    def test_each_panel_is_written_as_often_as_asked_and_keeps_its_number(self):
        self.assertEqual(panel_ideas(["A door.", "A window."], 2),
                         ["Panel 1: A door.", "Panel 1: A door.", "Panel 2: A window.", "Panel 2: A window."])
        self.assertTrue(all(len(idea) <= 300 for idea in panel_ideas(["x" * 300] * 12, 1)))

    def test_panels_are_listed_in_the_chosen_reading_order(self):
        system, user = build_panel_messages("Each panel, right to left", builtin_variation_instructions())
        self.assertIn("start with the panel in the top right corner", system)
        other, _user = build_panel_messages("Each panel, left to right", builtin_variation_instructions())
        self.assertIn("start with the panel in the top left corner", other)
        self.assertNotIn("{order}", system)
        self.assertIn("attached reference image", user)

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
    def test_an_image_makes_the_reference_prompt_and_instructions_optional(self):
        workflow = validate_variation_request({"reference": "", "instructions": "", "usage": CHANGE_REQUESTED,
                                               "count": 1, "image_locks": ["identity"], "panels": "Whole image"},
                                              has_image=True)
        self.assertEqual((workflow["reference"], workflow["image_locks"], workflow["has_image"]), ("", ["identity"], True))
        with self.assertRaises(ValueError):
            request(reference="", instructions="")
        with self.assertRaises(ValueError):
            validate_variation_request({"reference": "", "usage": INHERIT_STRUCTURE, "count": 1}, has_image=True)

    def test_a_detail_is_kept_from_one_source_and_image_settings_need_an_image(self):
        with self.assertRaises(ValueError):
            validate_variation_request({"reference": REFERENCE, "usage": CHANGE_REQUESTED, "count": 1,
                                        "locks": ["pose"], "image_locks": ["pose"]}, has_image=True)
        workflow = request(image_locks=["pose"], panels="Each panel, left to right")
        self.assertEqual((workflow["image_locks"], workflow["panels"]), ([], "Whole image"))

    def test_profiles_keep_settings_only_with_unique_names(self):
        settings = {"usage": "Change only", "locks": ["outfit"], "image_locks": ["identity"], "seed": 7}
        saved = validate_profiles({"profiles": [{"id": "p1", "name": " Panels ", "settings": settings}]})["profiles"][0]
        self.assertEqual((saved["name"], saved["settings"]["usage"], saved["settings"]["seed"]),
                         ("Panels", CHANGE_REQUESTED, 7))
        self.assertNotIn("reference", saved["settings"])
        for bad in ({"reference": "A room."}, {"results": []}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_profiles({"profiles": [{"id": "p1", "name": "A", "settings": bad}]})
        with self.assertRaises(ValueError):
            validate_profiles({"profiles": [{"id": "p1", "name": "A", "settings": {}},
                                            {"id": "p2", "name": "a", "settings": {}}]})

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
        for old, new in (("Inherit prompt structure", INHERIT_STRUCTURE), ("Inherit concept", INHERIT_CONCEPT),
                         ("Change what's requested", CHANGE_REQUESTED)):
            self.assertEqual(validate_variations_draft({"usage": old})["usage"], new)
        self.assertEqual(default_variations_draft()["usage"], CHANGE_REQUESTED)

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
        # Batches saved before Style, Capture and the image settings existed load with their defaults.
        self.assertEqual(validate_variations_draft({"batch": batch})["batch"],
                         {**batch, "usage": INHERIT_CONCEPT, "style": "Auto", "capture": "Auto", "image_locks": [],
                          "has_image": False, "panels": "Whole image", "colors": "Natural"})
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
