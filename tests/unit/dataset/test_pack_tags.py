"""A vocabulary pack tagged in the Dataset request ("[Pack name]") joins the run's vocabulary, and the models read the
request with the tag in its category's words. A set written directly also takes the Actions & Poses packs whose own
words its request says."""

from collections import Counter
import json
import random
import unittest
from unittest.mock import patch

from goated_prompter.features.dataset.v2.pack_tags import tagged_packs, with_pack_tags, with_pack_words
from goated_prompter.backends.mock import MockBackend
from goated_prompter.contracts import GoatedPrompterRequest
from goated_prompter.features.dataset.v2 import understanding
from goated_prompter.features.dataset.v2.draft import default_dataset_draft
from goated_prompter.features.dataset.v2.scenes import places
from goated_prompter.features.dataset.v2.scenes.actions import action_plan, left_out, pack_sizes
from goated_prompter.features.dataset.v2.scenes.places import deal_by_act
from goated_prompter.features.dataset.v2.understanding import ACT_TAGGED, apply_rules, recover
from goated_prompter.features.dataset.v2.scenes.slots import only_fillable
from goated_prompter.features.vocabulary.catalog import selected_vocabulary, with_parts
from goated_prompter.features.vocabulary.retrieval import groups_of
from goated_prompter.features.vocabulary.selection import deal_shares, deal_spread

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
        self.assertEqual(found, [("[everyday places]", ["Spaces/Everyday-Places#"]),
                                 ("[Kitchen-and-Dining]", ["Objects/Kitchen-and-Dining#"]), ("[nothing]", [])])

    def test_tagged_packs_join_the_run_and_the_request_reads_their_category_words(self):
        read = with_pack_tags(draft("A reader in [Everyday Places] holding [kitchen and dining] in [Soft Light]",
                                    ["Lighting/Soft"]), CATALOG)
        self.assertEqual(read["subject"], "A reader in a place holding an object in one of its entries")
        self.assertEqual(read["vocabulary_packs"], ["Spaces/Everyday-Places#", "Objects/Kitchen-and-Dining#", "Lighting/Soft#"])
        self.assertEqual(read["amount"], 4, "every other field is kept")

    def test_a_request_without_tags_is_read_as_written(self):
        plain = draft("A reader in a quiet room", ["Spaces/Everyday-Places"])
        self.assertIs(with_pack_tags(plain, CATALOG), plain)

    def test_a_tag_that_names_no_pack_stops_the_run(self):
        with self.assertRaisesRegex(ValueError, r"No vocabulary pack or group is named \[Gardens\], \[Rooms\]"):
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


GROUPED = {"categories": [{"id": ACTIONS, "tag_words": "an action"}, {"id": "Spaces", "tag_words": "a place"}], "packs": [
    {"id": "A/Dances", "name": "Partner Dances", "category": ACTIONS, "description": "Slow and fast dances. A leads, B follows.",
     "people": {"A turning B": 2, "A dipping B": 2, "A and B stepping": 2}, "entries": ["A turning B", "A dipping B", "A and B stepping"],
     "groups": [{"name": "waltz", "words": ["waltzing"], "entries": ["A turning B", "A dipping B"]},
                {"name": "salsa & co", "words": ["salsa"], "entries": ["A and B stepping"]}]},
    {"id": "A/Cooking", "name": "Cooking", "category": ACTIONS, "people": {"A stirring while B chops": 2},
     "entries": ["A stirring while B chops"], "groups": [
         {"name": "stove", "words": ["cooking"], "entries": ["A stirring while B chops"]}]},
    {"id": "A/Always", "name": "Everyday", "category": ACTIONS, "always": True, "entries": ["A reading"]},
    {"id": "Spaces/Rooms", "name": "Rooms", "category": "Spaces", "entries": ["an attic", "a hall", "a porch", "a loft"]}]}


