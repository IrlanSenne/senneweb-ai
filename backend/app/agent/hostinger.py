"""Hostinger API client: domain availability/catalog (free to call) and domain
purchase (real money — see DRY_RUN below).

Hostinger has no sandbox: every call, including a purchase, hits the real
account (confirmed against their OpenAPI spec, developers.hostinger.com).
Auth and the dry-run switch come from .env (see app/config.py); NEVER
hardcode the token here.

Also hosts the resulting site for real on our own Hostinger Premium shared
hosting plan (the "up to 100 websites" one) instead of anywhere else —
after a purchase, the domain is attached as an addon website on that same
account and its generated static HTML is uploaded to it directly.

Endpoints used (OpenAPI v11.2.0):
  GET   /api/billing/v1/catalog                 — priced items, filter by category/name
  POST  /api/domains/v1/availability             — check if a domain is free, multi-TLD
  POST  /api/domains/v1/availability/alternatives-from-description
  POST  /api/domains/v1/portfolio                — buy a domain (REAL MONEY unless DRY_RUN)
  GET   /api/hosting/v1/orders                   — our hosting subscription(s)
  POST  /api/hosting/v1/orders/{id}/onboardings  — attach the domain as a new addon website
  POST  /api/hosting/v1/files/upload-urls        — TUS upload creds for that website's public_html
  POST  /api/hosting/v1/accounts/{u}/websites/{d}/ssl/setup — issue its TLS cert
"""
import functools
import time
import uuid
from datetime import date

import requests

from app.config import settings

BASE_URL = "https://developers.hostinger.com"


def _headers() -> dict:
    if not settings.hostinger_token_api:
        raise RuntimeError("Hostinger não configurado: falta HOSTINGER_TOKEN_API no .env.")
    return {"Authorization": f"Bearer {settings.hostinger_token_api}"}


