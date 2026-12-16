"""One scene of several acts (scenes/actions.py one_scene): acts that share a person are dealt poses that show all of them
at once, from every pack that holds some, and what the user fixed is in every prompt (prompts.detail_problem)."""

import json
import unittest
from collections import Counter
from unittest.mock import patch

from goated_prompter.backends.mock import MockBackend
from goated_prompter.contracts import GoatedPrompterRequest
from goated_prompter.features.dataset.v2 import prompts, scenes, understanding
from goated_prompter.features.dataset.v2.draft import default_dataset_draft
from goated_prompter.features.dataset.v2.pack_tags import selection_of, with_pack_tags, with_pack_words
from goated_prompter.features.dataset.v2.scenes import actions
from goated_prompter.features.vocabulary import catalog as vocabulary
from goated_prompter.features.vocabulary.catalog import CatalogError, load_catalog, validate_selection, with_parts
from tests.helpers import enter_context

ACTIONS = "Actions & Poses"
REQUEST = ("a nervous waiter steadied by 2 cooks, handing a plate to one of them while getting lifted by the other cook, "
           "the waiter's red scarf is dripping wet")


def pack(name, words, groups, people=3):
    entries = [entry for _, _, own in groups for entry in own]
    return {"id": f"Actions & Poses/{name}", "name": name, "category": ACTIONS, "source": "built-in", "entries": entries,
            "people": {entry: people for entry in entries}, "words": words,
            "groups": [{"name": group, "words": tags, "entries": own} for group, tags, own in groups]}


BOTH = {"Carrying": ["A lifted by B, A handing a plate to C", "A on B's shoulders, lifted high, handing a plate down to C"],
        "Kitchen": ["B lifting A onto a counter, A handing C a plate"], "Trios": ["C taking a plate A is handing down, B lifting A"]}
PACKS = [
    pack("Carrying", ["lifted"], [("held up", ["holding up"], BOTH["Carrying"]), ("lifts", ["lifting weights"], ["B lifting A", "A lifted by B and C"])]),
    pack("Kitchen", ["cooks"], [("service", ["plates"], [*BOTH["Kitchen"], "A handing a plate to B while C waits"]), ("rest", ["resting"], ["A, B and C resting"])]),
    pack("Trios", ["threesome of friends"], [("stacks", ["stacking"], BOTH["Trios"])]),
    pack("Parades", ["parade"], [("floats", ["floats"], ["A lifted onto a float by B, A handing C a flag"]), ("solo", ["walking"], ["A walking"])]),
]
PACKS[3]["people"]["A walking"] = 1  # a pack for several numbers of people is about something else than their number


def catalog():
    built_in = load_catalog(user_root=False)
    return {**built_in, "packs": [*(row for row in built_in["packs"] if row["category"] != ACTIONS), *PACKS]}


class Scenes:
    CAST = [{"label": "waiter", "kind": "human", "custom": "", "gender": "", "pronoun": "", "count": 1},
            {"label": "cooks", "kind": "human", "custom": "", "gender": "", "pronoun": "", "count": 2}]
    ACTS = [{"who": ["cooks"], "act": "steadied", "to": ["waiter"]}, {"who": ["waiter"], "act": "handing a plate", "to": ["cooks"]},
            {"who": ["cooks"], "act": "getting lifted", "to": ["waiter"]}]

    def data(self, subject=REQUEST, packs=(), **changes):
        draft = {**default_dataset_draft(), "subject": subject, "amount": 9, "seed": 7, "target": "Krea 2",
                 "vocabulary_packs": list(packs), **changes}
        return with_pack_words(with_pack_tags(draft, catalog()), catalog())

    def brief(self, data, acts=None, fixed="the waiter's red scarf is dripping wet"):
        value = {"summary": "A busy kitchen.", "characters": self.CAST, "kept": {"action": "lifted"}, "acts": self.ACTS if acts is None else acts,
                 "done_to": "waiter", "fixed": fixed, "randomized": "", "must": [], "avoid": []}
        return understanding.apply_rules(understanding.recover(value), data, (3,), True)

    def run_scenes(self, data, brief):
        backend = MockBackend()
        with patch.object(scenes, "create_backend", return_value=backend), \
                patch.object(backend, "generate", side_effect=AssertionError("no call words the act of one scene")):
            return scenes.write_scenes({"backend": "mock"}, GoatedPrompterRequest(idea="dataset", planning_mode="Direct",
                                       director_preset="general_director"), brief, vocabulary=selection_of(data),
                                       catalog=with_parts(catalog(), data["vocabulary_packs"]), progress=lambda _message: None)

    def dealt(self, data, brief=None):
        return Counter(scene.get("entry") for scene in self.run_scenes(data, brief or self.brief(data))["scenes"])


