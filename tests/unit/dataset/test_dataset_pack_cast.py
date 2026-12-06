"""A group the request gives no number for takes its size from the selected Actions & Poses packs; scripted, no model."""

import unittest

from goated_prompter.features.dataset.v2 import understanding
from goated_prompter.features.dataset.v2.draft import default_dataset_draft
from goated_prompter.features.dataset.v2.scenes.actions import pack_sizes


def character(label, count=1):
    return {"label": label, "kind": "human", "gender": "", "custom": "", "pronoun": "", "count": count}


def pack(ident, entries, people=None, category="Actions & Poses", groups=None):
    return {"id": ident, "name": ident, "category": category, "entries": list(entries),
            **({"people": people} if people else {}), **({"groups": groups} if groups else {})}


class PackCastTests(unittest.TestCase):
    def brief(self, subject, characters, sizes, acts=()):
        data = {**default_dataset_draft(), "subject": subject, "amount": 4, "seed": 5, "seed_mode": "fixed"}
        value = {"path": "character", "summary": subject, "fixed": "", "randomized": "", "must": [], "avoid": [],
                 "characters": characters, "acts": list(acts)}
        return understanding.apply_rules(value, data, sizes)

    def labels(self, brief):
        return [person["label"] for person in brief["characters"]]

    def test_a_guessed_group_takes_the_size_the_selected_packs_place(self):
        # A live run: one person and an unnumbered group, only 4-person entries selected, and the model guessed six
        # for the group; the scenes then described seven people.
        brief = self.brief("a speaker applauded by listeners", [character("speaker"), character("listener", 6)], (4,),
                           acts=[{"who": ["listener"], "act": "applauded", "to": ["speaker"]}])
        self.assertEqual((brief["people"], self.labels(brief)),
                         (4, ["speaker", "listener 1", "listener 2", "listener 3"]))
        self.assertEqual(brief["acts"], [{"who": ["listener 1", "listener 2", "listener 3"], "act": "applauded",
                                          "to": ["speaker"]}], "the act names only the people who are left")

    def test_a_guessed_group_also_grows_to_the_packs_size(self):
        brief = self.brief("a speaker applauded by listeners", [character("speaker"), character("listener", 2)], (4,))
        self.assertEqual(brief["people"], 4)

    def test_a_number_the_request_gives_is_kept(self):
        for subject in ("a speaker applauded by six listeners", "a speaker applauded by 6 listeners"):
            brief = self.brief(subject, [character("speaker"), character("listener", 6)], (4,))
            self.assertEqual(brief["people"], 7, subject)

    def test_nothing_changes_without_sizes_when_the_cast_fits_or_when_it_is_unclear_which_group(self):
        cast = [character("speaker"), character("listener", 6)]
        self.assertEqual(self.brief("a speaker applauded by listeners", cast, ())["people"], 7, "no counted pack")
        self.assertEqual(self.brief("a speaker applauded by listeners", cast, (2, 7))["people"], 7, "it fits")
        two_groups = [character("speaker"), character("listener", 3), character("guard", 3)]
        self.assertEqual(self.brief("a speaker with listeners and guards", two_groups, (4,))["people"], 7,
                         "two guessed groups: nothing says which one to change")
        self.assertEqual(self.brief("a speaker applauded by listeners", cast, (1,))["people"], 7,
                         "no size leaves the group anyone")

    def test_the_nearest_size_wins_and_a_tie_takes_the_smaller(self):
        cast = [character("speaker"), character("listener", 4)]
        self.assertEqual(self.brief("a speaker and listeners", cast, (3, 8))["people"], 3)
        self.assertEqual(self.brief("a speaker and listeners", cast, (4, 6))["people"], 4)

    def test_pack_sizes_reads_only_the_selected_actions_packs_entries_for_humans(self):
        catalog = {"packs": [
            pack("Actions & Poses/Group", ["a", "b"], {"a": 4, "b": 4}),
            pack("Actions & Poses/Pairs", ["c"], {"c": 2}),  # not selected
            pack("Spaces/Rooms", ["d"], {"d": 3}, category="Spaces"),  # another category
            pack("Actions & Poses/Mixed", ["e", "f"], {"e": 3},
                 groups=[{"name": "pets", "words": [], "entries": ["f"], "kinds": ["animal"]}]),
        ]}
        self.assertEqual(pack_sizes(["Actions & Poses/Group", "Spaces/Rooms", "Actions & Poses/Mixed"], catalog), (3, 4))
        self.assertEqual(pack_sizes([], catalog), ())
        uncounted = {"packs": [*catalog["packs"], pack("Actions & Poses/Open", ["g"])]}
        self.assertEqual(pack_sizes(["Actions & Poses/Group", "Actions & Poses/Open"], uncounted), (),
                         "an entry without a count fits any cast, so the packs set no size")


if __name__ == "__main__":
    unittest.main()
