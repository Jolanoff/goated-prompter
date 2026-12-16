"""Direct sets (v2/scenes/direct.py): every image is dealt its choices by code and written in one call, with no scene
writer. A selected Actions & Poses pack whose own words the request says is dealt whole, though none of its entries says
the request's words, unless the act's other words name some of its groups. The model is scripted: this checks what it
is asked and what code does with its answers, not how a live model writes."""

import json
import unittest
from unittest.mock import patch

from goated_prompter.backends.mock import MockBackend
from goated_prompter.contracts import GoatedPrompterRequest
from goated_prompter.features.dataset.v2 import prompts, scenes, understanding
from goated_prompter.features.dataset.v2.draft import default_dataset_draft
from goated_prompter.features.dataset.v2.scenes import actions
from goated_prompter.features.dataset.v2.scenes.direct import (ADULT_AGES, ADULT_RULE, DIRECT_RULES, EXAMPLES,
                                                               EXAMPLES_RULE, _pair_line, calls, direct_applies,
                                                               examples_section, named_line, named_triggers,
                                                               written_texts)
from goated_prompter.prompting.target_models import target_examples
from goated_prompter.features.dataset.v2.safety import child_place
from goated_prompter.features.dataset.v2.scenes.looks import natural_hair
from goated_prompter.features.dataset.v2.scenes.places import place_plan
from goated_prompter.features.vocabulary.catalog import load_catalog, with_parts
from goated_prompter.features.vocabulary.retrieval import groups_of
from tests.helpers import enter_context

PAIR = [{"label": "man", "gender": "male", "custom": "", "pronoun": "he", "count": 1},
        {"label": "woman", "gender": "female", "custom": "", "pronoun": "she", "count": 1}]
PACK = "Actions & Poses/Test-Dances"
NOTE = "A leads and B follows."
# Two kinds of dance, neither group nor entry saying the word of the requests below ("dancing"); the pack's own words do.
GROUPS = [{"name": "waltz", "words": ["ballroom"], "entries": ["A turning B under a raised arm", "A and B in a closed hold"]},
          {"name": "swing", "words": ["jive"], "entries": ["A spinning B out by one hand", "B leaning back over A's arm"]}]
WORDS = ["dancing"]


def answer(prompt, a="P1", b="P2"):
    return json.dumps({"letters": {"A": a, "B": b}, "prompt": prompt})


def catalog(words=WORDS):
    """The built-in catalog with one more pack of grouped entries for two people, with its own words."""
    found = load_catalog(user_root=False)
    entries = [entry for group in GROUPS for entry in group["entries"]]
    pack = {"id": PACK, "name": "Test Dances", "category": "Actions & Poses", "description": NOTE, "entries": entries,
            "people": {entry: 2 for entry in entries}, "groups": GROUPS, **({"words": list(words)} if words else {}),
            "source": "user"}
    return {**found, "packs": [*found["packs"], pack]}