class OneSceneTests(Scenes, unittest.TestCase):
    def test_acts_that_share_people_are_one_scene_and_separate_ones_are_not(self):
        brief = self.brief(self.data())
        self.assertEqual(len(actions.one_scene(brief)), 3)
        apart = [{"who": ["waiter"], "act": "handing a plate", "to": []}, {"who": ["cooks"], "act": "getting lifted", "to": []}]
        self.assertIsNone(actions.one_scene(self.brief(self.data(), apart)))
        self.assertIsNone(actions.one_scene(self.brief(self.data(), self.ACTS[:1])), "one act has its own plan")
        alone = [{"who": ["waiter"], "act": "handing a plate", "to": []}, {"who": ["waiter"], "act": "getting lifted", "to": []}]
        self.assertIsNone(actions.one_scene(self.brief(self.data(), alone)), "someone takes no part in it")

    def test_every_image_gets_a_pose_that_shows_all_the_acts_poses_show(self):
        dealt = self.dealt(self.data())
        self.assertEqual(set(dealt), {*BOTH["Carrying"], *BOTH["Kitchen"]},
                         "no pose says steadied, so it is left to the writer; a single act, or lifting weights, is another scene")
        self.assertEqual(sorted(sum(dealt[entry] for entry in BOTH[name]) for name in ("Carrying", "Kitchen")), [4, 5],
                         "the packs share the images, the odd one going to either")

    def test_what_no_pose_shows_reaches_the_writer_as_the_rest_of_the_same_act(self):
        data = self.data()
        for scene in self.run_scenes(data, self.brief(data))["scenes"]:
            self.assertEqual([act["act"] for act in scene["direct"]["also"]], ["steadied"])
            self.assertEqual(scene["direct"]["also"][0]["to"], ["waiter"])
            self.assertNotIn("called", scene["direct"], "a group's name may say anything")

    def test_when_no_pose_shows_every_act_all_images_show_the_same_ones(self):
        rows = [{"name": "x", "pack": "A/X", "words": ["x"], "selected": True, "people": {}, "entries": [
            "A lifted by B, A handing a plate to C", "B lifting A, C taking what A is handing", "A lifted by B while A sings to C",
            "A singing as C waits for B"]}]
        acts = [*self.ACTS[1:], {"who": ["waiter"], "act": "singing", "to": ["cooks"]}]
        data = self.data(REQUEST + " and singing")
        brief = self.brief(data, acts)
        self.assertEqual(actions.scene_poses(brief, rows)[0]["entries"], rows[0]["entries"][:2])
        self.assertEqual([act["act"] for act in actions.unsaid_acts(brief, rows[0]["entries"][0])], ["singing"])

    def test_an_act_only_the_group_names_is_told_to_the_writer(self):
        rows = [{"name": "x", "pack": "A/X", "words": ["handing", "handing out prizes"], "selected": True, "people": {}, "entries": [
            "A lifted by B, A's arm stretched toward C"]}]
        brief = self.brief(self.data())
        self.assertEqual(actions.scene_poses(brief, rows), rows)
        self.assertEqual([act["act"] for act in actions.unsaid_acts(brief, rows[0]["entries"][0])], ["steadied", "handing a plate"])

    def test_a_never_rule_is_heard_before_the_packs_are_chosen(self):
        data = self.data(constraints="NEVER: counter")
        self.assertEqual(set(self.dealt(data)), set(BOTH["Carrying"]))

    def test_an_adult_request_that_names_no_pack_still_finds_the_scene(self):
        data = self.data("three people at night", nsfw=True)
        self.assertEqual((data["vocabulary_packs"], len(data["_joining"])), ([], 3), "the packs made for one number of people")
        self.assertNotIn("_joining", self.data("three people at night"))
        with patch.object(vocabulary, "load_catalog", return_value=catalog()) as read:
            vocabulary.catalog_for(selection_of(data), user_root="own")
            vocabulary.catalog_for({"packs": [], "joining": []}, user_root="own")
        self.assertEqual([call.args[1] for call in read.call_args_list], ["own", False], "the user's packs are read for it")

    def test_a_pack_made_for_the_number_of_people_joins_an_adult_set_only(self):
        joining = lambda **changes: self.data(**changes)["_joining"]
        trios = "Actions & Poses/Trios"
        self.assertNotIn(trios, joining())
        self.assertIn(trios, joining(nsfw=True))
        self.assertNotIn("Actions & Poses/Parades", joining(nsfw=True), "what it is about was not asked for")
        data = self.data(nsfw=True)
        self.assertEqual({entry for entry in self.dealt(data) if entry in BOTH["Trios"]}, set(BOTH["Trios"]))

    def test_only_the_packs_the_user_picked_join(self):
        data = self.data(packs=["Actions & Poses/Kitchen", "Actions & Poses/Parades"])
        self.assertEqual(data["_joining"], ["Actions & Poses/Kitchen", "Actions & Poses/Parades"])
        self.assertEqual(set(self.dealt(data)), {*BOTH["Kitchen"], "A lifted onto a float by B, A handing C a flag"},
                         "one the request does not name joins too: the user put it there")

    def test_a_random_option_picks_among_the_scenes_poses_and_never_replaces_them(self):
        data = self.data(constraints="RANDOM: sometimes a counter | resting")
        self.assertLessEqual(set(self.dealt(data)), {*BOTH["Carrying"], *BOTH["Kitchen"]})

    def test_a_tagged_pack_is_used_as_it_is(self):
        data = self.data(REQUEST + " [Kitchen: rest]")
        self.assertNotIn("_joining", data)
        self.assertEqual(set(self.dealt(data)), {"A, B and C resting"})

    def test_no_pose_of_the_scene_leaves_the_choice_by_score(self):
        data = self.data()
        acts = [{**self.ACTS[0]}, {"who": ["waiter"], "act": "dripping", "to": ["cooks"]}]
        brief = self.brief(data, acts)
        chosen = validate_selection(catalog(), selection_of(data))
        self.assertEqual(actions.with_scene_packs(brief, catalog(), chosen), chosen)

    def test_a_selection_may_name_packs_that_join_and_drops_the_ones_that_are_gone(self):
        kitchen = "Actions & Poses/Kitchen"
        self.assertEqual(validate_selection(catalog(), {"packs": [kitchen], "joining": [kitchen, "A/Gone"]}),
                         {"packs": [kitchen], "joining": [kitchen]})
        self.assertEqual(validate_selection(catalog(), {"packs": [kitchen], "joining": []}), {"packs": [kitchen]})
        with self.assertRaises(CatalogError):
            validate_selection(catalog(), {"packs": [kitchen], "others": []})


