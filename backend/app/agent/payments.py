"""Stripe checkout for the one-time site-build fee (PT/EU market).

Unlike Hostinger, Stripe has a real sandbox (test mode — keys starting
"sk_test_"/webhook secrets ending in a test suffix), so this can be built
and exercised for real before ever touching a live key.

Pagar.me (BR market, Pix/boleto) is NOT wired here yet — access to their
site was blocked while setting this up; this module only covers Stripe.

Price: the setup fee listed on the site, 59,90€, is IVA-INCLUDED (23%,
mainland PT rate) — the client is charged exactly 59,90€, never 59,90€ on
top of which IVA gets added. See frontend/app/chat/page.jsx's pricing copy
for the source number.

Everything — site fee, the chosen domain's 1st-year registration (both
markets now — create_setup_checkout for PT/EUR, create_setup_checkout_br
for BR/BRL), AND the recurring monthly hosting fee — is one Checkout
Session in mode="subscription": the one-time items (site + domain) are
charged on its first invoice IMMEDIATELY, while the recurring hosting
price has a 30-day trial (subscription_data.trial_period_days=30) so its
first actual charge only happens a month from today — confirmed via a
direct Subscription-API test: with a 30-day trial, one-time add-on items
still invoice (and get paid) right away, only the recurring line shows as
"Free trial" on that first invoice. No separate checkout, no manual monthly
charge either way. The domain itself is only actually REGISTERED via
Hostinger's API after Stripe confirms the first payment (see main.py's
/webhooks/stripe, and hostinger.py's purchase_domain) — and even then only
for real once HOSTINGER_DRY_RUN=false, a deliberate manual switch
(Hostinger has no sandbox; real money). Hostinger's catalog only prices
domains in EUR — the BR checkout's domain line item is that EUR price
converted to BRL with a live rate + 15% safety margin (see hostinger.py's
domain_annual_price_cents_brl), decided with the user 2027-01-02; the
actual Hostinger purchase afterwards is still billed in EUR regardless of
market, unaffected by this.
"""
import stripe

from app.config import settings

stripe.api_key = settings.active_stripe_secret_key

PT_SETUP_FEE_CENTS = 5990    # 59,90€, IVA included — the site's listed PT price, charged as-is
PT_HOSTING_FEE_CENTS = 890   # 8,90€/mês, IVA included — recurring hosting + maintenance
BR_SETUP_FEE_CENTS = 14900   # R$149,00 — the site's listed BR price. Brazil has no IVA-style
                              # inclusive-tax display requirement, so this is just the flat price.
BR_HOSTING_FEE_CENTS = 1490  # R$14,90/mês — recurring hosting + maintenance
HOSTING_TRIAL_DAYS = 30      # recurring hosting fee's first real charge is 30 days out


def pt_setup_total_cents() -> int:
    """The site's listed PT price, 59,90€ — already IVA-included, charged as-is."""
    return PT_SETUP_FEE_CENTS


def pt_hosting_monthly_cents() -> int:
    """The site's listed PT monthly hosting+maintenance fee, 8,90€/mês, IVA-included."""
    return PT_HOSTING_FEE_CENTS


def br_setup_total_cents() -> int:
    """The site's listed BR price, R$149,00 — flat, no tax breakdown shown."""
    return BR_SETUP_FEE_CENTS


def br_hosting_monthly_cents() -> int:
    """The site's listed BR monthly hosting+maintenance fee, R$14,90/mês."""
    return BR_HOSTING_FEE_CENTS


def format_eur_cents(cents: int) -> str:
    return f"{cents / 100:.2f}".replace(".", ",") + "€"


def format_brl_cents(cents: int) -> str:
    return "R$" + f"{cents / 100:.2f}".replace(".", ",")


