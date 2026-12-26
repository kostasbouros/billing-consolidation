from fastapi import Depends, FastAPI, HTTPException

from app.api.problems import Problem, http_problem, problem
from app.api.v1 import (
    audit_log,
    auth,
    cases,
    compare,
    customer_aliases,
    dashboard_measures,
    dashboard_proposals,
    dashboard_widgets,
    dashboards,
    device_marks,
    distributors,
    exports,
    filter_values,
    health,
    import_columns,
    imports,
    jobs,
    periods,
    removal,
    results,
    roles,
    rule_categories,
    rules,
    runs,
    settings,
    summaries,
    trends,
    ui_texts,
    users,
    widgets,
)
from app.auth.csrf import csrf_protect


def create_app() -> FastAPI:
    app = FastAPI(
        title="Billing Consolidation Portal",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        dependencies=[Depends(csrf_protect)],
    )
    app.add_exception_handler(HTTPException, http_problem)
    app.add_exception_handler(Problem, problem)
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(periods.router, prefix="/api/v1")
    app.include_router(imports.router, prefix="/api/v1")
    app.include_router(distributors.router, prefix="/api/v1")
    app.include_router(import_columns.router, prefix="/api/v1")
    app.include_router(removal.router, prefix="/api/v1")
    app.include_router(imports.profiles_router, prefix="/api/v1")
    app.include_router(jobs.router, prefix="/api/v1")
    app.include_router(runs.router, prefix="/api/v1")
    app.include_router(results.router, prefix="/api/v1")
    app.include_router(compare.router, prefix="/api/v1")
    app.include_router(trends.router, prefix="/api/v1")
    app.include_router(exports.router, prefix="/api/v1")
    app.include_router(users.router, prefix="/api/v1")
    app.include_router(audit_log.router, prefix="/api/v1")
    app.include_router(roles.router, prefix="/api/v1")
    app.include_router(settings.router, prefix="/api/v1")
    app.include_router(dashboard_measures.router, prefix="/api/v1")
    app.include_router(dashboard_proposals.router, prefix="/api/v1")
    app.include_router(dashboard_widgets.router, prefix="/api/v1")
    app.include_router(dashboards.router, prefix="/api/v1")
    app.include_router(filter_values.router, prefix="/api/v1")
    app.include_router(widgets.router, prefix="/api/v1")
    app.include_router(cases.router, prefix="/api/v1")
    app.include_router(device_marks.router, prefix="/api/v1")
    app.include_router(rules.router, prefix="/api/v1")
    app.include_router(rule_categories.router, prefix="/api/v1")
    app.include_router(customer_aliases.router, prefix="/api/v1")
    app.include_router(summaries.router, prefix="/api/v1")
    app.include_router(ui_texts.router, prefix="/api/v1")
    return app
