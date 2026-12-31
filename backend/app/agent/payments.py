"""Stripe checkout for the one-time site-build fee (PT/EU market).

Unlike Hostinger, Stripe has a real sandbox (test mode — keys starting
"sk_test_"/webhook secrets ending in a test suffix), so this can be built
and exercised for real before ever touching a live key.

Pagar.me (BR market, Pix/boleto) is NOT wired here yet — access to their
site was blocked while setting this up; this module only covers Stripe.

Price: the setup fee listed on the site, 59,90€, is IVA-INCLUDED (23%,
mainland PT rate) — the client is charged exactly 59,90€, never 59,90€ on
top of which IVA gets added. See frontend/app/chat/page.jsx's pricing copy
for the source number. The monthly hosting+domain fee (8,90€, also
IVA-included) is NOT wired yet — this is only the one-time site-build charge.
"""
import stripe

from app.config import settings

stripe.api_key = settings.stripe_secret_key

PT_SETUP_FEE_CENTS = 5990   # 59,90€, IVA included — the site's listed PT price, charged as-is


def pt_setup_total_cents() -> int:
    """The site's listed PT price, 59,90€ — already IVA-included, charged as-is."""
    return PT_SETUP_FEE_CENTS


def create_setup_checkout(
    thread_id: str, business_name: str, success_url: str, cancel_url: str,
    domain: str | None = None, domain_price_text: str | None = None,
) -> str:
    """Create a one-time Checkout Session for the site-build fee; return its URL.

    `domain`/`domain_price_text` (optional) are shown ONLY in the product
    description, for clarity — this charge is the site build fee alone; the
    domain itself isn't bought or billed by this checkout (see hostinger.py's
    DRY_RUN, still the case until a live purchase flow exists)."""
    if not settings.stripe_secret_key:
        raise RuntimeError("Stripe não configurado: falta STRIPE_SECRET_KEY no .env.")

    total_cents = pt_setup_total_cents()
    description = "Taxa única de criação do site (inclui IVA a 23%)."
    if domain:
        description += f" Domínio escolhido: {domain}"
        if domain_price_text:
            description += f" ({domain_price_text}, cobrado à parte, mais tarde)"
        description += "."
    session = stripe.checkout.Session.create(
        mode="payment",
        # payment_method_types omitted on purpose: Checkout then shows every
        # method enabled in the Stripe Dashboard (card, Multibanco, MB WAY...)
        # automatically — that field is for the PaymentIntents API, not Checkout.
        line_items=[{
            "price_data": {
                "currency": "eur",
                "unit_amount": total_cents,
                "product_data": {
                    "name": f"Criação do site — {business_name}",
                    "description": description,
                },
            },
            "quantity": 1,
        }],
        success_url=success_url,
        cancel_url=cancel_url,
        client_reference_id=thread_id,
        metadata={"thread_id": thread_id},
    )
    return session.url


def verify_webhook(payload: bytes, sig_header: str) -> stripe.Event:
    """Verify a Stripe webhook's signature; raises on a bad/forged signature."""
    if not settings.stripe_webhook_secret:
        raise RuntimeError("Stripe não configurado: falta STRIPE_WEBHOOK_SECRET no .env.")
    return stripe.Webhook.construct_event(payload, sig_header, settings.stripe_webhook_secret)
