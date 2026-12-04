"""Loads twin/rules.yaml. Every module reads limits through load_rules; nobody hard-codes one.

Owner: A.
"""

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

DEFAULT_RULES_PATH = Path(__file__).with_name("rules.yaml")
RULES_PATH_ENV = "TWIN_RULES_PATH"
"""Environment variable that, when set, overrides DEFAULT_RULES_PATH."""


class RulesError(Exception):
    """The rules file is missing or invalid. str(error) is one plain sentence naming the file."""


class NeverRules(BaseModel):
    match: str
    scope: str
    keywords: list[str]
    fields: list[str]


class Ground(BaseModel):
    law: str
    may_change: list[str]
    values: list[str] = []
    ranges: dict[str, tuple[int, int]] = {}
    areas: list[str] = []
    reference: str | None = None
    skip_if_original_in_range: bool = False


class Rules(BaseModel):
    version: int
    job: dict[str, Any] = {}
    locked: list[str]
    free: dict[str, Any]
    never: NeverRules
    grounds: dict[str, Ground]
    name_pools: dict[str, list[str]]
    area_pools: dict[str, list[str]]
    """Area name -> streets. A pool may be empty until D fills it."""


def load_rules(path: Path | str | None = None) -> Rules:
    """Read and validate the rules file.

    Args:
        path: The YAML file. None means the TWIN_RULES_PATH environment variable if set,
            else DEFAULT_RULES_PATH.

    Returns:
        The validated rules.

    Raises:
        RulesError: the file does not exist, is not valid YAML, or does not match Rules.
            The message is one plain sentence naming the file, never a traceback.
    """
    if path is None:
        path = os.environ.get(RULES_PATH_ENV) or DEFAULT_RULES_PATH
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        raise RulesError(f"The rules file {path} does not exist or cannot be read.") from None
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        raise RulesError(f"The rules file {path} is not valid YAML.") from None
    try:
        return Rules.model_validate(data)
    except ValidationError as e:
        fields = sorted({".".join(str(p) for p in err["loc"]) or "(root)" for err in e.errors()})
        raise RulesError(
            f"The rules file {path} is missing or has invalid sections: {', '.join(fields[:5])}."
        ) from None