def get_catalog(category: str | None = None, name: str | None = None) -> list[dict]:
    """List priced catalog items. `category="DOMAIN"` + `name=".COM*"` for .com pricing."""
    params = {k: v for k, v in {"category": category, "name": name}.items() if v}
    r = requests.get(f"{BASE_URL}/api/billing/v1/catalog", headers=_headers(), params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def check_availability(domain: str, tlds: list[str], with_alternatives: bool = False) -> dict:
    """Check if `domain` (no TLD, e.g. "treino-pro") is free across `tlds` (no leading dot)."""
    payload = {"domain": domain, "tlds": tlds, "with_alternatives": with_alternatives}
    r = requests.post(f"{BASE_URL}/api/domains/v1/availability", headers=_headers(), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


@functools.lru_cache(maxsize=16)
def domain_annual_price_cents(tld: str) -> int | None:
    """First-year catalog price (cents, EUR) for `tld` (no leading dot, e.g.
    "pt", "com", "com.br") — shown to the client as a symbolic estimate
    while no real domain purchase happens yet. None if not found."""
    items = get_catalog(category="DOMAIN", name=f".{tld.upper()}*")
    target = f".{tld.upper()} DOMAIN"
    for item in items:
        if item.get("name", "").strip().upper() != target:
            continue
        for price in item.get("prices", []):
            if price.get("period") == 1 and price.get("period_unit") == "year":
                return price.get("first_period_price")
    return None


def domain_item_id(tld: str) -> str | None:
    """Catalog item id for `tld`'s 1-year registration (no leading dot) —
    the `item_id` purchase_domain() needs. None if not found."""
    items = get_catalog(category="DOMAIN", name=f".{tld.upper()}*")
    target = f".{tld.upper()} DOMAIN"
    for item in items:
        if item.get("name", "").strip().upper() != target:
            continue
        for price in item.get("prices", []):
            if price.get("period") == 1 and price.get("period_unit") == "year":
                return price.get("id")
    return None


def domain_annual_price_text(domain: str) -> str | None:
    """"X,XX€/ano (estimado, IVA incluído)" for `domain` ("name.tld"), or None
    if the catalog has no matching price — purely informational display, used
    in chat, the confirmation popup and the checkout description; no
    purchase happens from this (see purchase_domain, still DRY_RUN-gated)."""
    tld = domain.split(".", 1)[1] if "." in domain else ""
    try:
        cents = domain_annual_price_cents(tld)
    except Exception:  # noqa: BLE001 — price is a nice-to-have, never blocks anything
        return None
    if cents is None:
        return None
    return f"{cents / 100:.2f}".replace(".", ",") + "€/ano (estimado, IVA incluído)"


# BR checkout bundles the domain too (decided 2027-01-02, to match PT's flow
# exactly) — but Hostinger's catalog only has EUR prices, and the actual
# Hostinger purchase always stays in EUR regardless of what the Stripe
# customer paid in. Only what the BR client is CHARGED needs converting:
# live EUR->BRL rate (free, no API key) + a safety margin, so a rate move
# between checkout and the real purchase a bit later never leaves us
# out of pocket. Decided with the user: margin 15%.
_FX_URL = "https://open.er-api.com/v6/latest/EUR"
_FX_CACHE_TTL = 3600  # seconds — an hourly-fresh rate is plenty for this
_fx_cache: dict[str, tuple] = {}  # {"EURBRL": (rate, fetched_at_monotonic)}
DOMAIN_BRL_MARGIN = 0.15


def _eur_to_brl_rate() -> float | None:
    """Live EUR->BRL mid-market rate, cached for an hour. None on any
    failure (network, bad response, rate missing) — every caller here
    treats that as "can't price the domain in BRL right now", never raises."""
    cached = _fx_cache.get("EURBRL")
    if cached and time.monotonic() - cached[1] < _FX_CACHE_TTL:
        return cached[0]
    try:
        r = requests.get(_FX_URL, timeout=10)
        r.raise_for_status()
        rate = float(r.json()["rates"]["BRL"])
    except Exception:  # noqa: BLE001 — fall back to a stale cached rate if we have one
        return cached[0] if cached else None
    _fx_cache["EURBRL"] = (rate, time.monotonic())
    return rate


def domain_annual_price_cents_brl(tld: str) -> int | None:
    """`domain_annual_price_cents`'s EUR price converted to BRL cents, with
    the safety margin above — for the BR Stripe checkout's domain line item.
    None if either the catalog price or the live FX rate is unavailable."""
    eur_cents = domain_annual_price_cents(tld)
    rate = _eur_to_brl_rate()
    if eur_cents is None or rate is None:
        return None
    return round(eur_cents * rate * (1 + DOMAIN_BRL_MARGIN))


def domain_annual_price_text_brl(domain: str) -> str | None:
    """"R$X,XX/ano (estimado)" for `domain` ("name.tld") — mirrors
    domain_annual_price_text, BRL side. None if unpriceable right now."""
    tld = domain.split(".", 1)[1] if "." in domain else ""
    try:
        cents = domain_annual_price_cents_brl(tld)
    except Exception:  # noqa: BLE001 — price is a nice-to-have, never blocks anything
        return None
    if cents is None:
        return None
    return "R$" + f"{cents / 100:.2f}".replace(".", ",") + "/ano (estimado)"


def suggest_from_description(description: str, limit: int = 5) -> dict:
    """Suggest domain names from a free-text business description (e.g. the brief's
    business_type + name) — handy when the client's own name is already taken."""
    payload = {"description": description, "limit": limit}
    r = requests.post(
        f"{BASE_URL}/api/domains/v1/availability/alternatives-from-description",
        headers=_headers(), json=payload, timeout=30,
    )
    r.raise_for_status()
    return r.json()


def purchase_domain(domain: str, item_id: str, domain_contacts: dict | None = None) -> dict:
    """Buy `domain` using catalog `item_id` (from get_catalog). REAL MONEY on our
    Hostinger account unless HOSTINGER_DRY_RUN=true (the default — see .env).

    `domain_contacts` (optional): {"owner_id": int, "admin_id": int,
    "billing_id": int, "tech_id": int} — contact IDs already on file in the
    Hostinger account; omit to use the account's own default contact.
    """
    payload = {"domain": domain, "item_id": item_id}
    if domain_contacts:
        payload["domain_contacts"] = domain_contacts

    if settings.hostinger_dry_run:
        return {"dry_run": True, "would_purchase": payload}

    r = requests.post(f"{BASE_URL}/api/domains/v1/portfolio", headers=_headers(), json=payload, timeout=60)
    r.raise_for_status()
    return r.json()


def _hosting_order_id() -> int:
    """The id of our one Hostinger Premium hosting subscription (the "up to
    100 websites" plan) — every client site gets attached to it as an addon
    website. Fetched live instead of hardcoded since there's exactly one."""
    r = requests.get(f"{BASE_URL}/api/hosting/v1/orders", headers=_headers(), timeout=30)
    r.raise_for_status()
    orders = r.json()["data"]
    if not orders:
        raise RuntimeError("Nenhuma subscrição de hosting encontrada na conta Hostinger.")
    return orders[0]["id"]


def create_website(domain: str) -> dict:
    """Attach `domain` (already bought via purchase_domain) as a new, empty
    addon website on our Hostinger hosting account — no WordPress, we
    upload our own static HTML next (upload_site_file). The domain was
    already registered through this same account, so Hostinger wires its
    own DNS to the new website automatically; nothing to point manually.
    REAL action on the real (shared, limited to ~100 sites) hosting account
    unless HOSTINGER_DRY_RUN=true."""
    if settings.hostinger_dry_run:
        return {"dry_run": True, "would_create_website": domain}
    order_id = _hosting_order_id()
    r = requests.post(
        f"{BASE_URL}/api/hosting/v1/orders/{order_id}/onboardings",
        headers=_headers(), json={"domain": domain}, timeout=30,
    )
    r.raise_for_status()
    return r.json()


def upload_site_file(username: str, domain: str, html: str, filename: str = "index.html", max_wait_s: int = 180) -> None:
    """Upload `html` as `filename` into `domain`'s public_html via Hostinger's
    TUS-based file-browser upload (their documented curl recipe, done here
    with `requests`). While the website is still being set up, upload-urls
    returns 409 + Retry-After — retried here instead of failing."""
    deadline = time.monotonic() + max_wait_s
    while True:
        r = requests.post(
            f"{BASE_URL}/api/hosting/v1/files/upload-urls",
            headers=_headers(), json={"username": username, "domain": domain}, timeout=30,
        )
        if r.status_code == 409:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Hostinger ainda está preparando {domain} depois de {max_wait_s}s.")
            time.sleep(int(r.headers.get("Retry-After", "5")))
            continue
        r.raise_for_status()
        break

    info = r.json()
    data = html.encode("utf-8")
    auth = {"X-Auth": info["auth_key"], "X-Auth-Rest": info["rest_auth_key"], "Tus-Resumable": "1.0.0"}
    target = f"{info['url']}/{filename}?override=true"

    create = requests.post(target, headers={**auth, "Upload-Length": str(len(data)), "Upload-Offset": "0"}, timeout=30)
    create.raise_for_status()
    patch = requests.patch(
        target,
        headers={**auth, "Content-Type": "application/offset+octet-stream", "Upload-Offset": "0"},
        data=data, timeout=60,
    )
    patch.raise_for_status()


def setup_ssl(username: str, domain: str) -> dict:
    r = requests.post(f"{BASE_URL}/api/hosting/v1/accounts/{username}/websites/{domain}/ssl/setup", headers=_headers(), timeout=30)
    r.raise_for_status()
    return r.json() if r.content else {"ok": True}


def _robots_txt(domain: str) -> str:
    return f"User-agent: *\nAllow: /\nSitemap: https://{domain}/sitemap.xml\n"


def _sitemap_xml(domain: str) -> str:
    """The generated site is a single page (sections linked by #anchor, not
    separate URLs) — so this lists exactly one <url>, which is still worth
    having: it's what a sitemap submission (Bing/Yandex via IndexNow below,
    or the client's own Google Search Console later) actually points at."""
    today = date.today().isoformat()
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>https://{domain}/</loc><lastmod>{today}</lastmod></url>\n"
        "</urlset>\n"
    )


def submit_indexnow(username: str, domain: str) -> dict:
    """Tell Bing/Yandex/Seznam (the IndexNow protocol's search engines —
    Google doesn't support it, there's no equivalent free+instant API for
    that one) that the site exists, right now, instead of waiting for them
    to discover it on their own schedule. The key file lives at the site's
    own root, which is what proves to IndexNow that whoever is submitting
    actually controls the domain. Never raises — a failed ping must not
    undo a publish that already succeeded."""
    key = uuid.uuid4().hex
    try:
        upload_site_file(username, domain, key, filename=f"{key}.txt")
        r = requests.get(
            "https://api.indexnow.org/indexnow",
            params={
                "url": f"https://{domain}/",
                "key": key,
                "keyLocation": f"https://{domain}/{key}.txt",
            },
            timeout=15,
        )
        return {"ok": r.ok, "status": r.status_code}
    except Exception as exc:  # noqa: BLE001 — best-effort, never block a publish over this
        return {"ok": False, "error": str(exc)}


def publish_site_to_hosting(domain: str, html: str) -> dict:
    """Full pipeline for a just-bought domain, right after a confirmed
    payment: attach it as an addon website on our Hostinger hosting account,
    upload the client's static site as its index.html plus robots.txt and
    sitemap.xml, enable SSL, then ping IndexNow so Bing/Yandex pick it up
    immediately instead of waiting to discover it. REAL action on the real
    hosting account unless HOSTINGER_DRY_RUN=true (then create_website
    short-circuits and nothing below runs)."""
    onboarding = create_website(domain)
    if onboarding.get("dry_run"):
        return onboarding
    username = onboarding["username"]
    upload_site_file(username, domain, html)
    upload_site_file(username, domain, _robots_txt(domain), filename="robots.txt")
    upload_site_file(username, domain, _sitemap_xml(domain), filename="sitemap.xml")
    ssl = setup_ssl(username, domain)
    indexnow = submit_indexnow(username, domain)
    return {"onboarding": onboarding, "ssl": ssl, "indexnow": indexnow}
