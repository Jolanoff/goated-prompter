"""A Dataset run that uses no vocabulary pack sends the model exactly what it sent before packs could be tagged or found
by their words: the digests are those of commit 362d979. A change to the scene or prompt instructions changes them, and
only then are they to be taken again."""

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from tests.helpers import enter_context

from goated_prompter.backends.mock import MockBackend
from goated_prompter.contracts import GoatedPrompterRequest
from goated_prompter.features.dataset.v2 import prompts, scenes, understanding
from goated_prompter.features.dataset.v2.draft import default_dataset_draft, validate_dataset_draft
from goated_prompter.features.dataset.v2.pack_tags import request_packs
from goated_prompter.features.vocabulary import catalog
from tests.support.dataset_scenes import composer_user

FIELDS = ("system_message", "user_message", "json_schema", "max_tokens", "temperature", "top_p", "seed")
CASES = {
    "two men": {"subject": "2 men wrestling.", "amount": 10, "target": "Krea 2", "style": "Realistic"},
    "plain rules": {"subject": "two friends at the beach", "amount": 12, "target": "Anima",
                    "constraints": "Same hairstyle\nNo rain\nEach image shows a different mishap"},
    "own scene ideas": {"subject": "two friends", "source_mode": "guided", "inputs": "they cook\nthey run", "amount": 3},
}
DIGESTS = {"two men": "9b309db935bfe672", "plain rules": "c0a18b5abce4bde9", "own scene ideas": "93e9f470c2ba29e7"}


class NoPackMessages(unittest.TestCase):
    def setUp(self):
        self.calls = []
        backend = MockBackend()
        enter_context(self, patch.object(backend, "generate", side_effect=self.generate))
        for target in (f"{understanding.__name__}.create_backend", f"{scenes.__name__}.create_backend",
                       "goated_prompter.features.builder.service.create_backend"):
            enter_context(self, patch(target, return_value=backend))
        enter_context(self, patch.object(prompts, "pick_references", return_value=[]))
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        enter_context(self, patch.object(catalog, "USER_ROOT", Path(folder)))  # never the user's own packs

    def generate(self, instruction):
        self.calls.append([getattr(instruction, field, None) for field in FIELDS])
        if instruction.diagnostic_stage == "dataset_v2:understanding":
            request = json.loads(instruction.user_message)["request"]
            return json.dumps({"path": "character", "summary": request, "fixed": request, "randomized": "places", "must": [],
                               "avoid": [], "characters": [{"label": "friend", "gender": "male", "custom": "", "pronoun": "he",
                                                            "count": 2, "known": False, "triggers": []}]})
        if instruction.diagnostic_stage != "dataset_v2:scenes":
            return "A finished prompt with everyone in it."
        user = composer_user(instruction.user_message)
        labels = [person["label"] for person in user["understanding"]["characters"]]
        return json.dumps({"scenes": [{
            "subjects": {label: {field: f"{field}{row['image']}{label[-1]}" for field in scenes.SUBJECT_FIELDS} for label in labels},
            "position": {label: "standing" for label in labels}, "actions": " and ".join(labels) + f" act{row['image']}",
            "space": f"place{row['image']}", "camera": f"camera{row['image']}", "extras": f"extra{row['image']}"}
            for row in user["images"]]})

    def digest(self, fields):
        self.calls.clear()
        data = request_packs(validate_dataset_draft({**default_dataset_draft(), "seed": 7, "seed_mode": "fixed", **fields},
                                                    generation=True))
        config, request = {"backend": "mock"}, GoatedPrompterRequest(idea="dataset", planning_mode="Direct",
                                                                     director_preset="general_director")
        quiet = lambda *_: None
        brief = understanding.understand(config, request, data, progress=quiet)
        written = scenes.write_scenes(config, request, brief, progress=quiet, vocabulary={"packs": data["vocabulary_packs"]})
        prompts.write_prompts(config, request, brief, written["scenes"], progress=quiet)
        return hashlib.sha256(json.dumps(self.calls, sort_keys=True).encode()).hexdigest()[:16]

    def test_the_messages_are_the_ones_sent_before(self):
        for name, fields in CASES.items():
            with self.subTest(case=name):
                self.assertEqual(self.digest(fields), DIGESTS[name])


if __name__ == "__main__":
    unittest.main()