class DirectSets(unittest.TestCase):
    def setUp(self):
        # calls: the writer's; told: the one call that says what happens in each image, whose answer is lines ("{}",
        # nothing usable, unless a test says so: the writer then works from the entries); words: the test pack's.
        self.calls, self.answers, self.told, self.lines, self.words = [], [], [], "{}", WORDS
        self.backend = MockBackend()
        enter_context(self, patch.object(self.backend, "generate", side_effect=self.generate))
        enter_context(self, patch.object(scenes, "create_backend", return_value=self.backend))
        enter_context(self, patch.object(prompts, "create_backend", return_value=self.backend))
        self.request = GoatedPrompterRequest(idea="dataset", planning_mode="Direct", director_preset="general_director")

    def generate(self, instruction):
        if instruction.diagnostic_stage == "dataset_v2:acts":
            self.told.append(instruction)
            return self.lines
        self.calls.append(instruction)
        return self.answers.pop(0) if self.answers else answer("A photograph of a man and a woman turning. He leads.")

    def brief(self, done_to="", action="dancing", **changes):
        data = {**default_dataset_draft(), "subject": f"a man and a woman {action}", "amount": 4, "seed": 7,
                "seed_mode": "fixed", "target": "Krea 2", **changes}
        value = {"summary": data["subject"], "fixed": "", "randomized": "", "must": [], "avoid": [], "characters":
                 [{**person, "triggers": [1] if data["triggers"] and person["label"] == "man" else []} for person in PAIR],
                 "kept": {"action": action}, "acts": [{"who": ["man", "woman"], "act": action, "to": []}],
                 "done_to": done_to}
        return understanding.validate_brief(understanding.apply_rules(understanding.recover(value), data, direct=True))

    def write_scenes(self, brief, packs=(PACK,)):
        return scenes.write_scenes({"backend": "mock"}, self.request, brief, vocabulary={"packs": list(packs)},
                                   catalog=catalog(self.words), progress=lambda _message: None)

    def write(self, brief, packs=(PACK,)):
        result = self.write_scenes(brief, packs)
        return result, prompts.write_prompts({"backend": "mock"}, self.request, brief, result["scenes"],
                                             progress=lambda _message: None)

    def test_the_groups_found_to_fit_are_dealt_though_no_entry_says_the_requests_word(self):
        result = self.write_scenes(self.brief())
        fitting = {entry for group in GROUPS for entry in group["entries"]}
        self.assertEqual({scene["entry"] for scene in result["scenes"]}, fitting, "each once before any comes again")
        self.assertEqual((self.calls, len(self.told)), ([], 1), "one call for what happens, none for a scene")
        self.assertTrue(result["complete"])
        self.assertNotIn("notes", result)
        for scene in result["scenes"]:
            self.assertEqual(scene["direct"]["note"], NOTE, "the pack says who A and B are")
            self.assertTrue(scene["direct"]["camera"], "the built-in cameras are dealt too")
            self.assertEqual(result["dealt"][scene["slot"]]["Actions & Poses"], scene["entry"])

    def test_one_call_writes_each_prompt_from_what_its_image_was_dealt(self):
        result, written = self.write(self.brief())
        self.assertEqual([call.diagnostic_stage for call in self.calls], ["dataset_v2:direct"] * 4)
        self.assertEqual([item["slot"] for item in written], [1, 2, 3, 4])
        self.assertTrue(all(item["trigger_ok"] and item["prompt"] for item in written))
        for call, scene in zip(self.calls, result["scenes"]):
            message = json.loads(call.user_message)
            self.assertEqual(message["request"], "a man and a woman dancing")
            self.assertEqual(message["image"]["entry"], scene["entry"])
            self.assertEqual([(row["id"], row["in the request"]) for row in message["understood"]["people"]],
                             [("P1", "man"), ("P2", "woman")])
            self.assertEqual(set(message["image"]["looks"]), {"P1", "P2"}, "what is dealt to a person names them by id")
            self.assertNotIn("earlier", message["image"], "an entry is its own arrangement")
        self.assertEqual(len({call.seed for call in self.calls}), 4, "each image samples with its own seed")

    def test_a_tagged_act_is_said_in_its_entrys_own_words_and_no_call_words_it_for_the_set(self):
        tagged = f"{PACK}#"
        brief = self.brief(action="", **{understanding.ACT_TAGGED: "Images of dances."})
        with patch.object(scenes, "catalog_for", side_effect=AssertionError("the test's own catalog is used")):
            result = scenes.write_scenes({"backend": "mock"}, self.request, brief, vocabulary={"packs": [tagged]},
                                         catalog=with_parts(catalog(self.words), [tagged]), progress=lambda _message: None)
        self.assertEqual(self.told, [])
        self.assertTrue(all(scene["entry"] and scene["direct"]["own_act"] for scene in result["scenes"]))
        prompts.write_prompts({"backend": "mock"}, self.request, brief, result["scenes"], progress=lambda _message: None)
        for call in self.calls:
            self.assertIn("the entry's own act as it says it", call.system_message)
            self.assertNotIn("own_act", json.loads(call.user_message)["image"], "only the app reads it")

    LOOKS = {number: {"man": "short brown hair with grey eyes and fair skin",
                      "woman": "long red hair with green eyes and tan skin"} for number in range(1, 9)}

    def test_one_call_says_what_happens_in_every_image_and_each_prompt_opens_with_its_line(self):
        parts = {"by": "P2", "verb": "spinning", "to": "P1", "where": "out by one hand", "name": "in a swing dance"}
        self.lines = json.dumps({str(number): parts for number in range(1, 5)})
        self.answers = [json.dumps({"prompt": "A photograph of two dancers. They turn."})] * 4
        with patch("goated_prompter.features.dataset.v2.scenes.policies.deal_looks", return_value=self.LOOKS):
            result, _ = self.write(self.brief(done_to="man"))
        self.assertEqual(len(self.told), 1, "one call for the whole set")
        asked = json.loads(self.told[0].user_message)
        self.assertEqual((asked["done to"], list(asked["images"])), ("P1", ["1", "2", "3", "4"]))
        self.assertEqual(asked["images"]["1"], {"pair": result["scenes"][0]["entry"], "note": NOTE, "under": next(
            group["name"] for group in GROUPS if result["scenes"][0]["entry"] in group["entries"])})
        self.assertEqual(result["scenes"][0]["actions"], "woman spinning man out by one hand in a swing dance", "shown by label")
        part = self.told[0].json_schema["properties"]["1"]["properties"]
        self.assertEqual((part["by"]["enum"], part["to"]["enum"]), (["P2"], ["P1"]), "the parts cannot be swapped")
        image = json.loads(self.calls[0].user_message)["image"]
        self.assertEqual(image["act"], "a woman spinning a man out by one hand in a swing dance")
        self.assertNotIn("entry", image, "its placements are never written out")
        self.assertEqual(list(self.calls[0].json_schema["properties"]), ["prompt"], "no letters left to name")
        self.assertIn("The first sentence is what kind of picture", self.calls[0].system_message)

    def test_a_line_that_is_missing_or_names_someone_by_a_letter_leaves_the_image_its_entry(self):
        for lines in ("not json", "[]", json.dumps({"1": "P1 dancing alone"}), json.dumps({"1": "P1 turning B, P2 watching"}),
                      json.dumps({"1": {"by": "P1", "verb": "turning", "to": "P1", "where": "", "name": ""}}),
                      json.dumps({"1": {"by": "P1", "verb": "turning", "to": "P2", "where": "", "name": ""}}),
                      json.dumps({"1": "P1 turning P2 while P3 watches"})):
            self.lines = lines
            self.calls.clear()
            self.write(self.brief(amount=1))
            self.assertEqual(list(self.calls[0].json_schema["properties"]), ["letters", "prompt"], lines)

    def test_without_an_entry_each_image_still_gets_a_moment_of_its_own(self):
        self.lines = json.dumps({"1": {"by": "P1", "verb": "dancing with", "to": "P2", "moment": "dipping P2"}, "2": "P1 and P2 walking hand in hand off the floor"})
        self.answers = [json.dumps({"prompt": "A photograph of two dancers. They turn."})] * 2
        self.words = ()
        self.write(self.brief(amount=2))
        self.assertEqual(json.loads(self.told[0].user_message)["images"], {"1": {"free": True}, "2": {"free": True}})
        self.assertIn("another one in every image", " ".join(self.told[0].system_message.split()))
        messages = [json.loads(call.user_message)["image"] for call in self.calls]
        self.assertEqual(messages[0]["act"], "a man dancing with a woman, dipping the woman")
        self.assertEqual(list(self.told[0].json_schema["properties"]["1"]["properties"]), ["by", "verb", "to", "moment"])
        self.assertNotIn("earlier", messages[1], "the moment is settled: no list to steer away from")

    def test_what_anyone_wears_is_left_to_the_request_and_the_writer(self):
        told = self.brief()
        adult = {**told, "path": "nsfw_character", "input": {**told["input"], "nsfw": True}}
        for brief in (told, adult):
            calls = list(self.written(brief))
            self.assertTrue(all("wears" not in json.loads(call.user_message)["image"] for call in calls))
            self.assertIn("say where their legs and feet are", " ".join(calls[0].system_message.split()),
                          "a body is drawn as far down as it is named")
        rules = " ".join((DIRECT_RULES + ADULT_RULE).split()).casefold()
        for word in ("garment", "clothing", "clothes", "undressed", "dressed"):
            self.assertNotIn(word, rules, "the set's own rules deal and ask for no clothing")
        self.assertIn("say a person wears or has bare, all of it or only some of it, holds exactly in every image", rules,
                      "only what the user says of it holds")

    def written(self, brief):
        self.calls.clear()
        self.write(brief)
        return {call.user_message: call for call in self.calls}.values()

    def test_the_things_the_act_is_done_with_reach_every_step(self):
        brief = self.brief(amount=1)
        brief["kept_words"] = {**brief["kept_words"], "objects": "a paper fan; a red scarf"}
        self.write(brief)
        self.assertEqual(json.loads(self.told[0].user_message)["things"], ["a paper fan", "a red scarf"])
        self.assertEqual(json.loads(self.calls[0].user_message)["image"]["things"], ["a paper fan", "a red scarf"])

    def test_the_parts_of_a_pair_make_one_plain_sentence(self):
        line = lambda **parts: _pair_line({"by": "P1", "verb": "lifting", "to": "P2", "where": "", "name": "", **parts})
        self.assertEqual(line(where="over his head", name="in a press lift"), "P1 lifting P2 over his head in a press lift")
        self.assertEqual(line(where="over his head with P2's arms out", name="in a press lift position"),
                         "P1 lifting P2 over his head in a press lift", "what explains the bodies is left out")
        self.assertEqual(line(verb="is lifting him", where="in a press lift", name="press lift"), "P1 lifting P2 in a press lift")
        self.assertEqual(line(where="over his head", name="press lift"), "P1 lifting P2 over his head, press lift")
        self.assertEqual(line(name="piggyback"), "P1 lifting P2 piggyback")
        self.assertEqual(line(), "", "an entry's position is lost: the prompt is written from the entry")
        both = {"by": "P1 and P2", "verb": "dancing salsa", "to": "", "moment": "P1 spinning P2"}
        self.assertEqual(_pair_line(both), "P1 and P2 dancing salsa, P1 spinning P2")
        self.assertEqual(_pair_line({**both, "to": "P2"}), "P1 and P2 dancing salsa, P1 spinning P2", "nobody does it to the other")
        self.assertEqual(line(to="P1"), "")
        self.assertEqual(line(moment="setting P2 down"), "P1 lifting P2, setting P2 down")
        self.assertEqual(_pair_line({"by": "P1", "verb": "reading", "moment": "turning a page"}), "P1 reading, turning a page")

    def test_a_line_names_each_person_once_as_new_and_then_as_known(self):
        self.assertEqual(named_line("P1 lifting P2, P2's arms around P1's neck", {"P1": "red-haired man", "P2": "old man"}),
                         "a red-haired man lifting an old man, the old man's arms around the red-haired man's neck")
        self.assertEqual(named_line("P1 and P2 dancing", {"P1": "Mara", "P2": ""}), "Mara and P2 dancing",
                         "a name of its own, and someone nothing tells apart left for the writer")

    def test_the_writer_names_who_the_letters_are_before_the_prompt(self):
        # A live set asked for the prompt alone swapped who does the act and who it is done to in half the images.
        self.answers = [answer("A photograph of two dancers.", a="P2", b="P1")]
        _, written = self.write(self.brief(amount=1))
        schema = self.calls[0].json_schema
        self.assertEqual(list(schema["properties"]), ["letters", "prompt"], "decided before the prompt")
        self.assertEqual(schema["properties"]["letters"]["properties"]["A"]["enum"], ["P1", "P2"])
        self.assertEqual(written[0]["letters"], {"A": "woman", "B": "man"}, "the people's own labels again")
        self.assertEqual(written[0]["prompt"], "A photograph of two dancers.")

    def test_code_gives_each_person_the_words_the_prompt_calls_them_by(self):
        cast = [{"label": label} for label in ("another man", "guide", "dancer 2", "woman")]
        looks = {"another man": "short brown hair with grey eyes and fair skin",
                 "dancer 2": "smooth shaved head and a goatee with brown eyes and tan skin"}
        brief = {"characters": [{**person, "triggers": []} for person in cast], "input": {"triggers": []}}
        self.assertEqual(calls(brief, looks), {"another man": "man", "guide": "guide", "dancer 2": "dancer", "woman": "woman"},
                         "nobody else is one, so the plain word is enough")
        two = {"characters": [{"label": label, "triggers": []} for label in ("another man", "man")], "input": {"triggers": []}}
        told = lambda first, second="smooth shaved head and a goatee with brown eyes": calls(
            two, {"another man": first, "man": second})
        self.assertEqual(told(looks["another man"]), {"another man": "brown-haired man", "man": "shaved-headed man"})
        self.assertEqual(told("wavy medium-length sandy blonde hair with grey eyes and fair skin")["another man"],
                         "blonde-haired man", "short enough to repeat")
        self.assertEqual(told("low-bun hair with grey eyes")["another man"], "man with low-bun hair")
        self.assertEqual(told("soft grey fur with green eyes")["another man"], "man with soft grey fur")
        fox = {"characters": [{"label": "fox", "kind": "animal", "gender": "female", "triggers": [1]}], "input": {"triggers": [
            {"text": "white-tipped tail", "kind": "character", "expand": "on", "start": False}]}}
        self.assertEqual(calls(fox, {}), {"fox": "fox"}, "a female fox is no woman")
        self.assertEqual(calls(self.triggered("clo21"), {"man": "short brown hair"})["man"], "clo21 man")

    def test_a_trigger_with_its_own_article_gets_no_second_one(self):
        self.assertEqual(named_line("P1 lifting P2, P2 waving", {"P1": "man", "P2": "a tall woman"}),
                         "a man lifting a tall woman, the tall woman waving")

    def test_whom_the_act_is_done_to_is_said_once_for_the_set_and_given_to_every_image(self):
        # Read anew for every image, a live writer gave it to the other person in three of ten.
        self.write(self.brief(done_to="woman"))
        for call in self.calls:
            self.assertEqual(json.loads(call.user_message)["understood"]["done to"], "P2")
            self.assertIn("P2 receives the act, so P2 is the letter it is done to", call.system_message)
        self.calls.clear()
        self.write(self.brief(done_to=""))
        self.assertNotIn("done to", json.loads(self.calls[0].user_message)["understood"], "everyone takes the same part")

    def test_one_act_is_shown_by_the_summary_never_joined_to_its_doer(self):
        brief = self.brief()
        passive = {**brief, "summary": "A woman is being helped by a man.",
                   "acts": [{"who": ["man"], "act": "being helped by a man", "to": ["woman"]}]}
        self.assertEqual(self.write_scenes(passive)["scenes"][0]["actions"], "A woman is being helped by a man.")

    def test_an_answer_out_of_shape_or_with_one_person_for_two_letters_is_asked_again_once(self):
        for broken in ("not json", answer("A photograph of two dancers.", a="P1", b="P1"),
                       answer("A photograph of P1 turning a dancer in red."),
                       answer("A photograph of a dancer turning B under a raised arm."),
                       answer("A photograph of a dancer under A's raised arm.")):
            self.calls.clear()
            self.answers = [broken, answer("A photograph of two dancers.")]
            _, written = self.write(self.brief(amount=1))
            self.assertEqual((len(self.calls), written[0]["prompt"]), (2, "A photograph of two dancers."))

    def test_a_pack_nothing_fits_is_reported_and_the_prompts_follow_the_request(self):
        self.words = ()
        result, _ = self.write(self.brief())
        self.assertIn("says this request's act for 2 people in its words", result["notes"][0])
        self.assertTrue(all("entry" not in scene for scene in result["scenes"]))
        earlier = [json.loads(call.user_message)["image"].get("earlier", []) for call in self.calls]
        self.assertEqual([len(items) for items in earlier], [0, 1, 2, 3], "without an entry the earlier openings are seen")
        solo = self.brief()
        solo = {**solo, "people": 1, "characters": solo["characters"][:1], "acts": []}
        self.assertIn("has an entry for one person", self.write_scenes(solo)["notes"][0])

    def test_other_targets_and_locked_parts_keep_the_scene_writer(self):
        self.assertTrue(direct_applies(self.brief(), False))
        self.assertFalse(direct_applies(self.brief(), True), "the user's own scene ideas")
        self.assertFalse(direct_applies(self.brief(target="Anima"), False))
        self.assertFalse(direct_applies(self.brief(consistency={"place": "locked"}), False))

    def triggered(self, text, expand="off"):
        return self.brief(amount=1, triggers=[{"text": text, "kind": "character", "expand": expand, "start": False}])

    def test_a_character_trigger_stands_on_its_own_person(self):
        brief = self.triggered("clo21")
        self.assertEqual(named_triggers(brief), {1: ("man", "clo21 man")})
        self.answers = [answer("A photograph of two dancers turning. They smile."),
                        answer("A photograph of a woman turned under a raised arm by a man in grey. He leads.")]
        _, written = self.write(brief)
        self.assertEqual(len(self.calls), 2, "asked once more when its person is not named")
        self.assertIn('must call P1 exactly "clo21 man"', self.calls[1].system_message)
        self.assertIn("by a clo21 man in grey", written[0]["prompt"], "code puts it on the label the writer used")
        self.assertNotIn("the app adds these exact texts", self.calls[0].system_message, "the writer writes this one")

    def test_a_trigger_that_already_names_a_person_is_their_whole_name(self):
        # A live prompt read "a tall man adult man": the trigger's own noun followed by the label.
        brief = self.triggered("tall red-haired man", expand="both")
        self.assertEqual(named_triggers(brief), {1: ("man", "tall red-haired man")})
        self.answers = [answer("A photograph of a tall red-haired man turning a woman under his arm. He leads.")]
        _, written = self.write(brief)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(written[0]["prompt"].count("man turning"), 1)
        self.assertTrue(written[0]["prompt"].startswith("A photograph"), "nothing is put in front of it")

    def test_what_an_entry_is_called_reaches_the_writer(self):
        # Entries that only place the bodies were written out limb by limb and their position never named.
        result, _ = self.write(self.brief())
        for call, scene in zip(self.calls, result["scenes"]):
            group = next(group["name"] for group in GROUPS if scene["entry"] in group["entries"])
            self.assertEqual(json.loads(call.user_message)["image"]["called"], group, "its group's name")
        named = {"packs": [{"category": "Actions & Poses", "entries": ["Dip: A holding B low", "A lifting B"]}]}
        self.assertEqual(actions.entry_names(named), {"Dip: A holding B low": "Dip"}, "its own name comes first")

    def test_a_meaning_only_note_describes_its_person_and_keeps_its_number(self):
        # Every live image with such a note failed: the prompt left its number out twice.
        brief = self.triggered("30 yo man with a scar", expand="on")
        brief["characters"][0]["label"] = "30 yo man with a scar"
        self.answers = [answer("A photograph of a man of 30, a scar on his chin, turning a woman. He leads.")]
        _, written = self.write(brief)
        person = json.loads(self.calls[0].user_message)["understood"]["people"][0]
        self.assertEqual((person["call"], person["described as"]), ("man", "30 yo man with a scar"))
        self.assertNotIn("in the request", person, "the note is given once")
        self.assertIn("keep every number it gives", " ".join(self.calls[0].system_message.split()))
        self.assertTrue(written[0]["trigger_ok"])
        self.assertEqual(len(self.calls), 1)

    def test_a_number_may_be_written_in_words_and_a_retry_never_loses_a_usable_prompt(self):
        for prompt, number, said in (("A twenty-two-year-old man.", "22", True), ("He is thirty.", "30", True),
                                     ("He is thirty-one.", "30", False), ("A man of 22.", "22", True),
                                     ("Room 122.", "22", False), ("Nineteen boats.", "19", True),
                                     ("A twenty-two-year-old.", "2", False), ("One hundred birds.", "1", False)):
            self.assertEqual(prompts._keeps_number(prompt, number), said, prompt)
        brief = self.triggered("30 yo red-haired man with a scar", expand="on")
        copied = "A photograph of a 30 yo red-haired man with a scar turning a woman. He leads."
        self.answers = [answer(copied), answer("A photograph of a man turning a woman. He leads.")]
        _, written = self.write(brief)
        self.assertEqual(len(self.calls), 2, "asked once for its own words")
        self.assertEqual(written[0]["prompt"], copied, "the second answer lost the number: the first one stays")
        person = json.loads(self.calls[0].user_message)["understood"]["people"][0]
        self.assertEqual(person["call"], "red-haired man")

    def test_a_capital_letter_that_is_no_person_is_left_alone(self):
        self.assertEqual(actions.entry_letters("A adjusting B's T-shirt by a U-shaped bar"), ["A", "B"])
        self.answers = [answer("A photograph of two dancers in Studio B, by platform B. A man leads.")]
        _, written = self.write(self.brief(amount=1))
        self.assertEqual(len(self.calls), 1, "a place's name is no letter of the entry")
        self.assertIn("Studio B", written[0]["prompt"])

    def test_an_answer_with_letters_that_are_no_ids_is_asked_again_not_a_crash(self):
        for letters in ({"A": ["P1"], "B": "P2"}, {"A": "P1", "B": "P9"}, {"A": "P1"}, "P1"):
            self.calls.clear()
            self.answers = [json.dumps({"letters": letters, "prompt": "A photograph of two dancers."}),
                            answer("A photograph of two dancers.")]
            _, written = self.write(self.brief(amount=1))
            self.assertEqual((len(self.calls), written[0]["trigger_ok"]), (2, True), letters)

    def test_two_people_never_share_a_name(self):
        brief = {"characters": [{"label": "man 1", "triggers": []}, {"label": "man 2", "triggers": []}], "input": {"triggers": []}}
        looks = {"man 1": "short brown hair with grey eyes and fair skin", "man 2": "short brown hair with blue eyes and tan skin"}
        self.assertEqual(calls(brief, looks), {"man 1": "brown-haired man with fair skin",
                                               "man 2": "brown-haired man with tan skin"})
        self.assertEqual(calls(brief, {}), {"man 1": "", "man 2": ""}, "nothing tells them apart: the writer gives a look")

    def test_a_first_answer_that_was_usable_stays_when_the_second_breaks_a_rule_too(self):
        texts = [{"text": "oldfilm style", "kind": "style", "expand": "off", "start": False}]
        first = "A photograph of a man turning a woman. He leads."
        self.answers = [answer(first), answer("A photograph of a room. The second man is there.")]
        _, written = self.write(self.brief(amount=1, triggers=texts))
        self.assertEqual(written[0]["prompt"], first + " oldfilm style")

    def test_an_adult_set_never_takes_place_where_children_belong(self):
        for place in ("bright playground with primary-colored equipment", "school restroom", "teenage bedroom", "toy room",
                      "nursery corner", "school corridor with lockers", "student bedroom with a desk"):
            self.assertTrue(child_place(place), place)
        for place in ("old-school weightlifting gym", "cooking school kitchen", "hotel suite", "college bar", "boxing gym"):
            self.assertIsNone(child_place(place), place)
        groups = [{"name": "playroom", "words": ["playroom"], "entries": ["sandbox with buckets"], "worlds": None, "selected": True},
                  {"name": "bedroom", "words": ["bedroom"], "entries": ["teenage bedroom", "hotel bedroom"], "worlds": None,
                   "selected": True}]
        adult = {**self.brief(), "path": "nsfw_character"}
        self.assertEqual([group["entries"] for group in place_plan(adult, groups)[0]], [["hotel bedroom"]])
        self.assertEqual(len(place_plan(self.brief(), groups)[0]), 2, "a safe set keeps them")
        self.answers = [answer("A photograph of two people dancing beside a playground.")] * 2
        brief = {**self.brief(amount=1), "path": "nsfw_character"}
        _, written = self.write({**brief, "input": {**brief["input"], "nsfw": True}})
        self.assertEqual((len(self.calls), written[0]["prompt"]), (2, ""))

    def test_everyone_in_an_adult_set_is_given_an_adult_age(self):
        # An adult described by build alone ("small and light") was once drawn as a child.
        brief = {**self.brief(amount=2), "path": "nsfw_character"}
        brief["input"] = {**brief["input"], "nsfw": True}
        self.write(brief)
        people = [json.loads(call.user_message)["understood"]["people"] for call in self.calls]
        self.assertTrue(all(person["age"] in ADULT_AGES for row in people for person in row))
        self.assertNotEqual(people[0][0]["age"], people[0][1]["age"])
        self.assertIn("grown adult", self.calls[0].system_message)
        self.calls.clear()
        told = {**brief, "characters": [{**brief["characters"][0], "appearance": "45 years old"}, brief["characters"][1]]}
        self.write(told)
        self.assertNotIn("age", json.loads(self.calls[0].user_message)["understood"]["people"][0], "the user gave one")
        self.calls.clear()
        self.write(self.brief(amount=1))
        self.assertNotIn("age", json.loads(self.calls[0].user_message)["understood"]["people"][0], "only in adult sets")

    def test_people_are_never_told_apart_by_order(self):
        self.answers = [answer("A photograph of two dancers. The second man leads."),
                        answer("A photograph of two dancers. The man in grey leads.")]
        _, written = self.write(self.brief(amount=1))
        self.assertIn('writes "The second man"', self.calls[1].system_message)
        self.assertIn("man in grey", written[0]["prompt"])

    def test_an_exact_text_is_worked_into_its_sentence_and_never_starts_the_prompt(self):
        texts = [{"text": "grey wool coat", "kind": "outfit", "expand": "off", "start": False},
                 {"text": "oldfilm style", "kind": "style", "expand": "off", "start": False},
                 {"text": "ohwx", "kind": "other", "expand": "off", "start": True}]
        brief = self.brief(amount=1, triggers=texts)
        self.assertEqual(written_texts(brief), {1: ("grey wool coat", "what P1 wears"),
                                                2: ("oldfilm style", "the picture's style, with the kind of picture it is")})
        self.answers = [answer("A photograph of two dancers. They turn."),
                        answer("A photograph in oldfilm style of two dancers. He wears a grey wool coat.")]
        _, written = self.write(brief)
        self.assertEqual(len(self.calls), 2, "asked again once when a text is left out")
        self.assertIn('"grey wool coat"; "oldfilm style"', self.calls[1].system_message)
        self.assertEqual(written[0]["prompt"],
                         "ohwx, A photograph in oldfilm style of two dancers. He wears a grey wool coat.")

    def test_an_act_left_out_of_the_opening_is_asked_for_once(self):
        brief = {**self.brief(amount=1), "path": "nsfw_character"}
        brief["input"] = {**brief["input"], "nsfw": True}
        self.answers = [answer("A photograph of two people in a room. They are close. The act follows.")] * 2
        with patch.object(prompts, "explicit_text", side_effect=lambda text: "dancing" in text or "act" in text):
            _, written = self.write(brief)
        self.assertEqual(len(self.calls), 2)
        self.assertIn("do not say the act", self.calls[1].system_message)
        self.assertTrue(written[0]["prompt"], "a soft opening never loses the image")

    def test_a_photograph_gets_no_hair_colour_nobody_is_born_with(self):
        look = "short wavy teal-dyed hair with green eyes and fair skin"
        self.assertEqual(natural_hair(look), "short wavy hair with green eyes and fair skin")
        self.assertEqual(natural_hair("mullet of mint green hair with grey eyes"), "mullet hair with grey eyes")
        self.assertEqual(natural_hair(look, "a dancer with teal hair"), look, "the user asked for it")
        self.assertEqual(natural_hair("clean-shaven head with blue eyes"), "clean-shaven head with blue eyes")
        dealt = {number: {"woman": look} for number in range(1, 5)}
        with patch("goated_prompter.features.dataset.v2.scenes.policies.deal_looks", return_value=dealt):
            photo = self.write_scenes(self.brief(style="Realistic"))["scenes"][0]
            drawn = self.write_scenes(self.brief(style="Anime"))["scenes"][0]
        self.assertNotIn("teal", photo["direct"]["looks"]["woman"])
        self.assertIn("teal", drawn["direct"]["looks"]["woman"])

    def test_a_prompt_of_an_adult_set_that_makes_someone_a_minor_is_never_shown(self):
        brief = {**self.brief(amount=1), "path": "nsfw_character"}
        brief["input"] = {**brief["input"], "nsfw": True}
        self.answers = [answer("A photograph of a man and a teen dancing. He leads.")] * 2
        _, written = self.write(brief)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(written[0]["prompt"], "")
        self.assertIn("younger than 18", written[0]["error"])

    def test_the_acts_other_words_narrow_a_chosen_pack_to_the_groups_they_name(self):
        result = self.write_scenes(self.brief(action="dancing a waltz"))
        self.assertEqual({scene["entry"] for scene in result["scenes"]}, set(GROUPS[0]["entries"]))
        result = self.write_scenes(self.brief(action="dancing happily"))
        self.assertEqual({scene["entry"] for scene in result["scenes"]},
                         {entry for group in GROUPS for entry in group["entries"]},
                         "words that name no group leave the whole pack")
        groups = [{**group, "words": ["dancing close"] if group["name"] == "waltz" else group["words"]}
                  for group in groups_of(catalog(), "Actions & Poses", {"packs": [PACK]})]
        self.assertEqual([group["name"] for group in actions.action_plan(self.brief(action="dancing close"), groups,
                                                                         covered=frozenset({"danc"}))], ["waltz"],
                         "a group's words of several words count whole, the pack's own among them")

    def test_a_pack_whose_words_list_several_acts_deals_only_the_groups_that_say_the_requests_act(self):
        groups = [{**group, "words": [*group["words"], "dancing"] if group["name"] == "swing" else group["words"]}
                  for group in groups_of(catalog(), "Actions & Poses", {"packs": [PACK]})]
        found = actions.action_plan(self.brief(), groups, covered=frozenset({"danc"}))
        self.assertEqual([group["name"] for group in found], ["swing"],
                         "the act said by the pack's words and by one group's own words too picks that group")
        self.assertEqual(found[0]["entries"], GROUPS[1]["entries"], "a named group keeps every entry")
        self.assertEqual([group["name"] for group in actions.action_plan(self.brief(action="dances"), groups,
                                                                         covered=frozenset({"danc"}))], ["swing"],
                         "another form of the act's word names the group too")

    def test_one_act_split_into_what_the_same_people_do_and_how_is_dealt_from_the_group_it_names(self):
        # A live brief read "having sex. riding." as two acts of the same two people, and nothing was dealt.
        groups = [{**group, "words": ["waltz"] if group["name"] == "waltz" else group["words"]}
                  for group in groups_of(catalog(), "Actions & Poses", {"packs": [PACK]})]
        acts = lambda *pairs: [{"who": who, "act": act, "to": []} for who, act in pairs]
        both, one = ["man", "woman"], ["woman", "man"]
        base = self.brief()
        brief = {**base, "input": {**base["input"], "request": "a man and a woman dancing. waltz."},
                 "acts": acts((both, "dancing"), (one, "waltz"))}
        self.assertEqual(actions.position_act(brief, groups, frozenset({"danc"})), brief["acts"][1])
        self.assertIsNone(actions.position_act({**base, "acts": brief["acts"]}, groups, frozenset({"danc"})),
                          "a word the request never says names no group")
        self.assertIsNone(actions.position_act({**brief, "acts": acts((both, "reading"), (one, "waltz"))}, groups,
                                               frozenset({"danc"})), "an act the packs' words do not say stays its own")
        notes = {**brief, "input": {**brief["input"], "request": "a man and a woman reading dance notes and waltzing"},
                 "acts": acts((both, "reading dance notes"), (one, "waltzing"))}
        self.assertIsNone(actions.position_act(notes, groups, frozenset({"danc"})),
                          "one of its words said by the packs' words is not the packs' act")
        self.assertIsNone(actions.position_act({**brief, "acts": acts((both, "dancing"), (["man"], "waltz"))}, groups,
                                               frozenset({"danc"})), "acts of different people stay separate")
        self.assertIsNone(actions.position_act(brief, groups, None), "without packs chosen by their words")

    def test_the_acts_own_words_add_to_the_kept_action(self):
        groups = [{**group, "words": ["waltz"] if group["name"] == "waltz" else group["words"]}
                  for group in groups_of(catalog(), "Actions & Poses", {"packs": [PACK]})]
        base = self.brief()
        brief = {**base, "input": {**base["input"], "request": "a man and a woman dancing a waltz"},
                 "acts": [{"who": ["man", "woman"], "act": "dancing, waltz", "to": []}]}
        self.assertEqual([group["name"] for group in actions.action_plan(brief, groups, covered=frozenset({"danc"}))],
                         ["waltz"], "a kept \"dancing\" never hides the act's \"waltz\"")
        self.assertEqual(len(actions.action_plan({**brief, "input": base["input"]}, groups, covered=frozenset({"danc"}))),
                         2, "an act word the request never says adds nothing: the whole pack, as before")

    def test_without_its_packs_words_a_set_still_needs_the_acts_own_words(self):
        groups = groups_of(catalog(), "Actions & Poses", {"packs": [PACK]})
        self.assertEqual(actions.action_plan(self.brief(), groups), [], "no group or entry says the act's word")
        self.assertEqual([group["name"] for group in actions.action_plan(self.brief(action="dancing a waltz"), groups)],
                         ["waltz"])

    def test_a_direct_set_reads_its_act_when_no_action_words_were_kept(self):
        groups = groups_of(catalog(), "Actions & Poses", {"packs": [PACK]})
        brief = {**self.brief(action="dancing a waltz"), "kept_words": {}}
        self.assertEqual([group["name"] for group in actions.action_plan(brief, groups, said_act=True)], ["waltz"])
        self.assertEqual(len(actions.action_plan(brief, groups)), 2, "a set the scene writer writes keeps its rule")
        unsaid = {**brief, "acts": [], "kept_words": {"subject": "a man and a woman dancing a waltz", "place": "a hall"},
                  "input": {**brief["input"], "request": "a man and a woman dancing a waltz in a hall"}}
        self.assertEqual([group["name"] for group in actions.action_plan(unsaid, groups, said_act=True)], ["waltz"],
                         "an act kept only inside the subject's words is still the request's act")
        reading = {**unsaid, "input": {**brief["input"], "request": "a man and a woman reading in a hall"}}
        self.assertEqual(actions.action_plan(reading, groups, said_act=True), [], "never a pack of other acts")
        open_act = {**unsaid, "input": {**brief["input"], "request": "a man and a woman in a hall"}}
        self.assertEqual(len(actions.action_plan(open_act, groups, said_act=True)), 2, "an open act takes any entry")

    def test_the_rules_box_gives_each_image_its_own_rules_and_entries(self):
        brief = self.brief(constraints="MUST: a red scarf\nRANDOM: ballroom | jive\nNEVER: rain")
        result, _ = self.write(brief)
        options = [scene["direct"]["rules"][1] for scene in result["scenes"]]
        self.assertEqual(sorted(options), ["ballroom", "ballroom", "jive", "jive"], "shared out evenly")
        for scene, option in zip(result["scenes"], options):
            self.assertEqual((scene["direct"]["rules"][0], scene["direct"]["never"]), ("a red scarf", ["rain"]))
            self.assertIn(scene["entry"], GROUPS[0 if option == "ballroom" else 1]["entries"], "its option names its group")
        for call in self.calls:
            message = json.loads(call.user_message)
            self.assertNotIn("rules", message, "never the whole box: a writer copied its lines")
            self.assertEqual(len(message["image"]["rules"]), 2)
        self.assertIn("rules", json.loads(self.told[0].user_message)["images"]["1"])

    def test_a_random_option_finds_its_group_though_the_requests_words_left_it_out(self):
        result = self.write_scenes(self.brief(action="dancing a waltz", constraints="RANDOM: ballroom | jive"))
        for scene in result["scenes"]:
            group = 0 if scene["direct"]["rules"][0] == "ballroom" else 1
            self.assertIn(scene["entry"], GROUPS[group]["entries"], "the act's words chose only the waltz")

    def test_a_never_line_takes_out_the_group_it_names(self):
        result = self.write_scenes(self.brief(constraints="NEVER: jive"))
        self.assertTrue({scene["entry"] for scene in result["scenes"]} <= set(GROUPS[0]["entries"]))

    def test_a_version_22_brief_keeps_its_stored_groups(self):
        saved = {**self.brief(), "version": 22, "action_groups": [{"pack": PACK, "group": "waltz"}]}
        self.assertEqual(understanding.validate_brief(saved)["action_groups"], [{"pack": PACK, "group": "waltz"}])
        self.assertNotIn("action_groups", self.brief(), "a new brief has none")

    def test_the_writer_is_given_the_sets_content_rule_and_no_list_of_acts(self):
        self.write(self.brief(amount=1))
        self.assertIn("not adult content", self.calls[0].system_message)
        self.assertNotIn("adult set", self.calls[0].system_message)

    def test_each_image_is_shown_a_few_of_the_targets_worked_prompts_picked_by_its_own_seed(self):
        self.write(self.brief())
        examples = target_examples("Krea 2")
        shown = [tuple(example for example in examples if example in call.system_message) for call in self.calls]
        self.assertTrue(all(EXAMPLES_RULE in call.system_message for call in self.calls))
        self.assertEqual({len(pair) for pair in shown}, {EXAMPLES})
        self.assertGreater(len(set(shown)), 1, "the images of a set are not all shown the same examples")
        self.assertEqual(examples_section("Krea 2", 3), examples_section("Krea 2", 3), "the same seed shows the same ones")
        self.assertEqual(examples_section("Z-Image", 3), "", "a target without worked prompts gets no section")