class TagChoiceTests(unittest.TestCase):
    def groups(self, subject, packs=()):
        read = with_pack_words(with_pack_tags(direct(subject, packs), GROUPED), GROUPED)
        return groups_of(with_parts(GROUPED, read["vocabulary_packs"]), ACTIONS, {"packs": read["vocabulary_packs"]})

    def test_a_tag_may_name_one_group_of_a_pack(self):
        read = with_pack_tags(draft("two friends [Partner Dances: Salsa and Co]"), GROUPED)
        self.assertEqual(read["vocabulary_packs"], ["A/Dances#salsa & co"])
        self.assertEqual(read["subject"], "two friends")
        with self.assertRaisesRegex(ValueError, r"\[Partner Dances: tango\]"):
            with_pack_tags(draft("two friends in [Partner Dances: tango]"), GROUPED)

    def test_only_what_is_tagged_is_dealt(self):
        entries = lambda *args: [entry for group in self.groups(*args) for entry in group["entries"]]
        self.assertEqual(entries("friends [Partner Dances: waltz]"), ["A turning B", "A dipping B"])
        self.assertEqual(entries("friends cooking [Partner Dances: waltz]", ["A/Cooking"]), ["A turning B", "A dipping B"],
                         "neither the library's pack, the always-on one nor the request's words add or drop any")
        self.assertEqual(entries("[Partner Dances: salsa & co] [Cooking]"), ["A and B stepping", "A stirring while B chops"])

    def test_the_requests_words_never_drop_a_tagged_group(self):
        brief = {"characters": [{"label": "friend 1", "kind": "human"}, {"label": "friend 2", "kind": "human"}],
                 "acts": [{"act": "waltzing", "who": ["friend 1"], "to": []}, {"act": "talking", "who": ["friend 1"], "to": []}],
                 "input": {"request": "friends waltzing"}, "kept_words": {"action": "waltzing"}}
        groups = self.groups("friends waltzing [Partner Dances] [Cooking]")
        self.assertEqual([group["name"] for group in action_plan(brief, groups)], ["waltz", "salsa & co", "stove"])

    def test_the_images_are_divided_over_the_chosen_packs_and_the_rest_goes_to_random_ones(self):
        rows = [{"name": f"{pack} {number}", "pack": pack, "selected": True, "entries": [f"{pack} {number} {item}" for item in "ab"]}
                for pack, size in (("big", 9), ("small", 1), ("other", 2)) for number in range(size)]
        extra = set()
        for seed in range(20):
            dealt = deal_shares(rows, 10, random.Random(seed))
            self.assertEqual(sorted(dealt), list(range(1, 11)))
            counts = Counter(entry.split()[0] for entry in dealt.values())
            self.assertEqual(sorted(counts.values()), [3, 3, 4])
            extra.add(max(counts, key=counts.get))
            big = [entry for entry in dealt.values() if entry.startswith("big")]
            self.assertEqual(len({entry.rsplit(" ", 1)[0] for entry in big}), len(big), "a share spreads over its pack's groups")
        self.assertEqual(extra, {"big", "small", "other"})

    def test_one_pack_and_packs_nobody_chose_are_spread_over_their_groups(self):
        for rows in ([{"name": name, "pack": "one", "selected": True, "entries": [name]} for name in "abcd"],
                     [{"name": name, "pack": pack, "selected": False, "entries": [name]} for name, pack in ("ax", "bx", "cx", "dy")]):
            self.assertEqual(deal_shares(rows, 4, random.Random(1)), deal_spread(rows, 4, random.Random(1)))

    def test_tags_alone_are_told_in_the_packs_own_words(self):
        told = lambda subject: with_pack_tags(draft(subject), GROUPED)["subject"]
        self.assertEqual(told("[Partner Dances]"), "Images of Partner Dances (Slow and fast dances), each with 2 people in it.")
        self.assertEqual(told(" [Partner Dances: waltz], [Cooking] "),
                         "Images of one of these: Partner Dances: waltz (Slow and fast dances); Cooking, each with 2 "
                         "people in it.")
        self.assertEqual(told("[Cooking] in [Rooms]"), "Images of Cooking, and of Rooms, each with 2 people in it.",
                         "entries are never told: each belongs to the images it is dealt to")
        self.assertEqual(told("[Rooms]"), "Images of Rooms.")

    def test_a_description_is_told_without_the_letters_it_gives_its_people(self):
        for said, told in (("Shared moments between two adults, A and B. Pair with Rooms.", "Shared moments between two adults"),
                           ("Poses for one person, A", "Poses for one person"),
                           ("Games of one person (A) with several others (B, C, D).", "Games of one person with several others"),
                           ("A quiet evening, a walk and a dance.", "A quiet evening, a walk and a dance")):
            with self.subTest(said=said):
                catalog = {**GROUPED, "packs": [{**GROUPED["packs"][0], "description": said}]}
                self.assertIn(f"({told})", with_pack_tags(draft("[Partner Dances]"), catalog)["subject"])

    def test_a_request_says_nothing_of_its_tagged_acts_and_a_place_once(self):
        read = lambda subject: with_pack_tags(draft(subject), GROUPED)["subject"]
        self.assertEqual(read("two friends in coats, [Cooking] or [Partner Dances: waltz]"), "two friends in coats")
        self.assertEqual(read("two friends [Cooking] in [Rooms] at night"), "two friends in a place at night")
        self.assertEqual(read("two friends in [Rooms], [rooms] or [Rooms]"), "two friends in a place")
        self.assertEqual(read("two friends [Cooking], or [Partner Dances] at night"), "two friends at night")
        self.assertEqual(read("two friends [Cooking], [Partner Dances], and [Cooking]"), "two friends")
        self.assertEqual(read("two friends [Cooking] OR [Partner Dances]"), "two friends")
        self.assertNotIn(ACT_TAGGED, with_pack_tags(draft("a friend in [Rooms]"), GROUPED))