def create_setup_checkout(
    thread_id: str, business_name: str, success_url: str, cancel_url: str,
    domain: str | None = None, domain_price_cents: int | None = None,
) -> str:
    """Create ONE Checkout Session (mode="subscription") that charges the
    site-build fee + the chosen domain's first-year registration (one-time,
    on the first invoice) AND starts the 8,90€/mês recurring hosting fee —
    a single payment now, then automatic monthly billing after. Returns the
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
    line_items.append({
        "price_data": {
            "currency": "eur",
            "unit_amount": pt_hosting_monthly_cents(),
            "recurring": {"interval": "month"},
            "product_data": {
                "name": "Hospedagem e manutenção mensal",
                "description": f"1ª cobrança daqui a {HOSTING_TRIAL_DAYS} dias, depois todos os meses (inclui IVA a 23%).",
            },
        },
        "quantity": 1,
    })
    session = stripe.checkout.Session.create(
        mode="subscription",
        # payment_method_types omitted on purpose: Checkout then shows every
        # method enabled in the Stripe Dashboard (card, Multibanco, MB WAY...)
        # automatically — that field is for the PaymentIntents API, not Checkout.
        line_items=line_items,
        # Delays the recurring hosting line's first real charge by 30 days —
        # confirmed (via a direct Subscription-API test) that the one-time
        # items above still get invoiced and paid TODAY regardless of this.
        subscription_data={"trial_period_days": HOSTING_TRIAL_DAYS},
        success_url=success_url,
        cancel_url=cancel_url,
        client_reference_id=thread_id,
        metadata={"thread_id": thread_id, "domain": domain or ""},
        # Native Stripe field for a NIF/VAT number — optional, validated by
        # Stripe, and attached to every invoice (no custom field needed).
        # invoice_creation isn't a thing here: a subscription always bills
        # through invoices, including this first one — Stripe emails each
        # one automatically if "Email invoices to customers" is on in
        # Dashboard > Settings > Invoicing (an account setting, not code).
        tax_id_collection={"enabled": True, "required": "if_supported"},
    )
    return session.url


def create_setup_checkout_br(
    thread_id: str, business_name: str, success_url: str, cancel_url: str,
    domain: str | None = None, domain_price_cents_brl: int | None = None,
) -> str:
    """Create ONE Checkout Session (mode="subscription") for the BR market:
    the R$149,00 site-build fee + the chosen domain's first-year
    registration (one-time, on the first invoice, same shape as PT's
    create_setup_checkout) AND the R$14,90/mês recurring hosting fee
    starting right away. Stripe processes BRL directly, no Pagar.me needed.

    The domain amount is caller-computed BRL cents (see
    hostinger.domain_annual_price_cents_brl: Hostinger's catalog only has
    EUR prices, converted here with a live rate + safety margin) — this
    function only charges whatever it's given, same as PT's."""
    if not settings.active_stripe_secret_key:
        raise RuntimeError("Stripe não configurado: falta STRIPE_SECRET_KEY no .env.")

    line_items = [{
        "price_data": {
            "currency": "brl",
            "unit_amount": br_setup_total_cents(),
            "product_data": {
                "name": f"Criação do site — {business_name}",
                "description": "Taxa única de criação do site.",
            },
        },
        "quantity": 1,
    }]
    if domain and domain_price_cents_brl is not None:
        line_items.append({
            "price_data": {
                "currency": "brl",
                "unit_amount": domain_price_cents_brl,
                "product_data": {
                    "name": f"Domínio — {domain}",
                    "description": "Registro do domínio por 1 ano (estimado).",
                },
            },
            "quantity": 1,
        })
    line_items.append({
        "price_data": {
            "currency": "brl",
            "unit_amount": br_hosting_monthly_cents(),
            "recurring": {"interval": "month"},
            "product_data": {
                "name": "Hospedagem e manutenção mensal",
                "description": f"1ª cobrança daqui a {HOSTING_TRIAL_DAYS} dias, depois todo mês.",
            },
        },
        "quantity": 1,
    })
    session = stripe.checkout.Session.create(
        mode="subscription",
        line_items=line_items,
        subscription_data={"trial_period_days": HOSTING_TRIAL_DAYS},
        success_url=success_url,
        cancel_url=cancel_url,
        client_reference_id=thread_id,
        metadata={"thread_id": thread_id, "domain": domain or ""},
        tax_id_collection={"enabled": True, "required": "if_supported"},
    )
    return session.url


def verify_webhook(payload: bytes, sig_header: str) -> stripe.Event:
    """Verify a Stripe webhook's signature; raises on a bad/forged signature."""
    if not settings.active_stripe_webhook_secret:
        raise RuntimeError("Stripe não configurado: falta STRIPE_WEBHOOK_SECRET no .env.")
    return stripe.Webhook.construct_event(payload, sig_header, settings.active_stripe_webhook_secret)
