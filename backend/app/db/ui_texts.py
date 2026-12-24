"""Texts of the screens in further languages, and corrections of the built-in ones (ADR 0008).

The originals (English and Greek) live in the web app, which sends them along; the table holds
only what was added. The AI fills in what is missing and never touches a person's text. A text it
is unsure of, or one that lost a {{placeholder}}, stays empty until a person writes it.
"""

import asyncio
import json
from collections.abc import Iterable
from datetime import datetime
from typing import Any, TypedDict

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai_providers import Provider
from app.db import jobs
from app.db.models import Job, UiLanguage, UiText
from app.ui_languages import BUILT_IN, LANGUAGES, placeholders

TRANSLATE_JOB = "ui_translate"
BATCH = 80
AT_ONCE = 4  # requests to the provider at the same time
# Shorter than jobs.STALE_AFTER: a slow provider must not get the job started a second time beside
# the first. The batches done by then are kept.
TIME_LIMIT_S = 20 * 60.0
KNOWN_MAX_CHARS = 40  # labels short enough to carry the terms from one batch to the next


class SourceText(TypedDict):
    key: str
    en: str
    el: str


async def enabled_languages(db: AsyncSession) -> set[str]:
    codes = await db.scalars(select(UiLanguage.code).where(UiLanguage.enabled))
    return {c for c in codes if c in LANGUAGES}


async def shown(db: AsyncSession) -> dict[str, dict[str, str]]:
    """The saved texts of every language people can choose, by language and key."""
    out: dict[str, dict[str, str]] = {
        code: {} for code in (*BUILT_IN, *sorted(await enabled_languages(db)))
    }
    rows = await db.execute(
        select(UiText.lang, UiText.key, UiText.text).where(
            UiText.lang.in_(out), UiText.text.is_not(None)
        )
    )
    for lang, key, value in rows:
        out[lang][key] = value or ""
    return out


async def rows_of(db: AsyncSession, lang: str) -> list[UiText]:
    return list(await db.scalars(select(UiText).where(UiText.lang == lang).order_by(UiText.key)))


async def get_text(db: AsyncSession, lang: str, key: str) -> UiText | None:
    return await db.scalar(
        select(UiText).where(UiText.lang == lang, UiText.key == key).with_for_update()
    )


async def save_person(db: AsyncSession, lang: str, key: str, english: str, value: str) -> UiText:
    values = {"text": value, "question": None, "source": "person", "english": english}
    statement = (
        insert(UiText)
        .values(lang=lang, key=key, **values)
        .on_conflict_do_update(
            index_elements=[UiText.lang, UiText.key], set_={**values, "updated_at": func.now()}
        )
        .returning(UiText)
    )
    saved = await db.scalar(statement, execution_options={"populate_existing": True})
    assert saved is not None  # noqa: S101 - an upsert always returns its row
    return saved


async def remove(db: AsyncSession, lang: str, key: str) -> None:
    await db.execute(delete(UiText).where(UiText.lang == lang, UiText.key == key))


async def language(db: AsyncSession, code: str) -> UiLanguage:
    """The language's row, made on first use and locked for the caller's change."""
    await db.execute(
        insert(UiLanguage).values(code=code).on_conflict_do_nothing(index_elements=["code"])
    )
    return (
        await db.scalars(select(UiLanguage).where(UiLanguage.code == code).with_for_update())
    ).one()


async def to_translate(
    db: AsyncSession, lang: str, texts: Iterable[SourceText]
) -> list[SourceText]:
    """Those with no translation yet, and those the AI made from an English that has changed."""
    have = {r.key: r for r in await rows_of(db, lang)}

    def due(t: SourceText) -> bool:
        row = have.get(t["key"])
        return row is None or (row.source == "ai" and row.english != t["en"])

    return [t for t in texts if due(t)]


