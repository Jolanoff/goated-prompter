"""What the ComfyUI link keeps from a finished job: which images, their prompt files, and the job records the Gallery
reads, with synthetic files in a temporary folder."""

from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest

from goated_prompter.backends import comfyui_renders as renders

RUN = "20261130-153012-a1b2"
LINES = ["A reader sits by the window.", "An empty room at noon."]


def image(filename, kind="output", subfolder=renders.OUTPUT_SUBFOLDER):
    return {"filename": filename, "subfolder": subfolder, "type": kind}


def entry(**nodes):
    return {"status": {"status_str": "success", "completed": True}, "outputs": {
        node: {"images": images} for node, images in nodes.items()}}


class KeepImagesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "output"
        self.folder = self.output / renders.OUTPUT_SUBFOLDER
        self.folder.mkdir(parents=True)
        self.fetched = []

    def fetch(self, item):
        self.fetched.append(item["filename"])
        return f"bytes of {item['filename']}".encode()

    def saved(self, *names):
        for name in names:
            (self.folder / name).write_bytes(b"png")
        return [image(name) for name in names]

    def keep(self, job):
        return renders.keep_images(job, LINES, self.output, RUN, self.fetch)

    def test_run_ids_sort_by_time_and_are_the_only_names_accepted(self):
        run_id = renders.new_run_id(datetime(2026, 11, 30, 15, 30, 12))
        self.assertRegex(run_id, r"^20261130-153012-[0-9a-f]{4}$")
        self.assertTrue(renders.valid_run_id(run_id))
        for value in ("../20261130-153012-a1b2", "20261130-153012-A1B2", "report", None):
            self.assertFalse(renders.valid_run_id(value), value)
        self.assertEqual(renders.save_prefix(RUN), f"goated-prompter/{RUN}")

    def test_images_saved_under_the_run_stay_and_each_gets_its_prompt_file(self):
        kept = self.keep(entry(**{"9": self.saved(f"{RUN}_00001_.png", f"{RUN}_00002_.png"),
                                  "10": [image("preview.png", "temp", "")]}))
        self.assertEqual([(item["filename"], item["prompt"]) for item in kept],
                         [(f"{RUN}_00001_.png", LINES[0]), (f"{RUN}_00002_.png", LINES[1])])
        self.assertEqual((self.folder / f"{RUN}_00002_.txt").read_text(encoding="utf-8"), LINES[1])
        self.assertEqual(self.fetched, [], "previews are not copied when the job saved its images")

    def test_images_saved_under_another_name_are_copied_in_and_previews_left_alone(self):
        kept = self.keep(entry(**{"9": [image("mine_00001_.png", subfolder=""), image("mine_00002_.png", subfolder="")],
                                  "10": [image("preview.png", "temp", "")]}))
        self.assertEqual(self.fetched, ["mine_00001_.png", "mine_00002_.png"])
        self.assertEqual([item["filename"] for item in kept], [f"{RUN}_00001_.png", f"{RUN}_00002_.png"])
        self.assertEqual((self.folder / f"{RUN}_00001_.png").read_bytes(), b"bytes of mine_00001_.png")

    def test_previews_listed_under_a_node_s_own_name_are_copied_in_with_their_prompts(self):
        frames = [image("frame_a.png", "temp", ""), image("frame_b.png", "temp", "")]
        job = {"status": {"status_str": "success", "completed": True},
               "outputs": {"12": {"preview_frames": frames, "clips": [image("clip.mp4", "temp", "")]}}}
        kept = self.keep(job)
        self.assertEqual(self.fetched, ["frame_a.png", "frame_b.png"], "only image files are kept")
        self.assertEqual([(item["filename"], item["prompt"]) for item in kept],
                         [(f"{RUN}_00001_.png", LINES[0]), (f"{RUN}_00002_.png", LINES[1])])
        self.assertEqual((self.folder / f"{RUN}_00002_.txt").read_text(encoding="utf-8"), LINES[1])

    def test_a_node_with_several_images_per_prompt_pairs_them_in_order_and_an_uneven_one_gets_no_prompt(self):
        kept = self.keep(entry(**{"9": self.saved(*(f"{RUN}_0000{number}_.png" for number in range(1, 5))),
                                  "11": self.saved(*(f"{RUN}_0001{number}_.png" for number in range(1, 4)))}))
        self.assertEqual([item["prompt"] for item in kept],
                         [LINES[0], LINES[0], LINES[1], LINES[1], "", "", ""])
        self.assertFalse((self.folder / f"{RUN}_00011_.txt").exists())

    def test_a_saved_image_missing_from_the_folder_means_the_folder_is_wrong(self):
        with self.assertRaisesRegex(ValueError, "it is not in .*Set ComfyUI's output folder in Settings"):
            self.keep(entry(**{"9": [image(f"{RUN}_00001_.png")]}))

    def test_a_job_without_images_keeps_nothing(self):
        self.assertEqual(self.keep(entry()), [])

    def test_each_image_keeps_what_its_prompt_was_made_from(self):
        details = [{"request": "Readers", "entries": {"Place": "a reading room"}, "scene": {"Camera": "wide"}}, None]
        kept = renders.keep_images(entry(**{"9": self.saved(f"{RUN}_00001_.png", f"{RUN}_00002_.png"),
                                            "11": self.saved(f"{RUN}_00011_.png")}),
                                   LINES, self.output, RUN, self.fetch, [renders.image_details(item) for item in details])
        self.assertEqual(kept[0]["details"], details[0])
        self.assertNotIn("details", kept[1], "a prompt sent without details")
        self.assertNotIn("details", kept[2], "an image no prompt could be paired with")

    def test_image_details_hold_only_named_texts(self):
        self.assertEqual(renders.image_details({"entries": {"Place": "a room"}}),
                         {"request": "", "entries": {"Place": "a room"}, "scene": {}})
        self.assertIsNone(renders.image_details(None))
        for value in ({"seed": 1}, {"entries": {"Place": 3}}, {"scene": ["a"]}, {"request": 5},
                      {"entries": {str(number): "x" for number in range(renders.MAX_DETAIL_FIELDS + 1)}}):
            with self.subTest(value=str(value)[:40]), self.assertRaises(ValueError):
                renders.image_details(value)


class RecordTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "output"
        (self.output / renders.OUTPUT_SUBFOLDER).mkdir(parents=True)
        self.records = self.root / "records"

    def record(self, run_id, *names):
        for name in names:
            (self.output / renders.OUTPUT_SUBFOLDER / name).write_bytes(b"png")
        return renders.write_record(self.records, renders.new_record(run_id, "p1", self.output, [
            {"filename": name, "subfolder": renders.OUTPUT_SUBFOLDER, "prompt": "A quiet room."} for name in names]))

    def test_records_read_back_newest_first_and_unreadable_files_are_counted(self):
        self.record("20261130-090000-aaaa", "a.png")
        self.record("20261130-100000-bbbb", "b.png")
        (self.records / "20261130-110000-cccc.json").write_text("{not json", encoding="utf-8")
        (self.records / "20261130-120000-dddd.json").write_text(
            json.dumps({**renders.read_record(self.records, "20261130-090000-aaaa"), "id": "20261130-130000-eeee"}),
            encoding="utf-8")
        records, unreadable = renders.read_records(self.records)
        self.assertEqual([record["id"] for record in records], ["20261130-100000-bbbb", "20261130-090000-aaaa"])
        self.assertEqual(unreadable, 2)
        self.assertEqual(renders.read_records(self.root / "none"), ([], 0))
        self.assertIsNone(renders.read_record(self.records, "../records/20261130-090000-aaaa"))
        self.assertIsNone(renders.read_record(self.records, "20261130-110000-cccc"))

    def test_a_record_must_have_its_exact_shape(self):
        good = self.record("20261130-090000-aaaa", "a.png")
        for broken in ({**good, "extra": 1}, {**good, "id": "x"}, {**good, "images": [{"filename": "a.png"}]},
                       {**good, "output_dir": ""}):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                renders.validate_record(broken)

    def test_only_existing_files_inside_the_goated_prompter_folder_are_given_out(self):
        record = self.record("20261130-090000-aaaa", "a.png")
        self.assertEqual(renders.image_file(record, 0), (self.output / renders.OUTPUT_SUBFOLDER / "a.png").resolve())
        (self.output / "other.png").write_bytes(b"png")
        for images in ([{"filename": "../other.png", "subfolder": renders.OUTPUT_SUBFOLDER, "prompt": ""}],
                       [{"filename": "other.png", "subfolder": "", "prompt": ""}],
                       [{"filename": "gone.png", "subfolder": renders.OUTPUT_SUBFOLDER, "prompt": ""}]):
            with self.subTest(images=images):
                self.assertIsNone(renders.image_file({**record, "images": images}, 0))
        for index in (1, -1, "0"):
            self.assertIsNone(renders.image_file(record, index))

    def test_rejecting_moves_the_image_and_its_prompt_file_and_restoring_moves_them_back(self):
        record = self.record("20261130-090000-aaaa", "a.png", "b.png")
        folder = self.output / renders.OUTPUT_SUBFOLDER
        (folder / "a.txt").write_text("A quiet room.", encoding="utf-8")
        rejected = renders.move_image(record, 0, ["Placement", "Anatomy"])
        self.assertEqual(rejected["images"][0]["subfolder"], renders.REJECTED_SUBFOLDER)
        self.assertEqual(rejected["images"][0]["rejected"], {"reasons": ["Anatomy", "Placement"]})
        self.assertEqual(rejected["images"][1], record["images"][1])
        self.assertEqual(sorted(path.name for path in (folder / "rejected").iterdir()), ["a.png", "a.txt"])
        self.assertFalse((folder / "a.png").exists())
        renders.validate_record(rejected)
        self.assertEqual(renders.image_file(rejected, 0), (folder / "rejected" / "a.png").resolve())
        with self.assertRaisesRegex(ValueError, "already rejected"):
            renders.move_image(rejected, 0, [])
        restored = renders.move_image(rejected, 0, None)
        self.assertEqual(restored["images"][0], record["images"][0])
        self.assertTrue((folder / "a.png").is_file() and (folder / "a.txt").is_file())
        with self.assertRaisesRegex(ValueError, "not rejected"):
            renders.move_image(restored, 0, None)
        with self.assertRaisesRegex(ValueError, "Reasons are any of"):
            renders.move_image(restored, 0, ["Blurry"])

    def test_a_rejected_image_must_be_in_the_rejected_folder_and_the_other_way_round(self):
        good = self.record("20261130-090000-aaaa", "a.png")
        image = good["images"][0]
        for broken in ({**image, "rejected": {"reasons": []}}, {**image, "subfolder": renders.REJECTED_SUBFOLDER},
                       {**image, "subfolder": renders.REJECTED_SUBFOLDER, "rejected": {"reasons": ["Blurry"]}},
                       {**image, "subfolder": "elsewhere"}):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                renders.validate_record({**good, "images": [broken]})


if __name__ == "__main__":
    unittest.main()
