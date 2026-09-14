"""Portal template rendering.

Jinja2 is used for one reason above convenience: **autoescaping**. Document
content is customer-authored and rendered back into HTML, and hand-built
f-strings would be a stored-XSS hole. ``Jinja2Templates`` enables
autoescaping for ``.html`` templates by default.
"""

from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.portal.i18n import normalize_language, translator

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
TEMPLATES_DIR = PROJECT_ROOT / "templates" / "portal"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

LANG_COOKIE = "velox_portal_lang"


def resolve_language(request: Request) -> str:
    """Read the requested language: query parameter, then cookie, then default.

    Args:
        request: The incoming request.

    Returns:
        A supported language code.
    """
    lang = request.query_params.get("lang")
    if lang is None:
        lang = request.cookies.get(LANG_COOKIE)
    return normalize_language(lang)


def render(
    request: Request,
    name: str,
    lang: str,
    *,
    tenant_name: str = "",
    active_nav: str = "",
    status_code: int = 200,
    **context,
):
    """Render a portal page with the shared context every template needs.

    Args:
        request: The incoming request.
        name: Template name under ``templates/portal/``.
        lang: The resolved language, driving both direction and copy.
        tenant_name: The business's name, shown in the header.
        active_nav: Which nav item is current, by key (e.g. ``documents``).
        status_code: HTTP status for the response.
        **context: Template-specific context.

    Returns:
        A ``TemplateResponse``. When the request asked for a language by
        query parameter, the choice is persisted in a cookie so internal
        links do not have to carry it.
    """
    response = templates.TemplateResponse(
        request,
        name,
        {
            "lang": lang,
            "dir": "rtl" if lang == "ar" else "ltr",
            "t": translator(lang),
            "tenant_name": tenant_name,
            "active_nav": active_nav,
            **context,
        },
        status_code=status_code,
    )
    if request.query_params.get("lang") is not None:
        response.set_cookie(
            LANG_COOKIE,
            lang,
            max_age=60 * 60 * 24 * 365,
            samesite="lax",
            httponly=True,
        )
    return response
