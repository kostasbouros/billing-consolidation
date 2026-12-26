"""Widgets proposed by the AI from a request in someone's own words (ADR 0013). Pure: no database,
no HTTP, no provider.

The AI is told what may be chosen (choices, schema: both made from the registry) and answers with
settings only. read() then treats that answer like any other input: each widget goes through
validate_widget(), as one built by hand does. A name of a customer, company, product or service is
never sent to the AI or taken from it: it hands back the words of the request, and the portal
looks them up (app.db.proposals).
"""

import json
from typing import Any, Literal, TypedDict, get_args

from pydantic import ValidationError

from app.dashboards.catalogue import MEASURE, RefusedWidget, UnknownWidget, validate_widget
from app.dashboards.fields import FIELDS
from app.dashboards.measures import DIMENSIONS, MEASURES, SPLITS, Chart, Measure, Refusal, Sort
from app.dashboards.periods import Change

MAX_WIDGETS = 8
MAX_ROWS = 50
MONTHS = (3, 6, 12, 24)
YEARS = (2, 3, 5)
_NOTE_CHARS = 400

# What each number counts, in words for the AI. The screen's own definitions are in the web app.
COUNTS: dict[str, str] = {
    "devices": "all devices of the month, 3DT or AX, without inactive ones AX does not bill",
    "td_devices": "devices on the 3DTracking invoice, without inactive ones AX does not bill",
    "matched": "invoiced devices matched to an AX line, by ID or by vehicle",
    "unexplained": "invoiced devices with no AX line and no rule that explains them",
    "ended_line_still_invoiced": "invoiced devices whose AX lines have all ended",
    "ax_only": "devices billed in AX that are not on the 3DT invoice",
    "new_unexplained": "devices unexplained this month and not in the month before",
    "stuck_unexplained": "devices unexplained this month and in the month before",
    "silent_unexplained": "unexplained devices that have sent no data for a long time",
    "probable_swaps": "devices that look like a replaced unit of the same vehicle",
    "match_pct": "matched devices as a percentage of the devices on the 3DT invoice",
    "customers_gap": "number of customers whose unexplained and AX-only devices do not balance",
    "overdue_lines": "AX agreement lines whose next invoice is overdue",
    "active_not_billed": "active units that are neither invoiced nor in AX",
    "open_cases": "review cases that are open today",
    "connections": "customers' connections in AX: unique job numbers, charged or not, ended or not",
    "subscriptions": "customers' subscriptions in AX: every agreement line of a connection",
}
MEANS: dict[str, str] = {
    "customer": "the customer (AX billing customer, or the 3DT company without one)",
    "company": "the company name on the 3DT side",
    "product": "the product of the device, such as SFM or WITH U CAR",
    "service": "a 3DT service of the device",
    "region": "Greece or international",
    "business_line": "the AX business line, 41 or 49",
    "unit_status": "the unit's status in the 3DT unit listing",
    "outcome": "the result of the reconciliation for the device",
    "category": "the user's own rule category of the device",
    "distributor": "the 3DTracking distributor whose file the device came from",
}
OTHER_WIDGETS: dict[str, str] = {
    "connections_by_product": "connections and subscriptions of the month for each product",
    "connections_b2b": "B2B connections month by month: opening, new, disconnected, closing, churn",
    "connections_b2c": "B2C connections month by month: opening, new, disconnected, closing, churn",
    "trend_12m": "match %, unexplained and AX only over 12 months, in one chart",
    "top_customers_by_gap": "the customers with the largest gap; takes filters and rows",
}

Reason = Refusal | Literal["unknown_choice", "one_value_only"]


class LookUp(TypedDict):
    dimension: str  # or a column of the files
    text: str  # as in the request


class Widget(TypedDict):
    type: str
    config: dict[str, Any]
    look_up: list[LookUp]
    why: str


class Refused(TypedDict):
    type: str
    measure: str | None
    reason: Reason


class NotPossible(TypedDict):
    what: str
    why: str


class Proposal(TypedDict):
    widgets: list[Widget]
    refused: list[Refused]
    not_possible: list[NotPossible]
    left_out: int  # over MAX_WIDGETS


def _columns(m: Measure) -> str:
    """Which of the columns it takes, in a word: listing all 39 for each measure is long."""
    if not m.columns:
        return "none"
    return "all" if len(m.columns) == len(FIELDS) else "only those that start with ax."


def choices() -> str:
    """Everything the AI may choose from, as JSON. The same for everyone: no portal data."""
    measures = [
        {
            "key": m.key,
            "counts": COUNTS[m.key],
            "break_down_by": m.breakdowns,
            "filters": m.filters,
            "columns": _columns(m),
            "over_time": m.by_month,
        }
        for m in MEASURES.values()
        if m.status == "active"
    ]
    dimensions = [
        {
            "key": d.key,
            "is": MEANS[d.key],
            "values": d.values or "any name, as in the request",
            "can_be_blank": d.can_be_blank,
        }
        for d in DIMENSIONS.values()
    ]
    files = {"ax": "AX agreement line", "unit": "3DT unit listing", "invoice": "3DT invoice"}
    columns = {f.key: f"{files[f.source]}: {f.means}" for f in FIELDS.values()}
    return json.dumps(
        {
            "measures": measures,
            "dimensions": dimensions,
            "columns": columns,
            "other_widgets": OTHER_WIDGETS,
        },
        ensure_ascii=False,
    )


