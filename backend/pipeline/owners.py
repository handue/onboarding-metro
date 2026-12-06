"""Owner assignment for onboarding map stations.

Each station is assigned an owner: HR, Manager, Buddy or IT.
The model is called once per station; any station the model answers with an
invalid value (after 2 attempts) or cannot reach falls back to rule_owner().

Public API
----------
rule_owner(station) -> str
assign_owners(map_data, generate_fn=None) -> tuple[dict, dict]
"""

from __future__ import annotations

import copy
import json
import logging
import re

from pipeline.llm import ModelUnreachableError
from pipeline.llm import generate as _default_generate

logger = logging.getLogger(__name__)

OWNERS = ("HR", "Manager", "Buddy", "IT")

# ---------------------------------------------------------------------------
# Rule-based fallback
# ---------------------------------------------------------------------------

_IT_KEYWORDS = (
    "laptop",
    "okta",
    "vpn",
    "password",
    "2fa",
    "two-factor",
    "github",
    "it helpdesk",
    "account",
)

_LINE_DEFAULTS = {
    "tools": "IT",
    "people": "Manager",
    "policies": "HR",
}


def rule_owner(station: dict) -> str:
    """Return the rule-based owner for *station*."""
    text = " ".join(
        [
            station.get("name", ""),
            " ".join(station.get("tasks", [])),
            " ".join(src.get("quote", "") for src in station.get("sources", [])),
        ]
    ).lower()

    if "buddy" in text:
        return "Buddy"

    # "manager" but NOT "password manager"
    # Remove "password manager" occurrences before checking for manager.
    text_no_pm = text.replace("password manager", "")
    if "manager" in text_no_pm:
        return "Manager"

    for kw in _IT_KEYWORDS:
        if kw in text:
            return "IT"

    return _LINE_DEFAULTS.get(station.get("line", ""), "HR")


# ---------------------------------------------------------------------------
# JSON schema for the model call
# ---------------------------------------------------------------------------

_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string"},
        "owner": {"type": "string", "enum": list(OWNERS)},
    },
    "required": ["reason", "owner"],
}

_SYSTEM = "You assign onboarding steps to owners. Answer only with JSON."

_DEFINITIONS = (
    "Owners:\n"
    "- IT: company accounts, passwords, two-factor, VPN, laptops, installing or configuring "
    "software and tools.\n"
    "- HR: employment paperwork, company-wide policies and training, benefits, orientation, "
    "equipment rules.\n"
    "- Manager: role-specific goals and meetings, 1:1s, granting team access, "
    "team-specific training.\n"
    "- Buddy: day-to-day help, team chat and rituals, informal introductions.\n\n"
)


def _build_prompt(station: dict) -> str:
    sources = station.get("sources", [])
    quote = sources[0].get("quote", "") if sources else ""
    tasks_str = "; ".join(station.get("tasks", []))
    name = station.get("name", "")
    body = f"Onboarding step: {name}\n" f"Tasks: {tasks_str}\n" f'Source: "{quote}"\n\n'
    return (
        _DEFINITIONS + body + "Who makes sure the new hire completes this step? "
        "Judge by what the step asks the new hire to do. "
        "Give a one-sentence reason, then the owner."
    )


def _parse_json(text: str) -> dict | None:
    """Try to extract a JSON object from *text*; return None on failure."""
    try:
        return json.loads(text.strip())
    except (json.JSONDecodeError, ValueError):
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            return json.loads(m.group())
        except (json.JSONDecodeError, ValueError):
            pass
    return None


# ---------------------------------------------------------------------------
# assign_owners
# ---------------------------------------------------------------------------


def assign_owners(
    map_data: dict,
    generate_fn=None,
) -> tuple[dict, dict]:
    """Assign an owner to every station in *map_data*.

    Returns (updated_map, stats) where stats = {"by_model": int, "by_rule": int}.
    Input is not mutated.
    """
    if generate_fn is None:
        generate_fn = _default_generate

    result = copy.deepcopy(map_data)
    stations = result.get("stations", [])

    by_model = 0
    by_rule = 0
    model_alive = True  # set False on ModelUnreachableError; skip remaining calls

    for station in stations:
        owner = None

        if model_alive:
            prompt = _build_prompt(station)
            try:
                for _attempt in range(2):
                    raw = generate_fn(prompt, system=_SYSTEM, json_schema=_JSON_SCHEMA)
                    parsed = _parse_json(raw)
                    if parsed is not None:
                        candidate = parsed.get("owner")
                        if candidate in OWNERS:
                            owner = candidate
                            break
            except ModelUnreachableError:
                model_alive = False

        if owner is not None:
            station["owner"] = owner
            by_model += 1
        else:
            station["owner"] = rule_owner(station)
            by_rule += 1

    stats = {"by_model": by_model, "by_rule": by_rule}
    return result, stats
