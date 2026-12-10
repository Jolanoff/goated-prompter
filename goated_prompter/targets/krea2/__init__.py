"""Krea 2 (targets/krea2/): what code deals for it (choices.py), how its prompts are written (rules.py) and its
Dataset path (dataset.py)."""

from ..base import DatasetTarget
from . import dataset

KREA2 = DatasetTarget(name=dataset.KREA_TARGET, stage="dataset:krea", applies=dataset.krea_applies,
                      group_sizes=dataset.krea_group_sizes, deal=dataset.krea_scenes, dealt=dataset.krea_written,
                      instruction=dataset.krea_instruction, finish=dataset.krea_finish,
                      problem=dataset.krea_problem, names=dataset.krea_names)