class FixedDetailTests(Scenes, unittest.TestCase):
    def problem(self, prompt, rules=(), **changes):
        brief = self.brief(self.data(), **changes)
        return prompts.detail_problem(prompt, {**brief, "input": {**brief["input"], "rules": list(rules)}},
                                      {"direct": {"rules": list(rules)}})

    def test_a_prompt_without_a_fixed_detail_is_asked_again_with_the_users_words(self):
        self.assertIsNone(self.problem("A waiter in a soaked red scarf that drips on the floor."))
        self.assertIn("red scarf is dripping wet", self.problem("A waiter in a white shirt hands over a plate."))
        self.assertIn("rain outside", self.problem("A wet red scarf on a waiter.", rules=["rain outside"]))

    def test_every_part_of_a_rule_is_a_detail_of_its_own(self):
        said = self.problem("A waiter in a wet red scarf and blue boots.", rules=["blue boots, a gold watch"])
        self.assertIn('"a gold watch"', said)
        self.assertNotIn("boots", said)

    def test_only_what_the_user_wrote_counts_and_never_who_is_in_it(self):
        self.assertIsNone(self.problem("A room.", fixed="the waiter and the cooks; a marble floor"))

    def test_a_letter_left_in_as_the_word_a_names_nobody(self):
        scene = {"entry": "A lifted off the floor by B, A handing a plate to C"}
        self.assertIn('"a lifted off" names nobody', prompts.letter_problem("A side view of a lifted off the floor by a cook.", scene))
        self.assertIsNone(prompts.letter_problem("A side view of a waiter lifted off the floor, handing a plate to a cook.", scene))
        self.assertIsNone(prompts.letter_problem("A photograph of a hall.", {}))
        self.assertIsNone(prompts.letter_problem("A group of dancers in a hall.", {"entry": "A group of dancers holding hands"}))

    def test_a_missing_detail_gets_one_more_try_and_the_prompt_is_kept(self):
        data = {**self.data(), "amount": 1}
        brief, backend = self.brief(data), MockBackend()
        result, asked = self.run_scenes(data, brief), []

        def generate(instruction):
            asked.append(instruction.system_message)
            people = {"letters": {"A": "P1", "B": "P2", "C": "P3"}}
            return json.dumps({**people, "prompt": "A photograph of a waiter lifted high, handing a plate to a cook."})
        enter_context(self, patch.object(prompts, "create_backend", return_value=backend))
        enter_context(self, patch.object(backend, "generate", side_effect=generate))
        written = prompts.write_prompts({"backend": "mock"}, GoatedPrompterRequest(idea="dataset", planning_mode="Direct",
                                        director_preset="general_director"), brief, result["scenes"], progress=lambda _message: None)
        self.assertEqual(len(asked), 2)
        self.assertIn("leaves out what holds in every image", asked[1])
        self.assertTrue(written[0]["prompt"], "a prompt that only lacks a detail is still the user's to judge")


if __name__ == "__main__":
    unittest.main()
