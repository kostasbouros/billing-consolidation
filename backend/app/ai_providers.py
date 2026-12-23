"""Language-model providers for the monthly summary (Phase 10 spec, ADR 0007). Off by default.

A provider turns the month's facts (counts only, app.db.summary) into a short text. It is
chosen by AI_SUMMARY_PROVIDER; unset or empty means the feature is off. Today there is one,
"anthropic" (Claude, through the official SDK, approved 2026-12-23). Another provider is one
more class with the same summarize() method, plus a line in get_provider().
"""

import importlib
from typing import Any, Protocol

from app.config import Settings
from app.db.jobs import PermanentJobError

SYSTEM = (
    "You write the monthly summary of a billing reconciliation for G4S Mobility's billing team. "
    "The input is JSON with this month's headline counts, last month's, and the review cases. "
    "Write 120 to 200 words of plain prose, no headings or lists: what changed since last "
    "month and by how much, which numbers need attention (unexplained devices, customers with "
    "a gap, cases left open or overdue), and nothing you cannot read in the input. Every number "
    "you give must appear in the input or be the difference of two that do. If last month is "
    "missing, say it is the first month. Write in {language}."
)
LANGUAGES = {"el": "Greek", "en": "English"}


class Provider(Protocol):
    model: str

    async def summarize(self, facts_json: str, lang: str) -> str: ...


class AnthropicProvider:
    """Claude via the Messages API. Credentials come from the environment (ANTHROPIC_API_KEY),
    read by the SDK itself, never from code or the database."""

    def __init__(self, model: str, timeout_s: float) -> None:
        self.model = model
        self._sdk: Any = importlib.import_module("anthropic")
        self._client = self._sdk.AsyncAnthropic(timeout=timeout_s, max_retries=2)

    async def summarize(self, facts_json: str, lang: str) -> str:
        sdk, client = self._sdk, self._client
        if not (client.api_key or client.auth_token or client.credentials):
            # The SDK would raise a bare TypeError on each of the job's attempts.
            raise PermanentJobError("no Anthropic API key is set (ANTHROPIC_API_KEY)")
        try:
            response = await self._client.beta.messages.create(
                model=self.model,
                max_tokens=4000,
                system=SYSTEM.format(language=LANGUAGES[lang]),
                messages=[{"role": "user", "content": facts_json}],
                output_config={"effort": "medium"},
                # On a policy decline the API re-runs the request on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except (
            sdk.BadRequestError,
            sdk.AuthenticationError,
            sdk.PermissionDeniedError,
            sdk.NotFoundError,
        ) as exc:
            # Retrying cannot help; the job fails with the error type and status only.
            raise PermanentJobError(f"{type(exc).__name__} ({exc.status_code})") from None
        if response.stop_reason == "refusal":
            raise PermanentJobError("the model declined to write the summary")
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if not text:
            raise PermanentJobError(f"no text in the response ({response.stop_reason})")
        return text


def get_provider(settings: Settings) -> Provider | None:
    """The configured provider, or None when the summary is off."""
    if not settings.ai_summary_provider:
        return None
    if settings.ai_summary_provider == "anthropic":
        return AnthropicProvider(settings.ai_summary_model, settings.ai_summary_timeout_s)
    raise ValueError(f"unknown AI_SUMMARY_PROVIDER '{settings.ai_summary_provider}'")
