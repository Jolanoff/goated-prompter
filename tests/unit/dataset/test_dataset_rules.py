"""The Dataset rules box (v2/rules.py): MUST, NEVER and RANDOM lines, each image of a set given only its own rules."""

import random
import unittest
from collections import Counter

from goated_prompter.features.dataset.v2 import rules
from goated_prompter.features.dataset.v2.scenes.entries import deal_by_pools, ruled_pools, without_never
from goated_prompter.features.dataset.v2.scenes.places import safe_places
from goated_prompter.features.vocabulary.selection import deal_spread


class RulesBox(unittest.TestCase):
    def test_a_line_says_its_kind_in_any_case_and_a_plain_line_must_hold(self):
        found = rules.parse(["MUST: a red scarf", "never : rain", "Random: a beach | a forest", "same hairstyle",
                             "random between (a hat and a scarf)", "random : reading, painting, or writing",
                             "RANDOM: only one", "   "])
        self.assertEqual([(rule["kind"], rule["text"]) for rule in found],
                         [("must", "a red scarf"), ("never", "rain"), ("random", "a beach | a forest"),
                          ("must", "same hairstyle"), ("random", "a hat and a scarf"),
                          ("random", "reading, painting, or writing"), ("must", "only one")])
        self.assertEqual([rule["options"] for rule in found if rule["kind"] == "random"],
                         [["a beach", "a forest"], ["a hat", "a scarf"], ["reading", "painting", "writing"]])

    def test_each_image_gets_one_option_of_each_random_line_shared_out_evenly(self):
        lines = ["MUST: a red scarf", "NEVER: rain", "RANDOM: a beach | a forest | a field"]
        dealt = rules.per_image(lines, 7, seed=3)
        self.assertEqual(list(dealt), list(range(1, 8)))
        self.assertTrue(all(own["never"] == ["rain"] and own["must"][0] == "a red scarf" and len(own["must"]) == 2
                            for own in dealt.values()))
        counts = Counter(own["must"][1] for own in dealt.values())
        self.assertEqual(sorted(counts.values()), [2, 2, 3], "each option as often as the others, give or take one")
        self.assertEqual(rules.per_image(lines, 7, seed=3), dealt, "the same seed deals the same")
        self.assertNotEqual([own["must"][1] for own in rules.per_image(lines, 7, seed=4).values()],
                            [own["must"][1] for own in dealt.values()], "another seed, another order")

    def test_a_sometimes_line_leaves_its_share_of_the_images_without_any_option(self):
        for line, options in (("RANDOM: sometimes a hat | a scarf", ["a hat", "a scarf"]), ("random sometimes a hat", ["a hat"]),
                              ("RANDOM: sometimes between a hat and a scarf", ["a hat", "a scarf"])):
            with self.subTest(line=line):
                dealt = [rule["must"] for rule in rules.per_image([line, "MUST: rain"], 12, 5).values()]
                shown = Counter(text for must in dealt for text in must if text != "rain")
                self.assertEqual(shown, Counter(dict.fromkeys(options, 12 // (len(options) + 1))))
                self.assertEqual(sum(must == ["rain"] for must in dealt), 12 // (len(options) + 1))
                self.assertEqual(rules.rule_words([line])[1], options, "nothing chooses no pack")
        self.assertEqual(rules.parse(["RANDOM: sometimes"]), [])

    def test_a_rule_that_names_a_group_deals_its_image_one_of_it(self):
        # A live set kept its dealt ballroom over an image's rule "on a beach".
        groups = [{"name": "beach", "words": ["beach"], "entries": ["black sand beach", "white beach"]},
                  {"name": "forest", "words": ["forest"], "entries": ["pine forest", "oak forest"]},
                  {"name": "city", "words": ["city"], "entries": ["city street"]}]
        images = rules.per_image(["RANDOM: on a beach | in a forest"], 4, seed=2)
        pools = ruled_pools(groups, images)
        dealt = deal_by_pools(pools, deal_spread, random.Random(2))
        for number, own in images.items():
            self.assertIn(own["must"][0].split()[-1], dealt[number])
        self.assertIsNone(ruled_pools(groups, rules.per_image(["MUST: a red scarf"], 4)), "no rule names one: one deal")
        # The run's places may be only those that suit its act; a rule still finds its place among all it may deal.
        narrowed = ruled_pools(groups[2:], images, wider=groups)
        self.assertEqual({group["name"] for pool in narrowed.values() for group in pool}, {"beach", "forest"})

    def test_a_rule_never_brings_an_adult_set_a_place_for_children(self):
        rooms = [{"name": "playground", "words": ["playground"], "entries": ["a sandpit playground"]},
                 {"name": "park", "words": ["park"], "entries": ["a city park", "a park by a school"]}]
        safe = safe_places({"path": "nsfw_character"}, rooms)
        self.assertEqual([(group["name"], group["entries"]) for group in safe], [("park", ["a city park"])])
        self.assertIs(safe_places({"path": "sfw_character"}, rooms), rooms)

    def test_a_repeated_option_counts_once_and_a_line_without_words_is_no_rule(self):
        self.assertEqual(rules.parse(["RANDOM: red | Red | blue"])[0]["options"], ["red", "blue"])
        self.assertEqual(rules.without_random(["RANDOM:", "MUST:", "rain"]), ["rain"])

    def test_a_never_line_takes_out_every_group_it_names(self):
        groups = [{"name": "sitting", "words": ["sitting"], "entries": ["A sitting"]},
                  {"name": "standing", "words": ["standing on tiptoe"], "entries": ["A standing"]},
                  {"name": "lying", "words": ["lying"], "entries": ["A lying"]}]
        kept = without_never(groups, ["sitting and standing on tiptoe"])
        self.assertEqual([group["name"] for group in kept], ["lying"], "each group judged on its own")

    def test_a_never_line_takes_out_an_act_in_any_form_and_a_place_only_as_written(self):
        groups = [{"name": name, "words": [name], "entries": ["an entry"]} for name in ("celebration", "parking")]
        names = lambda phrase, acts: [group["name"] for group in without_never(groups, [phrase], acts)]
        self.assertEqual(names("celebrating", True), ["parking"])
        self.assertEqual(names("celebrating", False), ["celebration", "parking"])
        self.assertEqual(names("a park", False), ["celebration", "parking"])

    def test_a_step_that_reads_the_set_as_one_never_sees_a_random_line(self):
        lines = ["MUST: a red scarf", "random: a beach | a forest", "NEVER: rain"]
        self.assertEqual(rules.without_random(lines), ["MUST: a red scarf", "NEVER: rain"])
        self.assertEqual(rules.rule_words(lines), ("a red scarf", ["a beach", "a forest"]))
        self.assertEqual(rules.box_lines({"constraints": " MUST: a\n\n b \n"}), ["MUST: a", "b"])


if __name__ == "__main__":
    unittest.main()
