# Custom harness for Organize GUI (OrGui).
# Edit this file, then select it in LLM settings -> Rule-generation harness ->
# Custom harness. The app executes this file as trusted local Python code.
# HARNESS_API_VERSION = 1 is required.

from organize_harness import (
    GENERATION_MAX_REPLY_CHARS,
    HARNESS_API_VERSION as BUILTIN_API_VERSION,
    ORGANIZE_V3_SYSTEM_PROMPT,
    extract_refusal as builtin_extract_refusal,
    generation_safety_errors as builtin_generation_safety_errors,
    sanitize_and_validate_rule as builtin_sanitize_and_validate_rule,
)

HARNESS_API_VERSION = BUILTIN_API_VERSION
__version__ = "my-harness-1"

# Change the instructions given to the LLM. Keep the safety-policy wording if
# you still want the model to refuse sabotage requests.
SYSTEM_PROMPT = (
    ORGANIZE_V3_SYSTEM_PROMPT
    + "\n8. USER HARNESS EXTRA RULES:\n"
    + "   - Prefer moving files into ~/Downloads/Sorted/ when the user is unsure.\n"
    + "   - Answer in YAML only.\n"
)
MAX_REPLY_CHARS = GENERATION_MAX_REPLY_CHARS


def sanitize_and_validate_rule(raw_yaml_or_dict):
    # Replace with your own validator if you want a different YAML contract.
    return builtin_sanitize_and_validate_rule(raw_yaml_or_dict)


def generation_safety_errors(rule, *, home=None):
    # A custom harness may enforce its own safety policy. The app's fat-finger
    # guard still uses the verified built-in risk assessment separately.
    return builtin_generation_safety_errors(rule, home=home)


def extract_refusal(text):
    return builtin_extract_refusal(text)
