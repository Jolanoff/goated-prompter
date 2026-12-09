"""The link's changes to its copy of the workflow: fresh seeds (one per image with a prompt list) and the image shape."""

from copy import deepcopy
import itertools
import unittest

from goated_prompter.backends import comfyui_graph as graph
from tests.support.comfyui import OBJECT_INFO, workflow


def describe(known=OBJECT_INFO):
    return lambda class_type: deepcopy(known.get(class_type))


def counter():
    numbers = itertools.count(101)
    return lambda _limit: next(numbers)


class SeedTests(unittest.TestCase):
    def test_each_prompt_of_a_list_gets_its_own_seed_in_prompt_order(self):
        sent = workflow()
        sent["12"]["inputs"].update(prepend_text="before ", append_text=" after", multiline_text="one\ntwo\nthree",
                                    start_index=0, max_rows=3)
        used = graph.with_fresh_seeds(sent, "12", "multiline_text", 3, describe(), per_image=True, randbelow=counter())
        self.assertEqual(used, 3)
        seeds = sent[graph.SEED_LIST_ID]
        self.assertEqual(seeds["class_type"], "CR Prompt List")
        self.assertEqual(seeds["inputs"], {"prepend_text": "", "multiline_text": "101\n102\n103", "append_text": "",
                                           "start_index": 0, "max_rows": 3})
        self.assertEqual(sent[graph.SEED_NUMBER_ID], {"class_type": "ComfyNumberConvert",
                                                       "inputs": {"value": [graph.SEED_LIST_ID, 0]},
                                                       "_meta": {"title": "Goated Prompter seed numbers"}})
        self.assertEqual(sent["3"]["inputs"]["seed"], [graph.SEED_NUMBER_ID, 1])
        self.assertEqual(sent["12"]["inputs"]["prepend_text"], "before ", "the prompts keep their own text")

    def test_without_convert_number_or_a_list_the_job_gets_one_fresh_seed(self):
        for known, per_image in (({}, True), (OBJECT_INFO, False)):
            with self.subTest(per_image=per_image):
                sent = workflow()
                used = graph.with_fresh_seeds(sent, "12", "multiline_text", 3, describe(known), per_image=per_image,
                                              randbelow=counter())
                self.assertEqual((used, sent["3"]["inputs"]["seed"]), (1, 101))
                self.assertNotIn(graph.SEED_LIST_ID, sent)

    def test_every_whole_number_seed_input_changes_and_nothing_else(self):
        sent = workflow()
        sent["20"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": 5}}
        sent["21"] = {"class_type": "Other", "inputs": {"seed": ["20", 0], "noise_seed": True}}
        graph.with_fresh_seeds(sent, "12", "multiline_text", 1, describe(), per_image=True, randbelow=counter())
        self.assertEqual((sent["3"]["inputs"]["seed"], sent["20"]["inputs"]["noise_seed"]), (101, 101))
        self.assertEqual(sent["21"]["inputs"], {"seed": ["20", 0], "noise_seed": True})
        bare = {"1": {"class_type": "Loader", "inputs": {"name": "model"}}}
        self.assertEqual(graph.with_fresh_seeds(bare, "1", "name", 2, describe(), per_image=True), 0)

    def test_a_stored_seed_its_node_does_not_take_is_left_alone(self):
        # A Pixaroma seed node keeps a stored seed it does not take; wired to the seed list, the node failed.
        sent = workflow()
        sent["30"] = {"class_type": "SeedSource", "inputs": {"SeedState": "{}", "seed": 7}}
        known = {**OBJECT_INFO, "SeedSource": {"input": {"required": {}, "hidden": {"SeedState": ["STRING", {}]}}}}
        graph.with_fresh_seeds(sent, "12", "multiline_text", 3, describe(known), per_image=True, randbelow=counter())
        self.assertEqual(sent["30"]["inputs"]["seed"], 7)
        self.assertEqual(sent["3"]["inputs"]["seed"], [graph.SEED_NUMBER_ID, 1], "a declared seed still changes")


class AspectTests(unittest.TestCase):
    def test_ratios_are_read_from_the_start_of_a_choice(self):
        self.assertEqual(graph.ratio_of("9:16 (Portrait Widescreen)"), (9, 16))
        self.assertEqual(graph.ratio_of("1024:768"), (4, 3))
        for value in ("Auto", "0:1", "portrait 9:16", 916, None):
            self.assertIsNone(graph.ratio_of(value), value)
        self.assertEqual(graph.choices(["COMBO", {"options": ["a", "b"]}]), ["a", "b"])
        self.assertEqual(graph.choices([["a", "b"], {}]), ["a", "b"])
        self.assertEqual(graph.choices(["INT", {}]), [])

    def test_a_ratio_choice_the_node_offers_is_selected(self):
        sent = workflow()
        self.assertTrue(graph.with_aspect(sent, "2:3", describe()))
        self.assertEqual(sent["5"]["inputs"]["aspect_ratio"], "2:3 (Portrait Photo)")
        self.assertEqual(sent["7"]["inputs"], workflow()["7"]["inputs"], "the size still comes from the selector")

    def test_a_ratio_the_node_lacks_becomes_a_fixed_size_of_the_same_pixel_count(self):
        sent = workflow()
        self.assertTrue(graph.with_aspect(sent, "4:5", describe()))
        self.assertEqual((sent["7"]["inputs"]["width"], sent["7"]["inputs"]["height"]), (912, 1152))
        self.assertEqual(sent["5"]["inputs"], workflow()["5"]["inputs"])

    def test_without_a_ratio_choice_the_empty_image_is_resized(self):
        sent = {key: node for key, node in workflow().items() if key != "5"}
        sent["7"]["inputs"].update(width=1024, height=1024)
        self.assertTrue(graph.with_aspect(sent, "9:16", describe()))
        self.assertEqual((sent["7"]["inputs"]["width"], sent["7"]["inputs"]["height"]), (768, 1360))

    def test_a_workflow_with_nothing_that_sets_the_shape_is_left_as_it_is(self):
        sent = {key: node for key, node in workflow().items() if key not in ("5", "7")}
        before = deepcopy(sent)
        self.assertFalse(graph.with_aspect(sent, "3:2", describe()))
        self.assertEqual(sent, before)
        unknown = workflow()
        self.assertFalse(graph.with_aspect(unknown, "3:2", describe({})), "ComfyUI does not describe the nodes")


class SizeTests(unittest.TestCase):
    def test_an_exact_size_goes_into_every_input_the_ratio_choice_feeds(self):
        sent = workflow()
        self.assertTrue(graph.with_size(sent, (832, 1216), describe()))
        self.assertEqual((sent["7"]["inputs"]["width"], sent["7"]["inputs"]["height"]), (832, 1216))
        self.assertEqual(sent["5"]["inputs"], workflow()["5"]["inputs"], "the selector itself is left as it is")

    def test_without_a_ratio_choice_the_empty_image_gets_the_exact_size(self):
        sent = {key: node for key, node in workflow().items() if key != "5"}
        sent["7"]["inputs"].update(width=1024, height=1024)
        self.assertTrue(graph.with_size(sent, (1216, 832), describe()))
        self.assertEqual((sent["7"]["inputs"]["width"], sent["7"]["inputs"]["height"]), (1216, 832))
        shapeless = {key: node for key, node in workflow().items() if key not in ("5", "7")}
        self.assertFalse(graph.with_size(shapeless, (832, 1216), describe()))


if __name__ == "__main__":
    unittest.main()