class TagEdgeTests(unittest.TestCase):
    def test_the_users_own_scene_ideas_read_a_tag_as_words_only(self):
        read = with_pack_tags({**draft("two friends [Cooking]"), "source_mode": "guided"}, GROUPED)
        self.assertEqual((read["subject"], read["vocabulary_packs"]), ("two friends an action", []))
        self.assertNotIn(ACT_TAGGED, read)

    def test_a_group_is_found_before_a_pack_whose_name_reads_the_same_without_the_colon(self):
        rows = {"categories": [], "packs": [{"id": "A/Dance-Slow", "name": "Dance Slow", "category": ACTIONS},
                {"id": "A/Dance", "name": "Dance", "category": ACTIONS, "groups": [{"name": "Slow", "words": ["slow"], "entries": ["A"]}]}]}
        self.assertEqual(tagged_packs("[Dance: Slow] [Dance Slow]", rows),
                         [("[Dance: Slow]", ["A/Dance#Slow"]), ("[Dance Slow]", ["A/Dance-Slow#"])])

    def test_a_pack_whose_own_name_holds_a_colon_keeps_its_groups(self):
        rows = {"categories": [], "packs": [{"id": "A/Latin", "name": "Dance: Latin", "category": ACTIONS,
                                             "groups": [{"name": "Salsa", "words": ["salsa"], "entries": ["A"]}]}]}
        self.assertEqual(tagged_packs("[Dance: Latin: Salsa] [Dance: Latin]", rows),
                         [("[Dance: Latin: Salsa]", ["A/Latin#Salsa"]), ("[Dance: Latin]", ["A/Latin#"])])

    def test_a_group_tagged_next_to_its_pack_keeps_its_own_entries(self):
        ids = ["A/Dances#", "A/Dances#waltz"]
        rows = groups_of(with_parts(GROUPED, ids), ACTIONS, {"packs": ids})
        self.assertEqual([(row["pack"], row["name"]) for row in rows],
                         [("A/Dances#", "waltz"), ("A/Dances#", "salsa & co"), ("A/Dances#waltz", "waltz")])

    def test_only_the_users_own_words_choose_packs_beside_the_tags(self):
        rows = {**GROUPED, "packs": [*GROUPED["packs"], {"id": "Spaces/Halls", "name": "Halls", "category": "Spaces",
                                                         "description": "Places for cooking.", "entries": ["a hall"]}]}
        chosen = lambda subject: with_pack_words(with_pack_tags(direct(subject), rows), rows)["vocabulary_packs"]
        self.assertEqual(chosen("[Halls]"), ["Spaces/Halls#"])
        self.assertEqual(chosen("cooking in [Halls]"), ["Spaces/Halls#", "A/Cooking"])

    SIZED = {"categories": [], "packs": [{"id": f"A/{name}", "name": name, "category": ACTIONS, "entries": list(people),
             "people": people} for name, people in (
                 ("Pairs", {"p1": 2, "p2": 2}), ("Any", {"a1": 1, "a2": 1, "a3": 1, "a4": 2, "a5": 3}), ("Trios", {"t1": 3}))]}
    OPEN = {"id": "A/Open", "name": "Open", "category": ACTIONS, "entries": ["anyone"]}

    def test_tagged_packs_settle_on_the_number_of_people_most_of_them_have_entries_for(self):
        sizes = lambda *names: pack_sizes(ids := [f"A/{name}#" for name in names], with_parts(self.SIZED, ids))
        self.assertEqual(sizes("Pairs", "Any"), (2,))
        self.assertEqual(sizes("Any"), (1, 2, 3), "the number most entries are for comes first")
        self.assertEqual(sizes("Pairs", "Trios"), (2, 3))
        rows = {**self.SIZED, "packs": [*self.SIZED["packs"], self.OPEN]}
        ids = ["A/Pairs#", "A/Open#"]
        self.assertEqual(pack_sizes(ids, with_parts(rows, ids)), (2,), "an entry for any number of people fits every cast")
        self.assertEqual(pack_sizes(["A/Pairs", "A/Open"], rows), ())
        self.assertEqual(pack_sizes(["A/Pairs", "A/Any"], self.SIZED), (1, 2, 3), "packs picked in the library set no such limit")

    def test_an_entry_nothing_selected_can_complete_does_not_set_the_number_of_people(self):
        people = {"A and B on [Furniture]": 2, "A and B beside [Furniture]": 2, "A standing": 1}
        rows = {"categories": [{"id": name, "name": name, "instruction": ""} for name in (ACTIONS, "Objects")], "packs": [
            {"id": "A/Seats", "name": "Seats", "category": ACTIONS, "entries": list(people), "people": people},
            {"id": "O/Furniture", "name": "Furniture", "category": "Objects", "entries": ["a chair", "a sofa"], "groups": [
                {"name": "chairs", "words": ["chair"], "entries": ["a chair"]}]}]}
        self.assertEqual(pack_sizes(["A/Seats#"], with_parts(rows, ["A/Seats#"])), (1,))
        both = ["A/Seats#", "O/Furniture#chairs"]
        self.assertEqual(pack_sizes(both, with_parts(rows, both)), (2, 1), "a tagged group fills its pack's slot")
        offered = only_fillable(selected_vocabulary(with_parts(rows, both), {"packs": both}))
        self.assertEqual(offered[0]["packs"][0]["entries"], list(people), "in the run too")

    def test_a_tagged_pack_no_entry_of_which_fits_the_cast_is_named(self):
        ids = ["A/Pairs#", "A/Trios#"]
        note = left_out(with_parts(self.SIZED, ids), ids, {1: "p1", 2: "p2"}, 2)
        self.assertIn("Trios", note)
        self.assertNotIn("Pairs", note)
        both = ["A/Any#", "A/Pairs#"]
        self.assertEqual(left_out(with_parts(self.SIZED, both), both, {1: "p1"}, 2), "",
                         "too few images for every tag is no lack of entries")
        self.assertEqual(left_out(with_parts(self.SIZED, ids), ids, {}, 2), "", "nothing dealt has its own note")


