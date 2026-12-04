"""A vocabulary pack tagged in the Dataset request ("[Pack name]") joins the run's vocabulary, and the models read the
request with the tag in its category's words."""

import unittest

from goated_prompter.features.dataset.v2.pack_tags import tagged_packs, with_pack_tags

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
        self.assertEqual(found, [("[everyday places]", ["Spaces/Everyday-Places"]),
                                 ("[Kitchen-and-Dining]", ["Objects/Kitchen-and-Dining"]), ("[nothing]", [])])

    def test_tagged_packs_join_the_run_and_the_request_reads_their_category_words(self):
        read = with_pack_tags(draft("A reader in [Everyday Places] holding [kitchen and dining] in [Soft Light]",
                                    ["Lighting/Soft"]), CATALOG)
        self.assertEqual(read["subject"], "A reader in a place holding an object in one of its entries")
        self.assertEqual(read["vocabulary_packs"], ["Lighting/Soft", "Spaces/Everyday-Places", "Objects/Kitchen-and-Dining"])
        self.assertEqual(read["amount"], 4, "every other field is kept")

    def test_a_request_without_tags_is_read_as_written(self):
        plain = draft("A reader in a quiet room", ["Spaces/Everyday-Places"])
        self.assertIs(with_pack_tags(plain, CATALOG), plain)

    def test_a_tag_that_names_no_pack_stops_the_run(self):
        with self.assertRaisesRegex(ValueError, r"No vocabulary pack is named \[Gardens\], \[Rooms\]"):
            with_pack_tags(draft("A reader in [Gardens] or [Rooms] near [Everyday Places]"), CATALOG)


if __name__ == "__main__":
    unittest.main()
