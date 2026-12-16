"""The vocabulary library: Core's three files, the registered category folders and their packs (catalog.py)."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from tests.helpers import enter_context

from goated_prompter.features.vocabulary import catalog
from goated_prompter.features.vocabulary.catalog import (CatalogError, catalog_for, import_pack, load_catalog, record,
                                                         selected_vocabulary, validate_selection, vocabulary_prompt)

CATEGORIES = ["Subjects", "Actions & Poses", "Spaces", "Objects & Props", "Expressions", "Clothing", "Mood & Tone",
              "Lighting", "Camera & Composition", "Effects & Atmosphere"]


def isolate_imports(case):
    """Point the imported-pack folder at an empty temporary one, so the user's own data/vocabulary never counts."""
    folder = Path(tempfile.mkdtemp())
    case.addCleanup(shutil.rmtree, folder, True)
    enter_context(case, patch.object(catalog, "USER_ROOT", folder))
    return folder


class Bundled(unittest.TestCase):
    def setUp(self):
        isolate_imports(self)

    def test_core_registers_the_ten_categories_with_definitions_and_instructions(self):
        loaded = load_catalog()
        self.assertEqual(loaded["problems"], [])
        self.assertEqual([row["id"] for row in loaded["categories"]], CATEGORIES)
        for row in loaded["categories"]:
            # A renamed category keeps its folder, so pack ids (and saved selections) stay the same.
            self.assertEqual(row["folder"], "Objects" if row["id"] == "Objects & Props" else row["id"])
            self.assertTrue(row["description"] and row["use_when"])
            self.assertRegex(row["tag_words"], r"^an? [a-z ]+$", "a tagged pack is read as these words")
            self.assertTrue(row["instruction"].startswith(f"{row['id']} provides vocabulary"), row["instruction"])
            self.assertNotIn("{", row["instruction"])

    def test_camera_vocabulary_is_turned_into_what_the_image_shows(self):
        camera = next(row for row in load_catalog()["categories"] if row["id"] == "Camera & Composition")
        self.assertIn("Turn an entry into what the image shows", camera["instruction"])
        self.assertIn("never a reason to cut a person of the cast down to a body part", camera["instruction"])

    def test_core_is_exactly_three_files(self):
        self.assertEqual(sorted(path.name for path in (catalog.ROOT / "core").iterdir()),
                         ["category_definitions.json", "prompt_instructions.json", "scene_category_registry.json"])

    def test_every_starter_pack_loads_whole_from_its_own_folder(self):
        loaded = load_catalog(user_root=False)
        self.assertEqual((len(loaded["packs"]), loaded["problems"]), (59, []))
        folders = {row["folder"]: row["id"] for row in loaded["categories"]}
        packs = {pack["id"]: pack for pack in loaded["packs"]}
        for path in sorted(catalog.ROOT.glob("*/*.json")):
            if path.parent.name == "core":
                continue
            ident = f"{path.parent.name}/{path.stem}"
            with self.subTest(pack=ident):
                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(data["category"], folders[path.parent.name])
                self.assertNotIn("always", data, "no pack is used without being picked, tagged or found")
                rows = [entry for group in data["groups"] for entry in group["entries"]] if "groups" in data else data["entries"]
                entries = [row["text"] if isinstance(row, dict) else row for row in rows]
                self.assertEqual(packs[ident]["entries"], entries, "nothing dropped or cut")
                self.assertEqual(len({entry.casefold() for entry in entries}), len(entries))
                self.assertNotIn("[", "".join(entries), "no entry waits for another pack to complete it")
        names = {pack["id"]: pack["name"] for pack in loaded["packs"]}
        self.assertEqual(names["Spaces/Sci-Fi"], "Sci-Fi")
        self.assertEqual(names["Actions & Poses/Solo-Activities"], "Solo Activities")


