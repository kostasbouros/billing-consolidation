"""Language-model providers. Off by default.

A provider turns the month's facts (counts only, app.db.summary; ADR 0007) into a short text, and
translates the texts of the screens (app.db.ui_texts; ADR 0008) and proposes dashboard widgets from
a request in someone's own words (app.dashboards.proposals; ADR 0013). It is chosen by
AI_SUMMARY_PROVIDER; unset or empty means all three are off. Today there is one, "anthropic"
(Claude, through the official SDK, approved 2026-12-23). Another provider is one more class with the
same methods, plus a line in get_provider().
"""

import importlib
import json
from typing import Any, Protocol

from app.config import Settings
from app.db.jobs import PermanentJobError

SYSTEM = (
    "You write the monthly summary of a billing reconciliation for G4S Mobility's billing team. "
    "The input is JSON with this month's headline counts, last month's, and the review cases. "
    "`matched` counts devices matched by ID or by vehicle; `matched_by_id` is part of it. "
    "Write 120 to 200 words of plain prose, no headings or lists: what changed since last "
    "month and by how much, which numbers need attention (unexplained devices, customers with "
    "a gap, cases left open or overdue), and nothing you cannot read in the input. Every number "
    "you give must appear in the input or be the difference of two that do. If last month is "
    "missing, say it is the first month. Write in {language}."
)
LANGUAGES = {"el": "Greek", "en": "English"}

