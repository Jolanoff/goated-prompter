"""Prompt-engine model labels."""

PROMPT_MODEL_QWEN = "Qwen 3.5 9B"
PROMPT_MODEL_QWEN_UNCENSORED = "Qwen 3.5 9B — Uncensored"
PROMPT_MODEL_QWEN_AGGRESSIVE = "Qwen 3.5 9B — HauhauCS Aggressive"
PROMPT_MODEL_GEMMA = "Gemma 3 12B"
PROMPT_MODEL_NAMES = (
    PROMPT_MODEL_QWEN,
    PROMPT_MODEL_QWEN_UNCENSORED,
    PROMPT_MODEL_QWEN_AGGRESSIVE,
    PROMPT_MODEL_GEMMA,
    "Custom",
)
DIRECTOR_AI_NAMES = ("Default", "Uncensored", "Gemma", "Custom")
# Tokens a local prompt model loads with: room for the longest structured answer (a Dataset scene batch) plus its
# input. A profile, the config file or a Custom model can set their own.
DEFAULT_CONTEXT_SIZE = 65536
