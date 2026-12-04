"""The Gallery lists only images named by this app's ComfyUI job records that are still in output/goated-prompter, and
rejects or restores them by moving their files."""

from pathlib import Path
import tempfile
import unittest

from goated_prompter.backends.comfyui_renders import OUTPUT_SUBFOLDER, new_record, read_record, write_record
from goated_prompter.features.gallery.service import delete, gallery, gallery_image, reject, restore, set_reasons
from goated_prompter.options.gallery import REJECT_REASONS

RUN = "20261130-090000-aaaa"


class GalleryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "output"
        self.folder = self.output / OUTPUT_SUBFOLDER
        self.folder.mkdir(parents=True)
        self.records = self.root / "records"

    def run_record(self, run_id, *names, details=None):
        for name in names:
            (self.folder / name).write_bytes(b"png")
        write_record(self.records, new_record(run_id, "p1", self.output, [
            {"filename": name, "subfolder": OUTPUT_SUBFOLDER, "prompt": f"Prompt for {name}.",
             **({"details": details} if details else {})} for name in names]))

    def test_only_recorded_images_still_on_disk_are_listed_newest_run_first(self):
        self.run_record(RUN, "a1.png", "a2.png")
        self.run_record("20261130-100000-bbbb", "b1.png")
        self.run_record("20261130-110000-cccc", "c1.png")
        (self.folder / "a2.png").unlink()
        (self.folder / "c1.png").unlink()
        (self.folder / "made-elsewhere.png").write_bytes(b"png")
        (self.output / "other.png").write_bytes(b"png")
        listed = gallery(self.records)
        self.assertEqual((listed["unreadable"], listed["reasons"]), (0, list(REJECT_REASONS)))
        self.assertEqual([(run["id"], [(image["index"], image["filename"], image["prompt"], image["url"])
                                       for image in run["images"]]) for run in listed["runs"]],
                         [("20261130-100000-bbbb", [(0, "b1.png", "Prompt for b1.png.",
                                                     "/api/gallery/images/20261130-100000-bbbb/0")]),
                          (RUN, [(0, "a1.png", "Prompt for a1.png.", f"/api/gallery/images/{RUN}/0")])])

    def test_an_empty_gallery_has_no_runs(self):
        self.assertEqual(gallery(self.records), {"runs": [], "unreadable": 0, "reasons": list(REJECT_REASONS)})

    def test_an_image_is_given_out_only_for_a_recorded_run_and_index(self):
        self.run_record(RUN, "a1.png")
        self.assertEqual(gallery_image(self.records, RUN, 0), (self.folder / "a1.png").resolve())
        for run_id, index in ((RUN, 1), ("20261130-090001-aaaa", 0), ("..", 0), ("../output/goated-prompter/a1", 0)):
            with self.subTest(run_id=run_id, index=index):
                self.assertIsNone(gallery_image(self.records, run_id, index))

    def test_rejecting_keeps_the_image_listed_with_its_reasons_and_details_until_it_is_restored(self):
        details = {"request": "Readers", "entries": {"Place": "a reading room"}, "scene": {}}
        self.run_record(RUN, "a1.png", "a2.png", details=details)
        reject(self.records, RUN, 1, [])
        set_reasons(self.records, RUN, 1, ["Placement"])
        images = gallery(self.records)["runs"][0]["images"]
        self.assertEqual([(image["filename"], image["rejected"], image["details"]) for image in images],
                         [("a1.png", None, details), ("a2.png", ["Placement"], details)])
        self.assertTrue((self.folder / "rejected" / "a2.png").is_file())
        self.assertEqual(gallery_image(self.records, RUN, 1), (self.folder / "rejected" / "a2.png").resolve())
        restore(self.records, RUN, 1)
        self.assertTrue((self.folder / "a2.png").is_file())
        self.assertNotIn("rejected", read_record(self.records, RUN)["images"][1])

    def test_deleting_removes_the_image_and_its_prompt_file_for_good_kept_or_rejected(self):
        self.run_record(RUN, "a1.png", "a2.png", "a3.png")
        for name in ("a1.png", "a2.png", "a3.png"):
            (self.folder / name).with_suffix(".txt").write_text("A prompt.", encoding="utf-8")
        reject(self.records, RUN, 2, [])
        delete(self.records, RUN, 0)
        self.assertFalse((self.folder / "a1.png").exists() or (self.folder / "a1.txt").exists())
        self.assertEqual([image["filename"] for image in gallery(self.records)["runs"][0]["images"]], ["a2.png", "a3.png"])
        delete(self.records, RUN, 1)  # the rejected one, now second
        self.assertFalse((self.folder / "rejected" / "a3.png").exists() or (self.folder / "rejected" / "a3.txt").exists())
        self.assertEqual([image["filename"] for image in read_record(self.records, RUN)["images"]], ["a2.png"])
        self.assertTrue((self.folder / "a2.png").is_file() and (self.folder / "a2.txt").is_file())
        with self.assertRaisesRegex(ValueError, "no longer in the Gallery"):
            delete(self.records, RUN, 5)

    def test_an_image_whose_file_is_already_gone_is_dropped_from_its_record(self):
        self.run_record(RUN, "a1.png", "a2.png")
        (self.folder / "a1.png").unlink()
        delete(self.records, RUN, 0)
        self.assertEqual([image["filename"] for image in read_record(self.records, RUN)["images"]], ["a2.png"])

    def test_changes_that_do_not_fit_are_refused_and_leave_the_files(self):
        self.run_record(RUN, "a1.png")
        for change, message in ((lambda: set_reasons(self.records, RUN, 0, ["Anatomy"]), "Only a rejected image"),
                                (lambda: restore(self.records, RUN, 0), "not rejected"),
                                (lambda: reject(self.records, RUN, 0, ["Blurry"]), "Reasons are any of"),
                                (lambda: reject(self.records, "20261130-090001-aaaa", 0, []), "no longer in the Gallery")):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                change()
        self.assertTrue((self.folder / "a1.png").is_file())
        self.assertFalse((self.folder / "rejected").exists())


if __name__ == "__main__":
    unittest.main()