class PackWords(unittest.TestCase):
    DATA = {**default_dataset_draft(), "subject": "a man and a woman dancing"}

    def test_the_requests_words_that_say_a_packs_words_are_what_chose_it(self):
        self.assertEqual(actions.pack_cover(catalog(), [PACK], "a man and a woman dancing"), {"danc"})
        self.assertEqual(actions.pack_cover(catalog(), [PACK], "they do test dances"), {"test", "danc"},
                         "its name counts as its words")
        self.assertIsNone(actions.pack_cover(catalog(), [PACK], "a man and a woman reading"))
        self.assertIsNone(actions.pack_cover(catalog(), [], "a man and a woman dancing"), "a pack the run does not use")

    def test_understanding_asks_who_receives_the_act_only_for_a_direct_set(self):
        direct, plain = understanding.instruction(self.DATA, direct=True), understanding.instruction(self.DATA)
        self.assertIn("done_to", direct.json_schema["required"])
        self.assertNotIn("done_to", plain.system_message + json.dumps(plain.json_schema),
                         "a set the scene writer writes is asked nothing new")
        for asked in (direct, plain):
            self.assertNotIn("fitting_groups", asked.system_message + json.dumps(asked.json_schema),
                             "no model picks the packs' groups")
            self.assertNotIn("action_groups", asked.user_message)

    def test_the_one_the_act_is_done_to_is_one_of_the_briefs_people(self):
        items = [{"label": "Man", "count": 1}, {"label": "guards", "count": 2}]
        people = [{"label": label} for label in ("man", "guard 1", "guard 2")]
        self.assertEqual(understanding.receiver("man", items, people), "man")
        self.assertEqual(understanding.receiver("guards", items, people), "", "several: nobody in particular")
        self.assertEqual(understanding.receiver("someone else", items, people), "")
        self.assertEqual(understanding.receiver("man", items[:1], people[:1]), "", "nobody else is there to do it")

    def test_a_character_trigger_goes_to_the_person_the_request_is_about(self):
        trigger = {"text": "clo21", "kind": "character", "expand": "off", "start": False}
        self.assertIn("the\nperson it names first", understanding.instruction({**self.DATA, "triggers": [trigger]}).system_message)
        self.assertNotIn("person it names first", understanding.instruction(self.DATA).system_message)


if __name__ == "__main__":
    unittest.main()
