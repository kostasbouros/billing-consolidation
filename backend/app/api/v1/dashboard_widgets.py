"""The widget catalogue (plan 6.6): types, config JSON schemas and allowed filter dimensions."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.auth.deps import require
from app.dashboards.catalogue import WIDGETS

router = APIRouter(prefix="/dashboard-widgets", tags=["dashboards"])


class WidgetTypeOut(BaseModel):
    name: str
    version: int
    config_schema: dict[str, Any]
    dimensions: list[str]


@router.get("", dependencies=[Depends(require("dashboards:read"))])
async def list_widget_types() -> list[WidgetTypeOut]:
    return [
        WidgetTypeOut(
            name=w.name,
            version=w.version,
            config_schema=w.config.model_json_schema(),
            dimensions=list(w.dimensions),
        )
        for w in WIDGETS.values()
    ]