class TaggedActTests(unittest.TestCase):
    ANSWER = {"summary": "Two friends dance.", "characters": [
                  {"label": "friends", "kind": "human", "custom": "", "gender": "", "pronoun": "", "count": 2}],
              "kept": {"subject": "two friends", "clothing": "coats", "action": "dancing"}, "acts": [
                  {"who": ["friends"], "act": "dancing", "to": []}],
              "fixed": "two friends in coats", "randomized": "", "must": [], "avoid": []}

    def brief(self, subject, answer=None, sizes=(2,), **tagged):
        data = {**default_dataset_draft(), "subject": subject, "amount": 4, **tagged}
        return apply_rules(recover({**self.ANSWER, **(answer or {})}), data, sizes, True)

    def test_what_the_user_says_beside_a_tag_is_kept_with_who_it_is_done_to(self):
        cast = [{**self.ANSWER["characters"][0], "label": label, "gender": sex, "count": 1} for label, sex in (
            ("woman", "female"), ("man", "male"))]
        answer = {"characters": cast, "acts": [{"who": ["woman"], "act": "carried", "to": ["man"]}], "done_to": "man",
                  "kept": {"action": "carried", "clothing": "coats"}, "fixed": "coats"}
        subject = "a man in coats carried by a woman"
        told = {ACT_TAGGED: "Images of dances."}
        self.assertEqual(self.brief(subject, answer, **told), self.brief(subject, answer))
        brief = self.brief(subject, answer, **told)
        self.assertEqual((brief["done_to"], [act["act"] for act in brief["acts"]]), ("man", ["carried"]))

    def test_nothing_the_packs_are_about_is_fixed_when_the_request_is_tags_alone(self):
        brief = self.brief("Images of dances.", {"kept": {"objects": "dances", "action": "dances"}, "acts": [
            {"who": ["friends"], "act": "dances", "to": []}]}, **{ACT_TAGGED: "Images of dances."})
        self.assertEqual((brief["fixed"], brief["kept_words"], brief["acts"]), ("", {}, []))

    def test_the_people_of_several_packs_are_one_cast_of_the_size_their_acts_are_made_for(self):
        person = self.ANSWER["characters"][0]
        told = "Images of one of these: Work (Adult men at work); Games (Two players)."
        cast = [{**person, "label": "men", "gender": "male"}, {**person, "label": "players"}]
        people = lambda subject, sizes: [row["label"] for row in self.brief(subject, {"characters": cast}, sizes, **{
            ACT_TAGGED: told})["characters"]]
        self.assertEqual(people(told, (2, 3)), ["man 1", "man 2"])
        self.assertEqual(people(f"at night. {told}", (3,)), ["man 1", "man 2", "players"])
        self.assertEqual(len(people("two men and two players", (2,))), 4, "people the user names are never changed")

    def test_the_packs_say_who_is_in_a_request_that_names_nobody_beside_its_tags(self):
        nobody = {**self.ANSWER, "characters": [], "kept": {"light": "at sunrise"}, "acts": []}
        for subject, asked in (("at sunrise", 2), ("two friends at sunrise", 1)):
            with self.subTest(subject=subject):
                answers = [json.dumps(nobody), json.dumps(self.ANSWER)] if asked == 2 else [json.dumps(self.ANSWER)]
                backend, told = MockBackend(), []

                def generate(instruction, answers=answers, told=told):
                    told.append(json.loads(instruction.user_message)["request"])
                    return answers.pop(0)
                data = {**default_dataset_draft(), "subject": subject, "amount": 4,
                        ACT_TAGGED: "Images of Dances (Two friends dancing)."}
                with patch.object(backend, "generate", side_effect=generate), \
                        patch.object(understanding, "create_backend", return_value=backend):
                    brief = understanding.understand({"backend": "mock"}, GoatedPrompterRequest(
                        idea="dataset", planning_mode="Direct", director_preset="general_director"), data, sizes=(2,),
                        direct=True, progress=lambda _message: None)
                self.assertEqual(told, [subject, f"{subject}. Images of Dances (Two friends dancing)."][:asked])
                self.assertEqual(([person["label"] for person in brief["characters"]], brief["acts"]),
                                 (["friend 1", "friend 2"], []))
                self.assertEqual(brief["input"]["request"], subject, "what Confirm compares is the request as it was")

    def test_the_second_answer_only_says_who_and_where(self):
        place = lambda *ideas: {"setting": "", "world": "everyday", "ideas": list(ideas), "relations": []}
        first = {**self.ANSWER, "characters": [], "acts": [], "fixed": "the same red umbrella in every image",
                 "kept": {"objects": "red umbrella", "place": "in a garden"}, "places": place("a garden")}
        answers = [json.dumps(first), json.dumps({**self.ANSWER, "kept": {"objects": "nets"}, "fixed": "dances",
                                                  "places": place("a ballroom")})]
        backend = MockBackend()
        data = {**default_dataset_draft(), "subject": "in a garden, the same red umbrella in every image", "amount": 4,
                ACT_TAGGED: "Images of Dances (Two friends dancing)."}
        with patch.object(backend, "generate", side_effect=lambda _instruction: answers.pop(0)), \
                patch.object(understanding, "create_backend", return_value=backend):
            brief = understanding.understand({"backend": "mock"}, GoatedPrompterRequest(
                idea="dataset", planning_mode="Direct", director_preset="general_director"), data, sizes=(2,), direct=True,
                progress=lambda _message: None)
        self.assertEqual((brief["people"], brief["fixed"], brief["kept_words"]),
                         (2, "the same red umbrella in every image", {"objects": "red umbrella", "place": "in a garden"}))
        self.assertEqual(brief["places"]["ideas"], ["a garden"], "the place the request names stays")

    def test_a_request_that_names_nobody_gets_the_people_its_tagged_acts_are_made_for(self):
        brief = self.brief("at night. Images of dances.", {"characters": [], "kept": {}, "acts": []},
                           **{ACT_TAGGED: "Images of dances."})
        self.assertEqual(brief["people"], 2)
        self.assertEqual(self.brief("at night", {"characters": [], "kept": {}, "acts": []})["people"], 0)


