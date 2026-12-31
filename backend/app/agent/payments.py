"""Stripe checkout for the one-time site-build fee (PT/EU market).

Unlike Hostinger, Stripe has a real sandbox (test mode — keys starting
"sk_test_"/webhook secrets ending in a test suffix), so this can be built
and exercised for real before ever touching a live key.

Pagar.me (BR market, Pix/boleto) is NOT wired here yet — access to their
site was blocked while setting this up; this module only covers Stripe.

Price: the setup fee listed on the site, 59,90€, is IVA-INCLUDED (23%,
mainland PT rate) — the client is charged exactly 59,90€, never 59,90€ on
top of which IVA gets added. See frontend/app/chat/page.jsx's pricing copy
for the source number. The monthly hosting fee (8,90€, also IVA-included) is
NOT wired yet — this is only the one-time site-build + domain-registration
charge.

Domain bundling: since 01/2026 the checkout charges the site fee AND the
chosen domain's first-year registration together, as two separate line
items — one checkout, one payment, "tudo empacotado". The domain itself is
only actually REGISTERED via Hostinger's API after Stripe confirms payment
(see main.py's /webhooks/stripe, and hostinger.py's purchase_domain) — and
even then only for real once HOSTINGER_DRY_RUN=false, a deliberate manual
switch (Hostinger has no sandbox; real money).
"""
import stripe

from app.config import settings

stripe.api_key = settings.active_stripe_secret_key

PT_SETUP_FEE_CENTS = 5990    # 59,90€, IVA included — the site's listed PT price, charged as-is
BR_SETUP_FEE_CENTS = 14900   # R$149,00 — the site's listed BR price. Brazil has no IVA-style
                              # inclusive-tax display requirement, so this is just the flat price.


def pt_setup_total_cents() -> int:
    """The site's listed PT price, 59,90€ — already IVA-included, charged as-is."""
    return PT_SETUP_FEE_CENTS


def br_setup_total_cents() -> int:
    """The site's listed BR price, R$149,00 — flat, no tax breakdown shown."""
    return BR_SETUP_FEE_CENTS


def format_eur_cents(cents: int) -> str:
    return f"{cents / 100:.2f}".replace(".", ",") + "€"


def format_brl_cents(cents: int) -> str:
    return "R$" + f"{cents / 100:.2f}".replace(".", ",")


def create_setup_checkout(
    thread_id: str, business_name: str, success_url: str, cancel_url: str,
    domain: str | None = None, domain_price_cents: int | None = None,
) -> str:
    """Create a one-time Checkout Session for the site-build fee, bundled with
    the chosen domain's first-year registration (as a second line item, when
    its price is known) so the client pays everything in one go; return the
    checkout URL. The domain is registered separately, only after payment
    (see module docstring) — this function only charges for it."""
    if not settings.active_stripe_secret_key:
        raise RuntimeError("Stripe não configurado: falta STRIPE_SECRET_KEY no .env.")

    line_items = [{
        "price_data": {
            "currency": "eur",
            "unit_amount": pt_setup_total_cents(),
            "product_data": {
                "name": f"Criação do site — {business_name}",
                "description": "Taxa única de criação do site (inclui IVA a 23%).",
            },
        },
        "quantity": 1,
    }]
    if domain and domain_price_cents is not None:
        line_items.append({
            "price_data": {
                "currency": "eur",
                "unit_amount": domain_price_cents,
                "product_data": {
                    "name": f"Domínio — {domain}",
                    "description": "Registo do domínio por 1 ano (estimado, inclui IVA a 23%).",
                },
            },
            "quantity": 1,
        })
    session = stripe.checkout.Session.create(
        mode="payment",
        # payment_method_types omitted on purpose: Checkout then shows every
        # method enabled in the Stripe Dashboard (card, Multibanco, MB WAY...)
        # automatically — that field is for the PaymentIntents API, not Checkout.
        line_items=line_items,
        success_url=success_url,
        cancel_url=cancel_url,
        client_reference_id=thread_id,
        metadata={"thread_id": thread_id, "domain": domain or ""},
        # Native Stripe field for a NIF/VAT number — optional, validated by
        # Stripe, and attached to the invoice below (no custom field needed).
        tax_id_collection={"enabled": True, "required": "if_supported"},
        # Generates a real PDF invoice (with the NIF, if given) for this
        # payment — Stripe emails it automatically if "Email invoices to
        # customers" is on in Dashboard > Settings > Invoicing (not
        # something this code can turn on; it's a Stripe account setting).
        invoice_creation={"enabled": True},
    )
    return session.url


def create_setup_checkout_br(
    thread_id: str, business_name: str, success_url: str, cancel_url: str,
) -> str:
    """Create a one-time Checkout Session for the BR market's site-build fee,
    R$149,00 — Stripe processes BRL directly, no Pagar.me needed. The domain
    is NOT bundled here yet: Hostinger's catalog only returns EUR prices, and
    converting to BRL without a reliable live rate would risk over/under-
    charging, so BR stays site-only until that's solved properly."""
    if not settings.active_stripe_secret_key:
        raise RuntimeError("Stripe não configurado: falta STRIPE_SECRET_KEY no .env.")

    session = stripe.checkout.Session.create(
        mode="payment",
        line_items=[{
            "price_data": {
                "currency": "brl",
                "unit_amount": br_setup_total_cents(),
                "product_data": {
                    "name": f"Criação do site — {business_name}",
                    "description": "Taxa única de criação do site.",
                },
            },
            "quantity": 1,
        }],
        success_url=success_url,
        cancel_url=cancel_url,
        client_reference_id=thread_id,
        metadata={"thread_id": thread_id},
        tax_id_collection={"enabled": True, "required": "if_supported"},
        invoice_creation={"enabled": True},
    )
    return session.url


def verify_webhook(payload: bytes, sig_header: str) -> stripe.Event:
    """Verify a Stripe webhook's signature; raises on a bad/forged signature."""
    if not settings.active_stripe_webhook_secret:
        raise RuntimeError("Stripe não configurado: falta STRIPE_WEBHOOK_SECRET no .env.")
    return stripe.Webhook.construct_event(payload, sig_header, settings.active_stripe_webhook_secret)
