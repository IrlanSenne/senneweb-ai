"""Publish a generated landing to WordPress via the REST API.

First WordPress milestone: take a generated preview HTML file and publish it as a
WordPress Page, returning the live URL. Works on a normal WP install (incl.
Hostinger Premium) using an Application Password — no plugins, no Multisite yet.

Auth and URL come from .env (see config.py). NEVER hardcode credentials here.

Roadmap after this:
  - clean full-page rendering (blank/canvas template, no theme wrapper)
  - one isolated site per client (Multisite subsite or subdomain install)
  - Elementor Template Kits as the real design engine
"""
import re
from pathlib import Path

import requests

from app.config import settings

_FONTS = (
    '<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700;800'
    '&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">'
)


def _scope_selector(sel: str, root: str) -> str:
    sel = sel.strip()
    if not sel:
        return sel
    if sel in (":root", "html", "body"):
        return root
    if sel == "*":
        return root + " *"
    return root + " " + sel


def _scope_css(css: str, root: str = ".sw-root") -> str:
    """Prefix every selector with `root` so our CSS can't clash with the WP theme.

    Handles plain rules, @media/@supports (scopes their inner rules) and leaves
    other at-rules (@keyframes, @font-face) untouched.
    """
    out: list[str] = []
    i, n = 0, len(css)
    while i < n:
        brace = css.find("{", i)
        if brace == -1:
            out.append(css[i:])
            break
        header = css[i:brace].strip()
        if header.startswith("@"):
            depth, j = 0, brace
            while j < n:
                if css[j] == "{":
                    depth += 1
                elif css[j] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            inner = css[brace + 1:j]
            if header.startswith(("@media", "@supports")):
                out.append(header + "{" + _scope_css(inner, root) + "}")
            else:  # @keyframes, @font-face, etc. — pass through untouched
                out.append(header + "{" + inner + "}")
            i = j + 1
        else:
            close = css.find("}", brace)
            body = css[brace + 1:close]
            scoped = ",".join(_scope_selector(s, root) for s in header.split(","))
            out.append(scoped + "{" + body + "}")
            i = close + 1
    return "".join(out)


def _page_content_from_file(path: str) -> str:
    """Extract <style> + <body> inner from a full HTML doc, for a WP page body.

    (A WP page's content must not be a whole <html> document, so we inline just
    the style and the body markup, plus the fonts link.)
    """
    doc = Path(path).read_text(encoding="utf-8")
    style = re.search(r"<style>(.*?)</style>", doc, re.S)
    body = re.search(r"<body>(.*)</body>", doc, re.S)
    inner = body.group(1).strip() if body else doc
    # Strip the preview-only inline WYSIWYG editor (floating "Editar" button +
    # pencils) — self-editing stops once a site is actually published.
    inner = re.sub(r'<div id="sw-inline-editor">.*?</div>\s*', "", inner, flags=re.S)
    style_tag = f"<style>{_scope_css(style.group(1))}</style>" if style else ""
    content = _FONTS + style_tag + inner
    # Neutralise WordPress' wpautop: strip whitespace between tags (so it has no
    # blank lines to turn into <p>/<br>) and wrap in one block element.
    content = re.sub(r">\s+<", "><", content)
    return f'<div class="sw-root">{content}</div>'


def _auth() -> tuple[str, str]:
    if not (settings.wp_base_url and settings.wp_user and settings.wp_app_password):
        raise RuntimeError(
            "WordPress não configurado. Preenche WP_BASE_URL, WP_USER e "
            "WP_APP_PASSWORD no .env (gera uma nova Application Password no WP)."
        )
    return settings.wp_user, settings.wp_app_password


def _find_page_id(slug: str) -> int | None:
    base = settings.wp_base_url.rstrip("/")
    r = requests.get(f"{base}/wp-json/wp/v2/pages", params={"slug": slug}, auth=_auth(), timeout=30)
    r.raise_for_status()
    data = r.json()
    return data[0]["id"] if data else None


# "elementor_canvas" = Elementor's blank full-page template (no theme header/
# footer), so our design fills the whole page. Needs Elementor active.
CANVAS_TEMPLATE = "elementor_canvas"


def publish_page(title: str, content_html: str, slug: str, template: str = CANVAS_TEMPLATE) -> str:
    """Create or update a WP page with this slug; return its public URL."""
    base = settings.wp_base_url.rstrip("/")
    payload = {"title": title, "content": content_html, "status": "publish", "slug": slug}
    if template:
        payload["template"] = template
    existing = _find_page_id(slug)
    url = f"{base}/wp-json/wp/v2/pages" + (f"/{existing}" if existing else "")
    r = requests.post(url, json=payload, auth=_auth(), timeout=60)
    r.raise_for_status()
    return r.json()["link"]


def publish_preview_file(title: str, path: str, slug: str, template: str = CANVAS_TEMPLATE) -> str:
    """Publish a generated preview HTML file as a WordPress page (Canvas by default)."""
    return publish_page(title, _page_content_from_file(path), slug, template)