class ActPlaceTests(unittest.TestCase):
    PLACES = [{"name": "kitchen", "entries": [f"kitchen for cooking {item}" for item in "abcdef"]},
              {"name": "range", "entries": ["range for archery"]}, {"name": "field", "entries": ["field for archery"]}]

    def test_each_image_gets_a_place_of_a_kind_its_own_act_suits(self):
        acts = {number: "archery: drawing a bow" if number % 2 else "cooking: stirring a pan" for number in range(1, 9)}
        for seed in range(5):
            dealt = deal_by_act(self.PLACES, acts, random.Random(seed))
            archery, cooking = ([dealt[number] for number in range(start, 9, 2)] for start in (1, 2))
            self.assertEqual(sorted(archery), ["field for archery"] * 2 + ["range for archery"] * 2, "both before either again")
            self.assertTrue(all(place.startswith("kitchen") for place in cooking))
            self.assertEqual(len(set(cooking)), 4)

    def test_rounding_never_leaves_an_act_without_a_place(self):
        one = [{"name": "kitchen", "entries": ["a", "b"]}]
        with patch.object(places, "zscores", return_value=[-1.0000000000000002, 0.9999999999999998]):
            self.assertEqual(set(deal_by_act(one, {1: "x", 2: "x"}, random.Random(1)).values()), {"a", "b"})
        with patch.object(places, "zscores", return_value=[-.5, -.25]):
            self.assertIn(deal_by_act(one, {1: "x"}, random.Random(1))[1], {"a", "b"})

    def test_an_act_no_place_stands_out_for_may_be_anywhere(self):
        self.assertEqual(len(set(deal_by_act(self.PLACES, dict.fromkeys(range(1, 9), "reading"), random.Random(1)).values())), 8)


