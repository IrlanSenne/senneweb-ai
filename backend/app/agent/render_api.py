"""Render API client: registers a client's just-bought domain as a Custom
Domain of THIS backend service, so Render issues (and auto-renews) its own
TLS certificate for it — without this, DNS can point at us correctly and
the browser will still fail with a cert error on https://<client-domain>.

Auth + target service come from .env (see app/config.py); NEVER hardcode
either here. Confirmed against Render's official API reference
(api-docs.render.com) — no sandbox there either, but adding a custom domain
costs nothing (Render bills the service plan, not per-domain), so there's
no dry-run gate like hostinger.py's purchase call.

Endpoints used:
  GET    /v1/services/{service_id}/custom-domains            — list (dedupe before adding)
  POST   /v1/services/{service_id}/custom-domains             — add one ({"name": domain})
  DELETE /v1/services/{service_id}/custom-domains/{name}      — remove one

Render needs DNS (CNAME for "www", ALIAS/A for the apex — see
hostinger.point_domain_to_backend) already pointing at us BEFORE adding the
domain here; verification + TLS issuance happens on Render's side once it
sees that, no extra call needed from us.
"""
import requests

from app.config import settings

BASE_URL = "https://api.render.com/v1"


def _headers() -> dict:
    if not settings.render_api_key:
        raise RuntimeError("Render não configurado: falta RENDER_API_KEY no .env.")
    return {"Authorization": f"Bearer {settings.render_api_key}"}


def _service_id() -> str:
    if not settings.render_service_id:
        raise RuntimeError("Render não configurado: falta RENDER_SERVICE_ID no .env.")
    return settings.render_service_id


def list_custom_domains() -> list[dict]:
    """Every custom domain already registered on this backend's service."""
    r = requests.get(f"{BASE_URL}/services/{_service_id()}/custom-domains", headers=_headers(), timeout=30)
    r.raise_for_status()
    return [item["customDomain"] for item in r.json()]


def add_custom_domain(name: str) -> dict:
    """Register `name` (apex or "www.<apex>") as a Custom Domain so Render
    issues its TLS cert for it. Idempotent: skips the call if already
    registered, so this is safe to call again on a retry/replay."""
    existing = {d["name"] for d in list_custom_domains()}
    if name in existing:
        return next(d for d in list_custom_domains() if d["name"] == name)
    r = requests.post(
        f"{BASE_URL}/services/{_service_id()}/custom-domains",
        headers=_headers(), json={"name": name}, timeout=30,
    )
    r.raise_for_status()
    return r.json()


def register_client_domain(domain: str) -> dict:
    """Register both the apex and the "www" host of a just-bought client
    domain — matches the two DNS records hostinger.point_domain_to_backend
    sets up (ALIAS @ and CNAME www)."""
    return {
        "apex": add_custom_domain(domain),
        "www": add_custom_domain(f"www.{domain}"),
    }
