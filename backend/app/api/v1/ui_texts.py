"""Screen translations (ADR 0008). Everyone reads the texts of the languages on show, even before
signing in, because the sign-in page is translated too; only texts:edit changes them.

The web app holds the English and Greek originals and sends the ones a call is about.
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_now, get_origin, get_sm, get_summary_enabled
from app.api.problems import Problem
from app.auth.deps import require
from app.auth.models import User
from app.db import audit, ui_texts
from app.ui_languages import BUILT_IN, LANGUAGES, placeholders

router = APIRouter(tags=["screen texts"])
Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Editor = Annotated[User, Depends(require("texts:edit"))]
Origin = Annotated[audit.Origin, Depends(get_origin)]
AiEnabled = Annotated[bool, Depends(get_summary_enabled)]
Key = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.\-]+$", max_length=200)]
ScreenText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class UiTextsOut(BaseModel):
    # Language -> key -> text. A language is listed when people can choose it.
    texts: dict[str, dict[str, str]]


class LanguageOut(BaseModel):
    code: str
    built_in: bool
    enabled: bool


class LanguagesOut(BaseModel):
    ai_enabled: bool
    languages: list[LanguageOut]


class SavedText(BaseModel):
    key: str
    text: str | None
    question: str | None
    source: Literal["ai", "person"]
    english: str


class LanguageTexts(BaseModel):
    enabled: bool
    translating: bool
    error: str | None
    texts: list[SavedText]


class LanguageIn(BaseModel):
    enabled: bool


class SourceTextIn(BaseModel):
    key: Key
    en: ScreenText
    el: ScreenText


class TranslateIn(BaseModel):
    texts: list[SourceTextIn] = Field(min_length=1, max_length=5000)


class TranslateStarted(BaseModel):
    job_id: int


class TextIn(BaseModel):
    key: Key
    # The original the text stands for.
    english: ScreenText
    # null: back to the original.
    text: ScreenText | None


def _known(lang: str) -> str:
    if lang not in LANGUAGES:
        raise Problem(status.HTTP_404_NOT_FOUND, "No such language")
    return lang


def _added(lang: str) -> str:
    if _known(lang) in BUILT_IN:
        raise Problem(status.HTTP_409_CONFLICT, "Greek and English are built in")
    return lang


@router.get("/ui-texts")
async def get_ui_texts(sm: Sm) -> UiTextsOut:
    async with sm() as db:
        return UiTextsOut(texts=await ui_texts.shown(db))


@router.get("/ui-languages", dependencies=[Depends(require("texts:edit"))])
async def list_languages(sm: Sm, ai_enabled: AiEnabled) -> LanguagesOut:
    async with sm() as db:
        on = {*BUILT_IN, *await ui_texts.enabled_languages(db)}
    languages = [
        LanguageOut(code=code, built_in=code in BUILT_IN, enabled=code in on) for code in LANGUAGES
    ]
    return LanguagesOut(ai_enabled=ai_enabled, languages=languages)


@router.get(
    "/ui-languages/{lang}", dependencies=[Depends(require("texts:edit"))], responses={404: {}}
)
async def get_language(lang: str, sm: Sm) -> LanguageTexts:
    _known(lang)
    async with sm() as db:
        on = {*BUILT_IN, *await ui_texts.enabled_languages(db)}
        # Before the texts: a job that ends in between must not hide what it saved last.
        translating, error = await ui_texts.last_job(db, lang)
        rows = await ui_texts.rows_of(db, lang)
    return LanguageTexts(
        enabled=lang in on,
        translating=translating,
        error=error,
        texts=[SavedText.model_validate(r, from_attributes=True) for r in rows],
    )


@router.patch(
    "/ui-languages/{lang}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {}, 409: {"description": "A built-in language"}},
)
async def change_language(
    lang: str, body: LanguageIn, sm: Sm, user: Editor, origin: Origin
) -> None:
    _added(lang)
    async with sm.begin() as db:
        row = await ui_texts.language(db, lang)
        if row.enabled == body.enabled:
            return
        before = audit.snapshot(row)
        row.enabled = body.enabled
        await db.flush()
        await db.refresh(row)  # updated_at is set by the database
        await audit.record(
            db,
            actor_id=user.id,
            action="ui_language.update",
            entity="ui_language",
            entity_id=lang,
            before=before,
            after=audit.snapshot(row),
            origin=origin,
        )


@router.post(
    "/ui-languages/{lang}/translate",
    status_code=status.HTTP_202_ACCEPTED,
    responses={404: {}, 409: {"description": "AI is off, nothing to do, or already running"}},
)
async def translate(
    lang: str,
    body: TranslateIn,
    sm: Sm,
    user: Editor,
    ai_enabled: AiEnabled,
    now: Annotated[datetime, Depends(get_now)],
    origin: Origin,
) -> TranslateStarted:
    _added(lang)
    if not ai_enabled:
        raise Problem(status.HTTP_409_CONFLICT, "Automatic translation is off on this server")
    asked = [ui_texts.SourceText(key=t.key, en=t.en, el=t.el) for t in body.texts]
    async with sm.begin() as db:
        texts = await ui_texts.to_translate(db, lang, asked)
        if not texts:
            raise Problem(status.HTTP_409_CONFLICT, "Every text is translated already")
        job_id = await ui_texts.start(db, lang, texts, now=now, user_id=user.id)
        if job_id is None:
            raise Problem(status.HTTP_409_CONFLICT, "This language is being translated already")
        await audit.record(
            db,
            actor_id=user.id,
            action="ui_text.translate",
            entity="ui_text",
            entity_id=lang,
            after={"lang": lang, "translate": len(texts)},
            origin=origin,
        )
    return TranslateStarted(job_id=job_id)


@router.put(
    "/ui-languages/{lang}/texts",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {}, 422: {"description": "A placeholder is missing or misspelt"}},
)
async def save_text(lang: str, body: TextIn, sm: Sm, user: Editor, origin: Origin) -> None:
    _known(lang)
    if body.text is not None and placeholders(body.text) != placeholders(body.english):
        names = ", ".join(f"{{{{{p}}}}}" for p in sorted(placeholders(body.english)))
        raise Problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Keep {names} in the text exactly as it is"
            if names
            else "The text must not have double braces",
        )
    async with sm.begin() as db:
        row = await ui_texts.get_text(db, lang, body.key)
        before = None if row is None else audit.snapshot(row)
        if body.text is None:
            if row is None:
                return
            await ui_texts.remove(db, lang, body.key)
            after = None
        else:
            saved = await ui_texts.save_person(db, lang, body.key, body.english, body.text)
            after = audit.snapshot(saved)
        await audit.record(
            db,
            actor_id=user.id,
            action="ui_text.restore" if after is None else "ui_text.update",
            entity="ui_text",
            entity_id=f"{lang}:{body.key}",
            before=before,
            after=after,
            origin=origin,
        )
