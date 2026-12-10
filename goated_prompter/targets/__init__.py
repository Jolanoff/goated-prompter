"""Target models: one folder per model the app writes prompts for (targets/<model>/), with what several of them
use in targets/shared/. A tab reaches a target only through this registry and the interfaces in base.py.

Today the Dataset tab has one target of its own, Krea 2 (krea2/); every other set is written by the Builder.
"""

from .krea2 import KREA2

# The targets with a Dataset path of their own, asked in order.
DATASET_TARGETS = (KREA2,)


def dataset_target_for(brief, plan, guided):
    """The target that deals and writes this Dataset set itself, or None when the Builder writes it."""
    return next((target for target in DATASET_TARGETS if target.applies(brief, plan, guided)), None)


def dataset_target_of(scenes):
    """The target whose path dealt these scenes, so it writes their final prompts; None for scenes the scene writer
    wrote."""
    return next((target for target in DATASET_TARGETS if target.dealt(scenes)), None)


def dataset_group_sizes(data):
    """The casts an unnumbered group may be sized to for the draft's target (understanding.fit_group), () when no
    target sizes it."""
    for target in DATASET_TARGETS:
        if (sizes := target.group_sizes(data)):
            return sizes
    return ()
