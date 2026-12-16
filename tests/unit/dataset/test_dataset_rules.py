"""The Dataset rules box (v2/rules.py): MUST, NEVER and RANDOM lines, each image given its own random option."""

import unittest
from collections import Counter

from goated_prompter.features.dataset.v2 import rules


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
        lines = ["MUST: a red scarf", "RANDOM: a beach | a forest | a field"]
        dealt = rules.image_options(lines, 7, seed=3)
        self.assertEqual(list(dealt), list(range(1, 8)))
        self.assertTrue(all(len(own) == 1 for own in dealt.values()), "the lines for the whole set are not repeated")
        self.assertEqual(sorted(Counter(own[0] for own in dealt.values()).values()), [2, 2, 3])
        self.assertEqual(rules.image_options(lines, 7, seed=3), dealt, "the same seed deals the same")
        self.assertNotEqual(rules.image_options(lines, 7, seed=4), dealt, "another seed, another order")

    def test_a_sometimes_line_leaves_its_share_of_the_images_without_any_option(self):
        dealt = rules.image_options(["RANDOM: sometimes a hat | a scarf"], 12, 5).values()
        self.assertEqual(Counter(own[0] if own else "" for own in dealt), Counter({"a hat": 4, "a scarf": 4, "": 4}))
        self.assertEqual(rules.parse(["RANDOM: sometimes"]), [])

    def test_a_step_that_reads_the_set_as_one_never_sees_a_random_line(self):
        self.assertEqual(rules.set_lines(["MUST: a red scarf", "random: a beach | a forest", "NEVER: rain", "RANDOM: a hat",
                                          "random outfits", "RANDOM:"]),
                         ["MUST: a red scarf", "NEVER: rain", "a hat", "random outfits"])

    def test_the_words_that_choose_packs_and_the_ones_that_rule_out(self):
        lines = ["MUST: a red scarf", "RANDOM: Red | red | blue", "NEVER: rain or snow"]
        self.assertEqual(rules.rule_words(lines), ("a red scarf", ["Red", "blue"]))
        self.assertEqual(rules.never_texts(lines), ["rain", "snow"])
        self.assertEqual(rules.box_lines({"constraints": " MUST: a\n\n b \n"}), ["MUST: a", "b"])


if __name__ == "__main__":
    unittest.main()