def _object(**properties: Any) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _one_of(*values: str) -> dict[str, Any]:
    return {"type": "string", "enum": list(values)}


def schema() -> dict[str, Any]:
    """The form of the answer. Every field is required; "", 0 or [] means not used."""
    text = {"type": "string"}
    active = [m.key for m in MEASURES.values() if m.status == "active"]
    widget = _object(
        type=_one_of(MEASURE, *OTHER_WIDGETS),
        measure=_one_of("", *active),
        break_down_by=_one_of("", *SPLITS),
        months={"type": "integer", "enum": [0, *MONTHS]},
        years={"type": "integer", "enum": [0, *YEARS]},
        change=_one_of("", *get_args(Change)),
        sort=_one_of("", *get_args(Sort)),
        chart=_one_of("", *get_args(Chart)),
        rows={"type": "integer"},
        filters={
            "type": "array",
            "items": _object(dimension=_one_of(*SPLITS), value=text, blank={"type": "boolean"}),
        },
        why=text,
    )
    return _object(
        widgets={"type": "array", "items": widget},
        not_possible={"type": "array", "items": _object(what=text, why=text)},
    )


class _Refused(Exception):  # noqa: N818 - reads as the condition
    def __init__(self, reason: Reason) -> None:
        super().__init__(reason)
        self.reason = reason


def _filters(given: list[dict[str, Any]]) -> tuple[dict[str, str], list[str], list[LookUp]]:
    """Fixed values, dimensions asked to be blank, and names still to look up."""
    values: dict[str, str] = {}
    blank: list[str] = []
    look_up: list[LookUp] = []
    dimensions = [f["dimension"] for f in given]
    if set(dimensions) - set(SPLITS):
        raise _Refused("unknown_choice")
    if len(set(dimensions)) < len(dimensions):
        raise _Refused("one_value_only")
    for f in given:
        key, value = f["dimension"], str(f["value"]).strip()
        allowed = SPLITS[key].values
        if f["blank"]:
            if not SPLITS[key].can_be_blank:
                raise _Refused("never_blank")
            blank.append(key)
        elif not value or (allowed is not None and value not in allowed):
            raise _Refused("unknown_choice")
        elif allowed is None:
            look_up.append(LookUp(dimension=key, text=value[:200]))
        else:
            values[key] = value
    return values, blank, look_up


def _widget(w: dict[str, Any]) -> Widget:
    type_, split, months, chart = w["type"], w["break_down_by"], w["months"], w["chart"]
    rows = max(0, min(MAX_ROWS, int(w["rows"])))
    values, blank, look_up = _filters(w["filters"])
    config: dict[str, Any] = {}
    if type_ == MEASURE:
        config["measure"] = w["measure"]
        config |= {"break_down_by": split} if split else {}
        config |= {"months": months} if months else {}
        config |= {"years": w["years"]} if w["years"] else {}
        config |= {"change": w["change"]} if w["change"] else {}
        config |= {"sort": w["sort"]} if w["sort"] and split else {}
        config |= {"limit": rows} if rows and split else {}
        config |= {"blank": blank} if blank else {}
    elif type_ in OTHER_WIDGETS:
        # What this type has no setting for is refused: without it the widget would show, under
        # the same words, something else.
        if split:
            raise _Refused("breakdown_not_allowed")
        if months or w["years"] or w["change"]:
            raise _Refused("months_not_allowed")
        dimensions = {f["dimension"] for f in w["filters"]}
        if blank or dimensions - (DIMENSIONS.keys() if type_ == "top_customers_by_gap" else set()):
            raise _Refused("filter_not_allowed")
        config |= {"n": rows} if rows and type_ == "top_customers_by_gap" else {}
    else:
        raise _Refused("unknown_choice")
    if values:
        config["filters"] = values

    def check(config: dict[str, Any]) -> None:
        # With the names still to look up in place: whether a filter is allowed does not depend
        # on its value.
        named = {**values, **{n["dimension"]: n["text"] for n in look_up}}
        validate_widget(type_, 1, {**config, "filters": named} if named else config)

    try:
        check(config)
    except RefusedWidget as exc:
        raise _Refused(exc.reason) from None
    except (UnknownWidget, ValidationError):
        raise _Refused("unknown_choice") from None
    if type_ == MEASURE and chart:
        try:
            check({**config, "chart": chart})
            config["chart"] = chart
        except (RefusedWidget, ValidationError):
            pass  # only how it is drawn: the portal picks a chart that fits
    return Widget(type=type_, config=config, look_up=look_up, why=str(w["why"])[:_NOTE_CHARS])


def read(answer: dict[str, Any]) -> Proposal:
    """The AI's answer, checked. KeyError or TypeError if it does not have the agreed form."""
    out = Proposal(widgets=[], refused=[], not_possible=[], left_out=0)
    for w in answer["widgets"][:MAX_WIDGETS]:
        try:
            out["widgets"].append(_widget(w))
        except _Refused as exc:
            measure = w["measure"] if w["measure"] in MEASURES else None
            out["refused"].append(Refused(type=w["type"], measure=measure, reason=exc.reason))
    out["left_out"] = len(answer["widgets"][MAX_WIDGETS:])
    out["not_possible"] = [
        NotPossible(what=str(n["what"])[:_NOTE_CHARS], why=str(n["why"])[:_NOTE_CHARS])
        for n in answer["not_possible"][:MAX_WIDGETS]
    ]
    return out
