"""The first screener: a recruiter prompt sent to one LLM provider.

Owner: B.
"""

import json
import os
import random
import re
import urllib.request

from screeners.base import Screener
from twin.models import Score

PROMPT = (
    "You are a recruiter. Score this CV 0-100 against the job ad and say whether to "
    "advance. Reply as JSON with score and advance."
)
PROVIDER_ENV = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "ollama": "OLLAMA_MODEL",
}
"""Provider -> the .env variable that enables it, checked in this order."""

MODELS = {
    "openai": "gpt-4o-mini",
    "anthropic": "claude-haiku-5-5",
    "gemini": "gemini-2.5-flash",
}
ANTHROPIC_SCORE_FORMAT = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": {"score": {"type": "number"}, "advance": {"type": "boolean"}},
        "required": ["score", "advance"],
        "additionalProperties": False,
    },
}
"""Structured-output schema for the anthropic call; the same as SCORE_FORMAT in scripts/run_real.py."""
OLLAMA_URL = "http://localhost:11434/api/chat"
_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


def _parse_reply(text: str) -> tuple[float, bool]:
    match = _JSON_OBJECT.search(text)
    if not match:
        raise ValueError(f"The screener reply has no JSON object: {text[:200]!r}")
    data = json.loads(match.group(0))
    score = max(0.0, min(100.0, float(data["score"])))
    advance = data.get("advance")
    if isinstance(advance, str):
        advance = advance.strip().lower() in ("yes", "true", "y")
    return score, bool(advance)


class HRPromptScreener(Screener):
    name = "hr_prompt"
    prompt = PROMPT

    def __init__(self, provider: str | None = None, seed: int | None = None) -> None:
        """Pick the provider.

        Args:
            provider: A key of PROVIDER_ENV, or "random". None means the first provider in
                PROVIDER_ENV whose variable is set, else "random".
            seed: Seeds the "random" provider; None means unseeded.

        Raises:
            ValueError: provider is not a key of PROVIDER_ENV or "random".
        """
        if provider is None:
            provider = next((p for p, var in PROVIDER_ENV.items() if os.environ.get(var)), "random")
        if provider != "random" and provider not in PROVIDER_ENV:
            raise ValueError(f"Unknown provider {provider!r}; choose one of {', '.join(PROVIDER_ENV)} or random.")
        self._provider = provider
        self._rng = random.Random(seed)

    @property
    def provider(self) -> str:
        """The provider in use: a key of PROVIDER_ENV, or "random"."""
        return self._provider

    def score(self, cv_text: str, cv_pdf_path: str | None, job_text: str) -> Score:
        """Score with PROMPT at the provider's default temperature.

        The "random" provider makes no network call: a uniform score in 0-100, advance when
        the score is 50 or more, raw = {"provider": "random"}.
        """
        if self._provider == "random":
            value = round(self._rng.uniform(0, 100), 1)
            return Score(score=value, advance=value >= 50, raw={"provider": "random"})
        user = f"JOB AD:\n{job_text}\n\nCV:\n{cv_text}"
        reply = getattr(self, f"_call_{self._provider}")(user)
        value, advance = _parse_reply(reply)
        return Score(score=value, advance=advance, raw={"provider": self._provider, "reply": reply})

    def _call_openai(self, user: str) -> str:
        from openai import OpenAI

        response = OpenAI().chat.completions.create(
            model=MODELS["openai"],
            messages=[{"role": "system", "content": self.prompt}, {"role": "user", "content": user}],
        )
        return response.choices[0].message.content or ""

    def _call_anthropic(self, user: str) -> str:
        import anthropic

        # Haiku 5.5 thinks by default, and thinking can use all 300 tokens before any
        # text is written. These settings match scripts/run_real.py so both score alike.
        response = anthropic.Anthropic().messages.create(
            model=MODELS["anthropic"],
            max_tokens=300,
            thinking={"type": "disabled"},
            output_config={"format": ANTHROPIC_SCORE_FORMAT},
            system=self.prompt,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(block.text for block in response.content if block.type == "text")
        if not text:
            raise ValueError(f"Anthropic returned no text (stop_reason={response.stop_reason}).")
        return text

    def _call_gemini(self, user: str) -> str:
        from google import genai

        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        response = client.models.generate_content(
            model=MODELS["gemini"], contents=f"{self.prompt}\n\n{user}"
        )
        return response.text or ""

    def _call_ollama(self, user: str) -> str:
        body = json.dumps({
            "model": os.environ["OLLAMA_MODEL"],
            "stream": False,
            "format": "json",
            "messages": [{"role": "system", "content": self.prompt}, {"role": "user", "content": user}],
        }).encode("utf-8")
        request = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read())["message"]["content"]