class PackScoreTests(unittest.TestCase):
    PACKS = [{"id": "A/Dances", "name": "Dances", "category": ACTIONS, "words": ["dancing", "dancer", "danced"], "groups": [
                 {"name": "waltz", "words": ["waltzing"], "entries": ["A turning B"]}]},
             {"id": "A/Parties", "name": "Parties", "category": ACTIONS, "words": ["party"], "groups": [
                 {"name": "floor", "words": ["dancing", "waltzing", "lantern"], "entries": ["A dancing"]}]}]

    def chosen(self, subject, packs=()):
        catalog = {"categories": [], "packs": self.PACKS}
        return with_pack_words(direct(subject, packs), catalog)["vocabulary_packs"]

    def test_a_packs_own_word_scores_two_and_its_groups_words_one_each(self):
        self.assertEqual(self.chosen("friends waltzing at a party"), ["A/Parties"], "2 and 1 against a group's 1")
        self.assertEqual(self.chosen("dancing under a lantern at a party"), ["A/Parties"], "2 + 2 against 2")
        self.assertEqual(self.chosen("friends dancing"), ["A/Dances"], "words for the same thing count once")

    def test_with_none_selected_a_groups_words_alone_bring_in_no_pack(self):
        self.assertEqual(self.chosen("a lantern on a table"), [])
        self.assertEqual(self.chosen("a lantern on a table", ["A/Dances", "A/Parties"]), ["A/Parties"],
                         "the packs the user selected compete by every word")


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

    def test_an_option_the_requests_own_pack_has_words_for_brings_no_other_pack(self):
        rows = {"categories": [], "packs": [
            {"id": "A/Dances", "name": "Dances", "category": ACTIONS, "words": ["dancing"], "groups": [
                {"name": "ending", "words": ["bow", "toast"], "entries": ["A and B bowing"]}]},
            {"id": "A/Toasts", "name": "Toasts", "category": ACTIONS, "words": ["toast"], "entries": ["A raising a glass"]}]}
        chosen = lambda subject, packs=(): with_pack_words(direct(subject, packs, constraints="RANDOM: a toast | a wave"),
                                                           rows)["vocabulary_packs"]
        self.assertEqual(chosen("two friends dancing"), ["A/Dances"])
        self.assertEqual(chosen("two friends"), ["A/Toasts"], "a request that leaves the act open takes the option's")
        self.assertEqual(chosen("two friends dancing", ["A/Dances", "A/Toasts"]), ["A/Dances", "A/Toasts"],
                         "a pack the user picked is there to be used")

    def test_a_selected_pack_that_is_not_installed_leaves_the_selection_to_the_runs_own_check(self):
        gone = direct("two people dancing", ["A/Removed"])
        self.assertIs(with_pack_words(gone, WORDED), gone, "never read as nothing selected")

    def test_a_set_the_scene_writer_writes_keeps_its_selection(self):
        for other in (direct("two people dancing", target="Flux"), direct("two people dancing", source_mode="guided")):
            with self.subTest(other=other):
                self.assertIs(with_pack_words(other, WORDED), other)


if __name__ == "__main__":
    unittest.main()