class Library(unittest.TestCase):
    """A synthetic library copied from the bundled Core."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        shutil.copytree(catalog.ROOT / "core", self.root / "core")
        self.user = isolate_imports(self)

    def pack(self, folder, stem, content):
        (self.root / folder).mkdir(parents=True, exist_ok=True)
        (self.root / folder / f"{stem}.json").write_text(content if isinstance(content, str) else json.dumps(content), "utf-8")

    def core(self, name, change):
        path = self.root / "core" / name
        path.write_text(json.dumps(change(json.loads(path.read_text(encoding="utf-8")))), "utf-8")

    def test_a_new_pack_needs_only_its_file(self):
        self.pack("Actions & Poses", "Dragon-Poses", {"name": "Dragon Poses", "category": "Actions & Poses",
                                                        "entries": ["wings fully extended", "perched on a cliff"]})
        packs = load_catalog(self.root)["packs"]
        self.assertEqual([(pack["id"], pack["category"]) for pack in packs], [("Actions & Poses/Dragon-Poses", "Actions & Poses")])
        groups = selected_vocabulary(load_catalog(self.root), {"packs": ["Actions & Poses/Dragon-Poses"]})
        self.assertEqual(groups[0]["category"], "Actions & Poses")

    def test_an_imported_pack_is_saved_in_its_category_folder_and_listed_after_the_built_in_ones(self):
        self.pack("Spaces", "Fantasy", {"name": "Fantasy", "category": "Spaces", "entries": ["floating castle"]})
        text = json.dumps({"name": "My Rooftops", "category": "Spaces", "entries": ["rooftop bar", "rooftop bar", "water tower"]})
        pack = import_pack("my rooftops.json", text, self.root)
        self.assertEqual((pack["id"], pack["source"], pack["entries"]),
                         ("data/Spaces/my-rooftops", "imported", ["rooftop bar", "water tower"]))
        self.assertTrue((self.user / "Spaces" / "my-rooftops.json").is_file())
        packs = load_catalog(self.root)["packs"]
        self.assertEqual([item["id"] for item in packs], ["Spaces/Fantasy", "data/Spaces/my-rooftops"])
        replaced = import_pack("my rooftops.json", json.dumps({"name": "My Rooftops", "category": "Spaces",
                                                                "entries": ["sky garden"]}), self.root)
        self.assertEqual(replaced["entries"], ["sky garden"], "importing the same file again replaces it")
        groups = selected_vocabulary(load_catalog(self.root), {"packs": ["data/Spaces/my-rooftops"]})
        self.assertEqual(groups[0]["packs"][0]["entries"], ["sky garden"])

    def test_a_pack_may_carry_its_authors_description(self):
        self.pack("Objects", "Paint", {"name": "Paint", "category": "Objects & Props",
                                       "description": "Paint marks for painterly scenes; entries name the colour.",
                                       "entries": ["red paint splash"]})
        self.pack("Objects", "Plain", {"name": "Plain", "category": "Objects & Props", "entries": ["mug"]})
        packs = {pack["name"]: pack for pack in load_catalog(self.root)["packs"]}
        self.assertEqual(packs["Paint"]["description"], "Paint marks for painterly scenes; entries name the colour.")
        self.assertEqual(packs["Plain"]["description"], "", "a pack without a description still loads")
        saved = import_pack("paint.json", json.dumps({"name": "Paint", "category": "Objects & Props",
                                                      "description": "  Paint   marks. ", "entries": ["a"]}), self.root)
        self.assertEqual(saved["description"], "Paint marks.")
        stored = json.loads((self.user / "Objects" / "paint.json").read_text(encoding="utf-8"))
        self.assertEqual(list(stored), ["name", "category", "description", "entries"])
        for bad in ("", 7, "x" * 301):
            with self.subTest(description=bad), self.assertRaisesRegex(ValueError, "description"):
                import_pack("bad.json", json.dumps({"name": "X", "category": "Spaces", "description": bad, "entries": ["a"]}),
                            self.root)

    def test_a_description_stays_with_its_own_entries_in_the_prompt(self):
        groups = [{"category": "Objects & Props", "instruction": "Objects & Props provides vocabulary.",
                   "packs": [{"name": "Plain", "description": "", "entries": ["mug", "paint splash"]},
                             {"name": "Paint", "description": "for painterly scenes", "entries": ["paint splash", "brush"]}]}]
        text = vocabulary_prompt(groups)
        self.assertIn('Available vocabulary:\nPack "Paint" (its author\'s note: for painterly scenes):\npaint splash\nbrush\n'
                      'Pack "Plain":\nmug', text)
        self.assertEqual(text.count("paint splash"), 1, "an entry in two packs is listed once")
        self.assertNotIn("Pack ", vocabulary_prompt([{**groups[0], "packs": [groups[0]["packs"][0]]}]),
                         "without descriptions the list stays plain")

    def test_an_import_is_checked_before_anything_is_saved(self):
        for text, problem in (("{ not json", "not valid JSON"),
                              (json.dumps({"name": "X", "category": "Nowhere", "entries": ["a"]}), "not a vocabulary category"),
                              (json.dumps({"name": "X", "category": "Spaces", "entries": []}), "entries must be"),
                              (json.dumps({"name": "X", "category": "Spaces", "entries": ["a"], "extra": 1}), "exactly")):
            with self.subTest(problem=problem), self.assertRaisesRegex(ValueError, problem):
                import_pack("pack.json", text, self.root)
        self.assertFalse(any(self.user.rglob("*.json")))

    def test_a_broken_imported_file_is_a_problem_named_with_its_folder(self):
        (self.user / "Spaces").mkdir(parents=True)
        (self.user / "Spaces" / "Broken.json").write_text("{ not json", "utf-8")
        self.assertEqual([row["file"] for row in load_catalog(self.root)["problems"]], ["data/Spaces/Broken.json"])

    def test_a_new_category_needs_only_core_entries_and_its_folder(self):
        name = "Materials & Textures"
        self.core("category_definitions.json", lambda rows: rows + [{"category": name, "description": "Surfaces.", "use_when": "Always."}])
        self.core("prompt_instructions.json", lambda rows: rows + [{"category": name, "prompt_text": "{Materials & Textures} gives surfaces."}])
        self.core("scene_category_registry.json", lambda data: {"categories": data["categories"] + [{"category": name, "folder": name}]})
        self.pack(name, "Metals", {"name": "Metals", "category": name, "entries": ["brushed steel"]})
        loaded = load_catalog(self.root)
        self.assertEqual(loaded["categories"][-1]["instruction"], "Materials & Textures gives surfaces.")
        self.assertEqual(loaded["packs"][0]["id"], f"{name}/Metals")
        self.assertIn("Materials & Textures\nCore instruction:\nMaterials & Textures gives surfaces.",
                      vocabulary_prompt(selected_vocabulary(loaded, {"packs": [f"{name}/Metals"]})))

    def test_an_invalid_pack_is_reported_and_never_breaks_the_others(self):
        self.pack("Spaces", "Good", {"name": "Good", "category": "Spaces", "entries": ["attic"]})
        broken = {
            "Not-Json": "{ nope",
            "Extra-Key": {"name": "X", "category": "Spaces", "entries": ["a"], "tags": ["x"]},
            "Wrong-Category": {"name": "X", "category": "Lighting", "entries": ["a"]},
            "No-Entries": {"name": "X", "category": "Spaces", "entries": []},
            "Object-Entry": {"name": "X", "category": "Spaces", "entries": [{"name": "a"}]},
        }
        for stem, content in broken.items():
            self.pack("Spaces", stem, content)
        self.pack("Unregistered", "Stray", {"name": "Stray", "category": "Unregistered", "entries": ["a"]})
        loaded = load_catalog(self.root)
        self.assertEqual([pack["id"] for pack in loaded["packs"]], ["Spaces/Good"], "unregistered folders are not read")
        self.assertEqual(sorted(row["file"] for row in loaded["problems"]), sorted(f"Spaces/{stem}.json" for stem in broken))

    def test_oversized_files_are_problems(self):
        self.pack("Spaces", "Big", {"name": "Big", "category": "Spaces", "entries": ["a" * 200]})
        with patch.object(catalog, "MAX_FILE_BYTES", 100):
            loaded = load_catalog(self.root)
        self.assertIn("larger than", loaded["problems"][0]["problem"])

    def test_a_category_missing_from_definitions_or_instructions_is_reported(self):
        self.core("prompt_instructions.json", lambda rows: [row for row in rows if row["category"] != "Lighting"])
        loaded = load_catalog(self.root)
        self.assertEqual(loaded["problems"], [{"file": "core/prompt_instructions.json", "problem": 'no entry for the category "Lighting"'}])
        self.assertIn("Lighting", [row["id"] for row in loaded["categories"]])

    def test_a_run_without_packs_reads_no_pack_folder(self):
        with patch.object(catalog, "load_catalog", side_effect=AssertionError("no pack folder may be read")):
            empty = catalog_for({"packs": []}, self.root)
        self.assertEqual(empty["packs"], [])
        self.assertEqual(len(empty["categories"]), 10)

    def test_a_pack_may_say_how_many_people_its_entries_need(self):
        self.pack("Actions & Poses", "Pairs", {"name": "Pairs", "category": "Actions & Poses", "people": 2,
                                               "entries": ["two people dancing", {"text": "the person bowing", "people": 1}]})
        self.pack("Actions & Poses", "Mixed", {"name": "Mixed", "category": "Actions & Poses",
                                               "entries": ["a person waving", {"text": "a group of three posing", "people": 3}]})
        self.pack("Actions & Poses", "Plain", {"name": "Plain", "category": "Actions & Poses", "entries": ["a person sitting"]})
        packs = {pack["name"]: pack for pack in load_catalog(self.root)["packs"]}
        self.assertEqual(packs["Pairs"]["entries"], ["two people dancing", "the person bowing"], "entries stay texts")
        self.assertEqual(packs["Pairs"]["people"], {"two people dancing": 2, "the person bowing": 1})
        self.assertEqual(packs["Mixed"]["people"], {"a group of three posing": 3}, "an entry without a count gives none")
        self.assertNotIn("people", packs["Plain"], "a pack of plain texts is unchanged")
        groups = selected_vocabulary(load_catalog(self.root), {"packs": ["Actions & Poses/Mixed", "Actions & Poses/Plain"]})
        self.assertEqual([pack.get("people") for pack in groups[0]["packs"]], [{"a group of three posing": 3}, None])
        text = json.dumps({"name": "Pairs", "category": "Actions & Poses", "people": 2,
                           "entries": ["two people dancing", {"text": "the person bowing", "people": 1},
                                       {"text": "two people bowing", "people": 2}]})
        saved = import_pack("pairs.json", text, self.root)
        self.assertEqual(saved["people"], {"two people dancing": 2, "the person bowing": 1, "two people bowing": 2})
        stored = json.loads((self.user / "Actions & Poses" / "pairs.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["people"], 2)
        self.assertEqual(stored["entries"], ["two people dancing", {"text": "the person bowing", "people": 1},
                                             "two people bowing"], "saved as written, the pack's count once")
        for bad, problem in ((0, "people"), ("2", "people"), (21, "people"), (True, "people")):
            with self.subTest(people=bad), self.assertRaisesRegex(ValueError, problem):
                import_pack("bad.json", json.dumps({"name": "X", "category": "Spaces", "people": bad, "entries": ["a"]}),
                            self.root)
        for entry in ({"text": "a", "people": 0}, {"text": "a", "extra": 1}, {"people": 2}, {"text": ""}):
            with self.subTest(entry=entry), self.assertRaisesRegex(ValueError, "entries"):
                import_pack("bad.json", json.dumps({"name": "X", "category": "Spaces", "entries": [entry]}), self.root)

    def test_a_pack_may_hold_groups_with_their_words(self):
        data = {"name": "Places", "category": "Spaces", "always": True,
                "groups": [{"group": "bedroom", "words": ["His Room", "my room", "his room"], "adult_default": True,
                            "worlds": ["everyday", "fantasy", "everyday"], "entries": ["bedroom with a window", "attic bedroom"]},
                           {"group": "garden", "words": ["gardening"], "shapes": ["wide", "square", "wide"],
                            "entries": ["a garden"]}]}
        name, category, entries, description, people, groups, always, words = catalog._checked(data)
        self.assertEqual(entries, ["bedroom with a window", "attic bedroom", "a garden"], "the pack's entries are its groups'")
        self.assertEqual(groups, [{"name": "bedroom", "words": ["his room", "my room"], "adult_default": True,
                                   "worlds": ["everyday", "fantasy"], "entries": ["bedroom with a window", "attic bedroom"]},
                                  {"name": "garden", "words": ["gardening"], "shapes": ["wide", "square"],
                                   "entries": ["a garden"]}])
        self.assertTrue(always, "read and kept, and nothing more: every pack here is one to choose")
        self.assertEqual(words, [], "a pack without words of its own")
        saved = import_pack("places.json", json.dumps({**data, "always": False}), self.root)
        self.assertEqual((saved["entries"], saved["groups"]), (entries, groups), "an import keeps its groups")
        self.assertNotIn("words", saved)

    def test_the_editor_saves_one_of_the_users_own_packs_in_place(self):
        data = {"name": "Rooms", "category": "Spaces", "people": 2,
                "groups": [{"group": "attic", "words": ["attic"], "entries": ["attic bedroom", {"text": "attic hall", "people": 3}]}]}
        ident = import_pack("rooms.json", json.dumps(data), self.root)["id"]
        stored = catalog.pack_file(ident, self.root)
        self.assertEqual(stored, data, "the editor gets the file as it is, per-entry counts included")
        edited = {**stored, "words": ["indoors"], "groups": [{**stored["groups"][0], "entries": [*stored["groups"][0]["entries"], "attic stairs"]}]}
        saved = catalog.save_pack(ident, edited, self.root)
        self.assertEqual((saved["id"], saved["words"], saved["people"]["attic hall"], saved["people"]["attic stairs"]),
                         (ident, ["indoors"], 3, 2))
        self.assertEqual(catalog.pack_file(ident, self.root)["words"], ["indoors"])

    def test_the_editor_never_writes_a_built_in_pack_or_anything_outside_the_users_packs(self):
        ident = import_pack("rooms.json", json.dumps({"name": "Rooms", "category": "Spaces", "entries": ["a hall"]}),
                            self.root)["id"]
        for wrong in ("Spaces/Fantasy", "data/Spaces/../rooms", "data/Nowhere/rooms", "data/Spaces/missing", ""):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                catalog.save_pack(wrong, {"name": "X", "category": "Spaces", "entries": ["a"]}, self.root)
        with self.assertRaisesRegex(ValueError, "stays in its category"):
            catalog.save_pack(ident, {"name": "Rooms", "category": "Lighting", "entries": ["a hall"]}, self.root)
        with self.assertRaises(ValueError):
            catalog.save_pack(ident, {"name": "Rooms", "category": "Spaces", "entries": []}, self.root)
        self.assertEqual(catalog.pack_file(ident, self.root)["entries"], ["a hall"], "a broken edit changes nothing")

    def test_a_pack_may_give_the_words_a_request_uses_for_all_of_it(self):
        data = {"name": "Rooms", "category": "Spaces", "words": ["Indoors", "a quiet room", "indoors"],
                "entries": ["attic bedroom"]}
        self.assertEqual(catalog._checked(data)[7], ["indoors", "a quiet room"])
        self.assertEqual(import_pack("rooms.json", json.dumps(data), self.root)["words"], ["indoors", "a quiet room"],
                         "an import keeps them")
        for broken in ({"words": []}, {"words": "dancing"}, {"words": [""]}, {"words": ["x"] * 101}):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                catalog._checked({**data, **broken})

    def test_a_group_may_give_how_many_people_its_entries_need(self):
        data = {"name": "Poses", "category": "Actions & Poses", "people": 1,
                "groups": [{"group": "stretching", "words": ["stretching"], "entries": ["A stretching"]},
                           {"group": "sparring", "words": ["sparring"], "people": 2,
                            "entries": ["A and B sparring", {"text": "A, B and C sparring", "people": 3}]}]}
        people = catalog._checked(data)[4]
        self.assertEqual(people, {"A stretching": 1, "A and B sparring": 2, "A, B and C sparring": 3},
                         "an entry's own count, else its group's, else the pack's")
        saved = import_pack("poses.json", json.dumps(data), self.root)
        self.assertEqual((saved["people"], [group.get("people") for group in saved["groups"]]), (people, [None, 2]))
        with self.assertRaises(ValueError):
            catalog._checked({**data, "groups": [{"group": "g", "words": ["w"], "people": 0, "entries": ["a"]}]})
        group = lambda **change: {"group": "g", "words": ["w"], "entries": ["a"], **change}
        for broken in ({"always": "yes"}, {"entries": ["a"], "groups": [group()]}, {"groups": []},
                       {"groups": [group(words=[])]}, {"groups": [group(words=["x"] * 101)]},
                       {"groups": [group(), group(group="h", entries=["A"])]}, {"groups": [group(), group()]},
                       {"groups": [group(adult_default="yes")]}, {"groups": [group(more=1)]},
                       {"groups": [group(worlds=[])]}, {"groups": [group(worlds=["the moon"])]},
                       {"groups": [group(shapes=[])]}, {"groups": [group(shapes=["round"])]}):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                catalog._checked({"name": "Places", "category": "Spaces", **({"entries": ["a"]} if "groups" not in broken
                                                                             else {}), **broken})


class Selection(unittest.TestCase):
    def setUp(self):
        isolate_imports(self)
        self.catalog = load_catalog()

    def test_only_selected_categories_reach_the_prompt_with_their_core_instruction(self):
        selection = validate_selection(self.catalog, ["Spaces/Fantasy", "Clothing/Fantasy-Outfits", "Effects & Atmosphere/Magic-Effects"])
        text = vocabulary_prompt(selected_vocabulary(self.catalog, selection))
        self.assertTrue(text.startswith("SELECTED VOCABULARY:\n\nSpaces\nCore instruction:\nSpaces provides vocabulary"))
        for heading in ("Spaces\nCore instruction:", "Clothing\nCore instruction:", "Effects & Atmosphere\nCore instruction:"):
            self.assertEqual(text.count(heading), 1)
        for absent in ("Subjects", "Actions & Poses", "Lighting"):
            self.assertNotIn(f"\n{absent}\nCore instruction:", text)
        self.assertIn("enchanted forest", text)
        self.assertIn("floating castle", text)
        self.assertNotIn("foggy graveyard", text, "an unselected pack of a selected category is not sent")

    def test_two_packs_of_one_category_share_one_block(self):
        text = vocabulary_prompt(selected_vocabulary(self.catalog, {"packs": ["Spaces/Horror", "Spaces/Fantasy"]}))
        self.assertEqual(text.count("Core instruction:"), 1)
        self.assertLess(text.index('Pack "Fantasy"'), text.index('Pack "Horror"'), "packs keep catalog order")

    def test_nothing_selected_means_no_vocabulary_section(self):
        self.assertEqual(vocabulary_prompt(selected_vocabulary(self.catalog, {"packs": []})), "")

    def test_unknown_packs_and_malformed_selections_are_refused(self):
        for selection in (["Spaces/Gone"], {"packs": "Spaces/Fantasy"}, {"packs": [], "entries": {}}, {"packs": [1]},
                          {"packs": [], "options": {"a hat": ["Spaces/Gone"]}}, {"packs": [], "options": [1]}):
            with self.subTest(selection=selection), self.assertRaises(CatalogError):
                validate_selection(self.catalog, selection)
        self.assertEqual(validate_selection(self.catalog, None), {"packs": []})

    def test_record(self):
        selection = validate_selection(self.catalog, ["Lighting/Cinematic", "Lighting/Cinematic"])
        self.assertEqual(record(self.catalog, selection),
                         {"packs": [{"id": "Lighting/Cinematic", "name": "Cinematic", "category": "Lighting", "entries": 8}]})


if __name__ == "__main__":
    unittest.main()