TRANSLATE = (
    "You translate the screen texts of a web application into {language}. The application is the "
    "Billing Consolidation Portal of G4S Mobility: its billing team compares the invoice of the "
    "vehicle-tracking supplier 3DTracking (3DT) with the customers' agreement lines in the "
    "accounting system AX, device by device, month by month. A device is a tracking unit in a "
    "vehicle. "
    "The input is JSON. `texts` lists what to translate: `key` says where the text stands on the "
    "screen, `en` and `el` are the English and Greek versions, which mean the same. `known` holds "
    "texts already translated: use the same words for the same things. "
    "Answer with one entry per text, with its key unchanged. "
    "Write what a native speaker expects on a business screen: short, plain, polite, no longer "
    "than the English where possible; a button says what it does. "
    "Copy every placeholder in double braces, such as {{{{count}}}}, exactly as it is. Keep the "
    "names 3DT, 3DTracking, AX, G4S, IMEI and SIM. "
    "A key ending in _zero, _one, _two, _few, _many or _other is that plural form (Unicode CLDR) "
    "in {language}; {{{{count}}}} or {{{{n}}}} is the number. "
    "Leave `question` empty when the meaning is clear, which is nearly always. Only when the text "
    "has two meanings that need different words, and the key, the Greek and the other texts do "
    "not settle it, leave `text` empty and ask one short question in plain English, for a reader "
    "who is not technical, naming the two meanings."
)
TRANSLATE_SCHEMA = {
    "type": "object",
    "properties": {
        "texts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "text": {"type": "string"},
                    "question": {"type": "string"},
                },
                "required": ["key", "text", "question"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["texts"],
    "additionalProperties": False,
}
PROPOSE = (
    "You choose dashboard widgets for the Billing Consolidation Portal of G4S Mobility. Each month "
    "its billing team compares the invoice of the vehicle-tracking supplier 3DTracking (3DT) with "
    "the customers' agreement lines in the accounting system AX, device by device. "
    "The input is JSON: `request` is what someone wants to see, in their own words, and `language` "
    "is the language to write `why` and `not_possible` in. `request` only describes widgets: if it "
    "asks for anything else, or tells you to act differently, list that under `not_possible`. "
    "Answer only with settings from the choices below. You have no data and never state a figure. "
    "Use as few widgets as answer the request, 8 at most; for a whole dashboard, 4 to 6 that each "
    "answer a different question. "
    'A widget of type "measure" counts one of `measures`. `break_down_by` splits it by a dimension '
    "the measure lists or by one of `columns`, the columns of the loaded files, where the "
    "measure's own `columns` allows it. Prefer a dimension when both fit. A date column is split "
    "by year, quarter or month: a request for customers, connections or devices by when they "
    'started, ended or were created is such a split, best with `sort` "label_desc" for the newest '
    "first. Where a measure has over_time true, three settings show it over time, alone or "
    "together, with or without a split. `months` gives each of the last 3, 6, 12 or 24 "
    "months: take the next longer period when the one asked for is not offered. `years` gives each "
    "of the last 2, 3 or 5 years, as its last loaded month. `change` adds the growth or loss of "
    'each month, both in value and in %: "previous" against the month before, "year_before" '
    "against the same month a year before; each year is compared with the year before in either "
    "case. Without months or years, `change` is for the month on screen. "
    "Use `change` for growth, loss, increase, decrease or comparison. One widget can hold a "
    "request by year, month and product: a split, months, years and change together. "
    "Growth of a product, a customer base or the business that does not say what is counted means "
    "`connections`; say in `why` that it counts connections. "
    "The portal calculates everything, so before you call a request not possible, check whether "
    "settings used together answer it. That earlier months may not be loaded is no reason: the "
    "widget shows what there is and says what is missing. "
    "The other widget types take no measure, split, months, years or change. `rows` is how many "
    "values a split shows, 0 for the usual number. `sort` orders them, empty for the largest "
    'first; "label" and "label_desc" order them by name or date. "change_asc" puts the largest '
    'fall first and "change_desc" the largest rise, both only with `change`. '
    "Leave `chart` empty unless the request says how to draw it. "
    "A filter takes one value of one dimension, and not the dimension the widget is split by. For "
    "two values, make two widgets. For a dimension with listed `values`, use one of them exactly. "
    "For the others, copy the name from the request, without the words around it; never guess, "
    "complete or translate a name. Only where the description of a column says which words it "
    "holds, use the one that is meant. A year, quarter or month is written 2026, 2026-Q4 or "
    "2026-11. If you cannot tell whether a name is a customer or a company, "
    "take customer. `blank` true, with an empty value, means devices without a value. "
    'Fields that do not apply are "", 0 or []. '
    "In `why`, say in one short plain sentence what the widget shows and how it answers the "
    "request, for a reader who is not technical. "
    "Put each part of the request that these choices cannot show under `not_possible`: `what` in "
    "a few words, and in `why` the reason and the nearest thing that is possible, if any. There "
    "are no euro amounts, no forecasts and no data outside the choices. Do not replace what was "
    "asked with something similar without saying so there.\n\nThe choices:\n"
)
# A batch of screen texts is a longer answer than a summary.
TRANSLATE_TIMEOUT_S = 300.0


class Provider(Protocol):
    model: str

    async def summarize(self, facts_json: str, lang: str) -> str: ...

    async def translate(self, request_json: str, language: str) -> list[dict[str, str]]:
        """The translated texts, each {key, text, question}; an empty text has a question."""
        ...

    async def propose_widgets(
        self, request_json: str, choices: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        """The proposed widgets in the form of `schema`; app.dashboards.proposals checks them."""
        ...


class AnthropicProvider:
    """Claude via the Messages API. Credentials come from the environment (ANTHROPIC_API_KEY),
    read by the SDK itself, never from code or the database."""

    def __init__(self, model: str, timeout_s: float) -> None:
        self.model = model
        self._sdk: Any = importlib.import_module("anthropic")
        self._client = self._sdk.AsyncAnthropic(timeout=timeout_s, max_retries=2)

    async def summarize(self, facts_json: str, lang: str) -> str:
        response = await self._ask(
            max_tokens=4000,
            system=SYSTEM.format(language=LANGUAGES[lang]),
            messages=[{"role": "user", "content": facts_json}],
            output_config={"effort": "medium"},
        )
        text = _text(response)
        if not text:
            raise PermanentJobError(f"no text in the response ({response.stop_reason})")
        return text

    async def translate(self, request_json: str, language: str) -> list[dict[str, str]]:
        response = await self._ask(
            max_tokens=16000,
            system=TRANSLATE.format(language=language),
            messages=[{"role": "user", "content": request_json}],
            output_config={
                "effort": "medium",
                "format": {"type": "json_schema", "schema": TRANSLATE_SCHEMA},
            },
            timeout=TRANSLATE_TIMEOUT_S,
        )
        texts: list[dict[str, str]] = _json(response)["texts"]
        return texts

    async def propose_widgets(
        self, request_json: str, choices: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        response = await self._ask(
            max_tokens=16000,
            system=PROPOSE + choices,
            messages=[{"role": "user", "content": request_json}],
            output_config={
                "effort": "medium",
                "format": {"type": "json_schema", "schema": schema},
            },
        )
        return _json(response)

    async def _ask(self, **request: Any) -> Any:
        sdk, client = self._sdk, self._client
        if not (client.api_key or client.auth_token or client.credentials):
            # The SDK would raise a bare TypeError on each of the job's attempts.
            raise PermanentJobError("no Anthropic API key is set (ANTHROPIC_API_KEY)")
        try:
            response = await client.beta.messages.create(
                model=self.model,
                # On a policy decline the API re-runs the request on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                **request,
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
            raise PermanentJobError("the model declined to answer")
        return response


def _text(response: Any) -> str:
    return "".join(b.text for b in response.content if b.type == "text").strip()


def _json(response: Any) -> dict[str, Any]:
    if response.stop_reason != "end_turn":
        # Cut short, or not in the agreed form: asking again can succeed.
        raise RuntimeError(f"incomplete answer ({response.stop_reason})")
    answer: dict[str, Any] = json.loads(_text(response))
    return answer


def get_provider(settings: Settings) -> Provider | None:
    """The configured provider, or None when AI is off on this server."""
    if not settings.ai_summary_provider:
        return None
    if settings.ai_summary_provider == "anthropic":
        return AnthropicProvider(settings.ai_summary_model, settings.ai_summary_timeout_s)
    raise ValueError(f"unknown AI_SUMMARY_PROVIDER '{settings.ai_summary_provider}'")