async def last_job(db: AsyncSession, lang: str) -> tuple[bool, str | None]:
    """Whether the AI is translating into the language, and why the last attempt failed."""
    job = await db.scalar(
        select(Job)
        .where(Job.kind == TRANSLATE_JOB, Job.payload["lang"].astext == lang)
        .order_by(Job.id.desc())
        .limit(1)
    )
    if job is None:
        return False, None
    if job.status in ("queued", "running"):
        return True, None
    failed = job.status == "failed" and job.last_error is not None
    return False, (job.last_error or "").removeprefix("PermanentJobError: ") if failed else None


async def start(
    db: AsyncSession, lang: str, texts: list[SourceText], *, now: datetime, user_id: int
) -> int | None:
    """Add the job; None when one for the language is waiting or running."""
    # Two presses at once must not pay twice.
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"{TRANSLATE_JOB}:{lang}"))))
    if (await last_job(db, lang))[0]:
        return None
    payload = {"lang": lang, "texts": texts}
    return await jobs.add_job(
        db, TRANSLATE_JOB, payload, now=now, max_attempts=3, created_by=user_id
    )


def _batches(texts: list[SourceText]) -> tuple[list[SourceText], list[list[SourceText]]]:
    """The shortest texts (labels) first, since they set the terms; then the rest in order."""
    first = sorted(texts, key=lambda t: len(t["en"]))[:BATCH]
    taken = {t["key"] for t in first}
    rest = [t for t in texts if t["key"] not in taken]
    return first, [rest[i : i + BATCH] for i in range(0, len(rest), BATCH)]


async def _save_answers(
    db: AsyncSession, lang: str, batch: list[SourceText], answers: list[dict[str, str]]
) -> None:
    by_key = {a["key"]: a for a in answers}
    rows = []
    for t in batch:
        answer = by_key.get(t["key"], {})
        value: str | None = answer.get("text", "").strip()
        if not value or placeholders(value) != placeholders(t["en"]):
            value = None
        question = None if value else answer.get("question", "").strip() or None
        rows.append(
            {
                "lang": lang,
                "key": t["key"],
                "text": value,
                "question": question,
                "source": "ai",
                "english": t["en"],
            }
        )
    statement = insert(UiText).values(rows)
    new = statement.excluded
    await db.execute(
        statement.on_conflict_do_update(
            index_elements=[UiText.lang, UiText.key],
            set_={
                "text": new.text,
                "question": new.question,
                "english": new.english,
                "updated_at": func.now(),
            },
            # A person may have written it while the AI was at work.
            where=UiText.source == "ai",
        )
    )


def translate_handler(provider: Provider) -> jobs.Handler:
    async def handle(
        payload: dict[str, Any], sm: async_sessionmaker[AsyncSession]
    ) -> dict[str, Any]:
        lang: str = payload["lang"]
        async with sm() as db:
            # On a second attempt, only what the first did not save.
            texts = await to_translate(db, lang, payload["texts"])
        if not texts:
            return {"lang": lang, "texts": 0}
        gate = asyncio.Semaphore(AT_ONCE)

        async def translate(batch: list[SourceText]) -> None:
            async with gate:
                async with sm() as db:
                    known = {
                        r.english: r.text
                        for r in await rows_of(db, lang)
                        if r.text and len(r.english) <= KNOWN_MAX_CHARS
                    }
                request = json.dumps({"texts": batch, "known": known}, ensure_ascii=False)
                answers = await provider.translate(request, LANGUAGES[lang])
                async with sm.begin() as db:
                    await _save_answers(db, lang, batch, answers)

        first, rest = _batches(texts)
        async with asyncio.timeout(TIME_LIMIT_S):
            await translate(first)
            results = await asyncio.gather(*(translate(b) for b in rest), return_exceptions=True)
        # The other batches are saved; the job is tried again for the ones that failed.
        failed = [r for r in results if isinstance(r, BaseException)]
        if failed:
            raise failed[0]
        return {"lang": lang, "texts": len(texts), "model": provider.model}

    return handle
