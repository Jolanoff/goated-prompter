"""Which packs and groups a text names by their words (vocabulary/retrieval.py)."""

import unittest

from goated_prompter.features.vocabulary.retrieval import (MIN_PACK_SCORE, best_packs, names_group, said_groups,
                                                           without_said, word_family)

DANCE = {"id": "dance", "name": "Partner Dances", "words": ["dancing"], "groups": [
    {"name": "waltz", "words": ["waltzing"], "entries": ["A turning B"]},
    {"name": "fast", "words": ["jive", "dancing fast"], "entries": ["A spinning B"]}]}
GAMES = {"id": "games", "name": "Games", "words": ["playing"], "groups": [
    {"name": "cards", "words": ["card game", "two players"], "entries": ["A dealing cards"]}]}
PLAIN = {"id": "plain", "name": "Dances"}
ids = lambda packs: [pack["id"] for pack in packs]


class WordForms(unittest.TestCase):
    def test_the_forms_of_a_word_are_one_family_and_words_that_look_alike_stay_apart(self):
        for forms in ("carry carries carried carrying", "hug hugs hugged hugging", "decorate decorating decoration", "dance dancing danced"):
            with self.subTest(forms=forms):
                self.assertEqual(len({word_family(word) for word in forms.split()}), 1)
        for words in ("staring star", "dancer dancing", "action station", "inn rainy rain"):
            with self.subTest(words=words):
                self.assertEqual(len({word_family(word) for word in words.split()}), len(words.split()))


class Scores(unittest.TestCase):
    def test_a_packs_own_word_gives_two_points_and_a_groups_word_one(self):
        self.assertEqual(ids(best_packs([DANCE, GAMES, PLAIN], "two friends waltzing at a dance", least=3)), ["dance"])
        self.assertEqual(best_packs([DANCE], "two friends at a dance", least=MIN_PACK_SCORE), [], "one word is two points")
        self.assertEqual(ids(best_packs([DANCE, GAMES], "waltzing")), ["dance"], "a group's word counts between picked packs")
        self.assertEqual(best_packs([DANCE, GAMES], "waltzing", named=True), [], "but never brings a pack in alone")

    def test_a_number_never_counts(self):
        couples = {"id": "couples", "name": "Two people", "groups": [{"name": "pair", "words": ["couple", "2 people"], "entries": ["a"]}]}
        self.assertEqual(best_packs([couples], "2 men and a couple of chairs, two", named=True), [])
        self.assertEqual(said_groups(GAMES, "two friends"), [])

    def test_packs_that_score_the_same_are_all_found_and_a_word_as_written_wins(self):
        boxing = {"id": "boxing", "name": "boxing"}
        self.assertEqual(ids(best_packs([boxing, {"id": "box", "name": "box"}], "carrying a box")), ["box"])
        self.assertEqual(ids(best_packs([{**DANCE, "groups": []}, {**GAMES, "words": ["dancing"], "groups": []}], "dancing")), ["dance", "games"])


class Groups(unittest.TestCase):
    def names(self, pack, text, acts=True):
        return [group["name"] for group in said_groups(pack, text, acts)]

    def test_the_words_beyond_the_packs_own_choose_its_groups(self):
        self.assertEqual(self.names(DANCE, "friends dancing a waltz"), ["waltz"])
        self.assertEqual(self.names(DANCE, "friends at home"), [])

    def test_a_place_is_named_only_as_written(self):
        places = {"name": "Outside", "groups": [{"name": "park", "words": [], "entries": ["a park"]}]}
        self.assertEqual(self.names(places, "a man parking a car", acts=False), [])
        self.assertEqual(self.names(places, "in the park", acts=False), ["park"])

    def test_what_is_ruled_out_leaves_by_word_and_by_group(self):
        entries = ["A kneeling", "two people walking", "A sitting"]
        self.assertEqual(without_said(entries, ["no kneeling"]), entries[1:])
        self.assertEqual(without_said(entries, ["no other people"]), entries, "people are only placeholders in an entry")
        self.assertTrue(names_group(DANCE["groups"][0], "waltzes", acts=True))
        self.assertFalse(names_group(DANCE["groups"][0], "jumping", acts=True))


if __name__ == "__main__":
    unittest.main()
