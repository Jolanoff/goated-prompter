"""The interfaces a tab calls on a target model. Nothing here imports a tab or a target."""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class DatasetTarget:
    """What a target model gives the Dataset tab when it deals and writes a set itself.

    name         the canonical target name ("Krea 2"), also the output format the writer's answer is read as
    stage        the diagnostic stage of its writing calls
    applies      (brief, plan, guided) -> whether this target deals and writes the set
    group_sizes  (draft data) -> the casts an unnumbered group may be sized to, () when it sizes none
    deal         (session, brief, plan, total, rng, *, checkpoint, progress) -> {slot: scene}
    dealt        (scenes) -> whether these scenes were dealt by this target
    instruction  (brief, scene, family, problem=None, seed=None) -> one image's PromptInstruction
    finish       (prompt, scene) -> the written prompt with what the target adds by code, before the triggers
    """
    name: str
    stage: str
    applies: Callable
    group_sizes: Callable
    deal: Callable
    dealt: Callable
    instruction: Callable
    finish: Callable = lambda prompt, scene: prompt
