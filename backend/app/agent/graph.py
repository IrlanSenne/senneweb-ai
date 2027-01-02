"""LangGraph: deterministic interviewer that fills a structured brief.

Flow (one turn per invoke):
    START -> capture -> (complete?) --yes--> choose_template -> generate_content -> build_preview -> END
                              \-----no------> ask -> END

- capture:           map the client's last reply into the brief field we asked about.
- ask:               ask about the NEXT missing field (fixed PT-PT text + options).
- choose_template:   fires when the brief is complete — picks the Elementor kit
                     (deterministic, silent).
- generate_content:  LLM writes each page from the brief (silent).
- build_preview:     renders the HTML preview and sends the summary + link.

The CODE owns the flow and the capture; no LLM is used here on purpose (see
questions.py). State persists across invokes via the checkpointer.

Post-interview edit flow (once a preview exists): the client sends the
EDIT_SENTINEL message (the frontend's "Editar" button) to branch off the
normal flow — capture() detects it and `edit_next` tells route() which of
three extra nodes to run next, each ending the turn at END same as `ask`:

    capture --sentinel--> offer_edit_menu --END        ("o que queres mudar?")
    capture --menu answer--> ask_edit_value --END       (asks about that one thing)
    capture --value answer--> apply_edit --END          (regenerates + rebuilds)
"""

EDIT_SENTINEL = "__EDIT__"
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import START, END, StateGraph
from langgraph.graph.message import add_messages

from app.agent import content as C
from app.agent import hostinger as H
from app.agent import preview as P
from app.agent import questions as Q
from app.agent import templates as T
from app.agent.brief import empty_brief, first_missing, is_complete
from app.config import BACKEND_PUBLIC_URL, settings

# TLDs tried when the client doesn't type one themselves, per market — only
# .pt/.com (resp. .com.br/.com): the client explicitly asked never to be
# offered .online/.store etc., even as the very first guess.
DOMAIN_DEFAULT_TLDS = {"pt": ["pt", "com"], "br": ["com.br", "com"]}


class InterviewState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    brief: dict
    market: str                 # "pt" or "br" — set once from the first request, drives language/currency
    pending_field: str | None   # the field the last question was about
    pending_options: list[str]  # its options, so capture can map a number
    template: dict | None       # the Elementor kit chosen once the brief is done
    content: dict | None        # LLM-written content, keyed by page name
    preview_path: str | None    # path to the rendered HTML preview
    published_url: str | None  # set once Stripe confirms payment and the site is actually published
    stripe_subscription_id: str | None  # the recurring hosting subscription created alongside it

    # Post-interview edit flow (see module docstring).
    edit_awaiting_menu: bool          # just asked "what do you want to edit?"
    edit_target: str | None           # brief field, or "page:<Name>" for free-text feedback
    edit_feedback: str | None         # raw text for a "page:<Name>" target
    edit_next: str | None             # routing hint capture() leaves for route()

    domain_note: str | None           # ask()'s message about the last domain check (available or taken)
    domain_alternatives: list[str]    # raw "name.tld" candidates offered (for numeric-choice matching)
    domain_option_labels: list[str]   # same candidates, price-decorated, shown to the client


def _last_human(messages: list[AnyMessage]) -> str:
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            return str(msg.content)
    return ""


def capture(state: InterviewState) -> dict:
    last = _last_human(state["messages"])

    # Edit flow branches first (see module docstring); each leaves `edit_next`
    # so route() knows which of the three extra nodes to run.
    if (
        state.get("preview_path")
        and not state.get("edit_target")
        and not state.get("edit_awaiting_menu")
        and last.strip() == EDIT_SENTINEL
    ):
        return {"edit_next": "offer_edit_menu"}

    if state.get("edit_awaiting_menu"):
        target = Q.resolve_edit_target(last, state.get("pending_options") or [])
        return {
            "edit_target": target,
            "edit_awaiting_menu": False,
            "pending_options": [],
            "edit_next": "ask_edit_value",
        }

    market = state.get("market", "pt")

    if state.get("edit_target"):
        target = state["edit_target"]
        if target.startswith("page:"):
            return {"edit_feedback": last, "edit_next": "apply_edit"}
        if target == "photos":
            # "photos" isn't a real brief field (POST /upload-photos sets
            # brief["photo_urls"] directly and, mid-edit, rebuilds the
            # preview and clears edit_target itself). Landing HERE means the
            # client typed instead of uploading — leave photo_urls alone and
            # just close the edit without a confusing "updated!" message.
            return {
                "messages": [AIMessage(content="Ok, mantive as fotos atuais.")],
                "edit_target": None, "edit_awaiting_menu": False, "edit_feedback": None,
                "pending_field": None, "pending_options": [], "edit_next": "noop",
            }
        brief = dict(state["brief"])
        brief[target] = Q.capture_answer(target, last, state.get("pending_options") or [], market)
        return {"brief": brief, "pending_field": None, "edit_next": "apply_edit"}

    # Stray message once the preview is ready and no edit is in progress (the
    # normal UI can't produce this — it hides the free-text input — but an
    # unexpected extra request shouldn't echo the client's own text back).
    if state.get("preview_path"):
        stray = (
            'Para editar algo, use o botão "Editar". 👆'
            if market == "br"
            else 'Para editar alguma coisa, usa o botão "Editar". 👆'
        )
        return {"messages": [AIMessage(content=stray)], "edit_next": "noop"}

    # Normal interview capture.
    brief = dict(state.get("brief") or empty_brief())
    field = state.get("pending_field")
    if field:  # nothing to capture on the very first turn
        # "logo" isn't a real brief field (it's an upload, handled by
        # POST /upload-logo, which already clears pending_field once it sets
        # brief["colors"]/["logo_url"] directly) — if we land HERE with it
        # still pending, the client typed instead of uploading. Only accept
        # that text as a colors answer when it actually names real colors
        # ("azul, cinza" / "#1e5fa8") — anything else ("vou enviar", "ok"...)
        # must NOT silently skip the upload, so just re-ask for the logo.
        if field == "logo":
            tokens = Q.parse_list(last)
            if P.has_recognizable_color(tokens):
                brief["colors"] = Q.capture_answer("colors", last, [], market)
        elif field == "photos":
            # "photos" isn't a real brief field either (POST /upload-photos
            # sets brief["photo_urls"] directly and clears pending_field) —
            # landing HERE means the client typed instead. Only a clear
            # decline ("sem fotos", "não tenho"...) should move on (by
            # flipping has_photos back to False, which first_missing() then
            # treats as "done, use stock photos"); anything ambiguous just
            # re-asks, same spirit as the logo fallback above.
            if Q.looks_like_skip(last):
                brief["has_photos"] = False
        elif field == "domain":
            offered = state.get("domain_alternatives") or []
            note, failed, alternatives, labels = _check_domain(brief, last, market, offered)
            if note:  # still needs a client decision — re-ask, keep the field open
                return {
                    "brief": brief, "pending_field": field, "pending_options": [],
                    "domain_note": note, "domain_alternatives": alternatives,
                    "domain_option_labels": labels, "edit_next": None,
                }
            if failed:  # Hostinger errored — don't block the interview, but say so honestly
                brief["domain_check_failed"] = True
            return {
                "brief": brief, "pending_field": None, "pending_options": [],
                "domain_alternatives": [], "domain_option_labels": [], "edit_next": None,
            }
        else:
            brief[field] = Q.capture_answer(field, last, state.get("pending_options") or [], market)
    return {"brief": brief, "pending_field": None, "pending_options": [], "edit_next": None}


# Broader pool tried for alternatives (same name, other TLDs) when the
# client's first choice is taken. Deliberately ONLY .com/.pt (resp. .com.br)
# — .online/.store etc. are real and available but look low-quality for most
# of these businesses, so they're never offered even when they'd pad the
# alternatives list to 3.
DOMAIN_ALT_TLDS = {
    "pt": ["pt", "com"],
    "br": ["com.br", "com"],
}


def _domain_name_variations(name: str) -> list[str]:
    """Small, still-recognizable variations of `name` tried as a last resort
    when neither the exact name nor its other allowed TLD is free."""
    return [f"{name}oficial", f"{name}site", f"meu{name}", f"{name}pt", f"{name}web"]


def _priced_label(domain: str, market: str = "pt") -> str:
    """`domain` ("name.tld") with its live annual price appended, when the
    Hostinger catalog has one — purely informational, no purchase happens
    here (see payments/hostinger docstrings). BR shows the BRL-converted
    price (hostinger.domain_annual_price_text_brl) — the BR checkout now
    bundles the domain too, same as PT."""
    price = H.domain_annual_price_text_brl(domain) if market == "br" else H.domain_annual_price_text(domain)
    return f"{domain} — {price}" if price else domain


def _check_domain(
    brief: dict, last: str, market: str, offered: list[str]
) -> tuple[str | None, bool, list[str], list[str]]:
    """Live Hostinger availability check for the "domain" field — a domain is
    now REQUIRED to finish the interview (no "ainda não sei" skip anymore).

    `offered` is whatever raw ("name.tld") candidates were shown on the
    PREVIOUS turn (empty the first time). Returns
    (retry_note, api_failed, new_alternatives, new_option_labels):
    - retry_note set + candidates non-empty: client must still pick one (by
      number) or type a different name — this covers BOTH an available exact
      match (shown with its price, needing a confirming click) and a taken
      name (shown with real, priced, available alternatives).
    - retry_note set + candidates empty: genuinely nothing free was found;
      ask for another name (still mandatory, no skip).
    - retry_note is None: brief["domain"] is now final.
    `new_option_labels` are the SAME candidates with a "— X,XX€/ano" price
    suffix for display; `new_alternatives` stays plain "name.tld" so the next
    turn's numeric-choice matching doesn't have to parse the price back out.
    """
    # Picking a previously-offered candidate by number ("1") must NOT be
    # treated as a brand-new domain name to check — re-verify it's still free
    # (cheap, avoids a staleness race) and take it directly.
    choice = Q.parse_choice(last, offered)
    if choice:
        picked = offered[choice - 1]
        name, tld = picked.rsplit(".", 1)
        try:
            results = H.check_availability(name, [tld])
        except Exception:  # noqa: BLE001
            brief["domain"] = ""
            return None, True, [], []
        if any(r["domain"] == picked and r.get("is_available") and not r.get("is_premium") for r in results):
            brief["domain"] = picked
            return None, False, [], []
        # Someone else grabbed it in the meantime — fall through to a normal
        # check of "1" as literal text, which will cleanly fail and re-offer.

    name, explicit_tld = Q.parse_domain(last)
    if not name:
        msg = (
            "Não percebi esse domínio — escreve só o nome (ex: nomedosite.pt)."
            if market != "br"
            else "Não entendi esse domínio — escreve só o nome (ex: nomedosite.com.br)."
        )
        return msg, False, [], []
    tlds = [explicit_tld] if explicit_tld else DOMAIN_DEFAULT_TLDS.get(market, DOMAIN_DEFAULT_TLDS["pt"])
    alt_tlds = [t for t in DOMAIN_ALT_TLDS.get(market, DOMAIN_ALT_TLDS["pt"]) if t not in tlds]

    try:
        results = H.check_availability(name, tlds)
    except Exception:  # noqa: BLE001 — Hostinger down/misconfigured: don't block the interview
        brief["domain"] = ""
        return None, True, [], []

    available = [r["domain"] for r in results if r.get("is_available") and not r.get("is_premium")]
    if available:
        candidates = available[:3]
        if len(candidates) < 3 and alt_tlds:
            try:
                more = H.check_availability(name, alt_tlds)
                candidates += [r["domain"] for r in more if r.get("is_available") and not r.get("is_premium")]
            except Exception:  # noqa: BLE001 — best-effort only
                pass
        candidates = candidates[:3]
        note = (
            "O domínio está disponível! ✅ Escolhe para continuar, ou escreve outro nome."
            if market != "br"
            else "O domínio está disponível! ✅ Escolhe para continuar, ou escreva outro nome."
        )
        return note, False, candidates, [_priced_label(d, market) for d in candidates]

    # Taken everywhere tried — look for real, available alternatives: first
    # the same name in the other allowed TLD, then small name variations
    # (still recognizable, unlike an algorithmic suggestion) until we have up
    # to 3 — a domain is required, so we never just give up here.
    candidates = []
    if alt_tlds:
        try:
            more = H.check_availability(name, alt_tlds)
            candidates += [r["domain"] for r in more if r.get("is_available") and not r.get("is_premium")]
        except Exception:  # noqa: BLE001
            pass
    if len(candidates) < 3:
        for variant in _domain_name_variations(name):
            if len(candidates) >= 3:
                break
            try:
                more = H.check_availability(variant, tlds + alt_tlds)
            except Exception:  # noqa: BLE001
                continue
            candidates += [r["domain"] for r in more if r.get("is_available") and not r.get("is_premium")]
    candidates = candidates[:3]

    taken_msg = f"O domínio '{name}' já está ocupado nas extensões que testei."
    if candidates:
        tail = (
            "Mas encontrei estas alternativas livres — escolhe uma, ou escreve outro nome."
            if market != "br"
            else "Mas encontrei essas alternativas livres — escolhe uma, ou escreva outro nome."
        )
        return f"{taken_msg} {tail}", False, candidates, [_priced_label(d, market) for d in candidates]

    retry_hint = (
        "Tenta outro nome — precisamos de um domínio para continuar."
        if market != "br"
        else "Tenta outro nome — a gente precisa de um domínio pra continuar."
    )
    return f"{taken_msg} {retry_hint}", False, [], []


# Fields with their own frontend selector (dropdown or radio) — the chat
# bubble just needs the plain intro line, never a numbered text list or the
# free_hint, both now redundant with (and clutter next to) that selector UI.
SELECTOR_FIELDS = {"business_type", "pages", "has_content", "has_photos", "wants_whatsapp"}


def ask(state: InterviewState) -> dict:
    market = state.get("market", "pt")
    field = first_missing(state["brief"])
    spec = Q.questions_for(market)[field]
    if field == "domain" and state.get("domain_note"):
        lines = [state["domain_note"]]
        options = state.get("domain_option_labels") or []
    else:
        lines = [spec["intro"]]
        if field not in SELECTOR_FIELDS:
            for i, option in enumerate(spec["options"], 1):
                lines.append(f"{i}) {option}")
            hint = spec["free_hint"]
            if field == "services":  # tailor the examples to the business niche
                niche = T.choose_kit(state["brief"].get("business_type") or "", market)["niche"]
                hint = Q.service_examples_for(market).get(niche, hint)
            if hint:
                lines.append(f"({hint})")
        options = spec["options"]
    return {
        "messages": [AIMessage(content="\n".join(lines))],
        "pending_field": field,
        "pending_options": options,
        "domain_note": None,
    }


def choose_template(state: InterviewState) -> dict:
    # Deterministic and silent: just record the kit. The summary is sent by
    # generate_content, so the client sees one clean message.
    kit = T.choose_kit(
        state["brief"]["business_type"], state.get("market", "pt"), services=state["brief"].get("services")
    )
    return {"template": kit}


def generate_content(state: InterviewState) -> dict:
    # Silent, and guarded: do not re-run the (paid, in prod) LLM on every message.
    if state.get("content"):
        return {}
    b, kit, market = state["brief"], state["template"], state.get("market", "pt")
    content = {page: C.write_page(b, kit, page, market=market) for page in b["pages"]}
    return {"content": content}


def build_preview(state: InterviewState, config: RunnableConfig) -> dict:
    # Guard: build once; later turns just keep showing the same link.
    if state.get("preview_path"):
        return {}
    b, kit, content = state["brief"], state["template"], state["content"]
    market = state.get("market", "pt")
    thread_id = config["configurable"]["thread_id"]
    path = P.build(b, kit, content, market, thread_id=thread_id, api_base=BACKEND_PUBLIC_URL)

    if b.get("domain"):
        domain_line = f"• Domínio: {b['domain']} (disponível ✅)\n"
    elif b.get("domain_check_failed"):
        domain_line = (
            "• Domínio: não consegui verificar agora — vamos confirmar isso contigo em breve.\n"
            if market != "br"
            else "• Domínio: não consegui verificar agora — vamos confirmar isso com você em breve.\n"
        )
    else:
        domain_line = ""
    summary = (
        (
            "Perfeito, tenho tudo o que eu precisava! ✅\n"
            f"• Negócio: {b['business_type']}\n"
            f"• Nome: {b['name']}\n"
            f"• Serviços: {', '.join(b['services'])}\n"
            f"• Cores: {', '.join(b['colors'])}\n"
            f"• Páginas: {', '.join(b['pages'])}\n"
            + domain_line
            + f"🎨 Modelo: *{kit['name']}*\n"
            f"✍️ Conteúdo criado para {len(content)} páginas.\n"
            f"🔗 Sua pré-visualização está pronta aqui embaixo 👇"
        )
        if market == "br"
        else (
            "Perfeito, tenho tudo o que preciso! ✅\n"
            f"• Negócio: {b['business_type']}\n"
            f"• Nome: {b['name']}\n"
            f"• Serviços: {', '.join(b['services'])}\n"
            f"• Cores: {', '.join(b['colors'])}\n"
            f"• Páginas: {', '.join(b['pages'])}\n"
            + domain_line
            + f"🎨 Modelo: *{kit['name']}*\n"
            f"✍️ Conteúdo criado para {len(content)} páginas.\n"
            f"🔗 A tua pré-visualização está pronta aqui em baixo 👇"
        )
    )
    return {"preview_path": str(path), "messages": [AIMessage(content=summary)]}


def offer_edit_menu(state: InterviewState) -> dict:
    market = state.get("market", "pt")
    labels = list(state["brief"].get("pages") or []) + Q.edit_menu_extras_for(market)
    header = "O que você gostaria de mudar? 🛠️" if market == "br" else "O que gostarias de mudar? 🛠️"
    lines = [header]
    lines += [f"{i}) {label}" for i, label in enumerate(labels, 1)]
    return {
        "messages": [AIMessage(content="\n".join(lines))],
        "pending_options": labels,
        "edit_awaiting_menu": True,
    }


def ask_edit_value(state: InterviewState) -> dict:
    target = state["edit_target"]
    market = state.get("market", "pt")
    if target.startswith("page:"):
        page = target[len("page:"):]
        lines = (
            [f'O que você gostaria de mudar na página "{page}"? Escreva livremente.']
            if market == "br"
            else [f'O que gostarias de mudar na página "{page}"? Escreve livremente.']
        )
        options: list[str] = []
    else:
        spec = Q.questions_for(market)[target]
        lines = [spec["intro"]]
        lines += [f"{i}) {o}" for i, o in enumerate(spec["options"], 1)]
        hint = spec["free_hint"]
        if target == "services":  # tailor the examples to the business niche, like ask()
            niche = T.choose_kit(state["brief"].get("business_type") or "", market)["niche"]
            hint = Q.service_examples_for(market).get(niche, hint)
        if hint:
            lines.append(f"({hint})")
        options = spec["options"]
    return {
        "messages": [AIMessage(content="\n".join(lines))],
        "pending_field": None if target.startswith("page:") else target,
        "pending_options": options,
    }


def apply_edit(state: InterviewState, config: RunnableConfig) -> dict:
    target = state["edit_target"]
    brief, kit, content = state["brief"], state["template"], dict(state["content"])
    market = state.get("market", "pt")

    if target == "services":  # global context: every page's text may depend on it
        content = {page: C.write_page(brief, kit, page, market=market) for page in brief["pages"]}
    elif target.startswith("page:"):
        page = target[len("page:"):]
        content[page] = C.write_page(
            brief, kit, page, feedback=state.get("edit_feedback") or "", market=market
        )
    # else: colors/phone/email/wants_whatsapp feed the template directly, no LLM re-run needed

    thread_id = config["configurable"]["thread_id"]
    path = P.build(brief, kit, content, market, thread_id=thread_id, api_base=BACKEND_PUBLIC_URL)
    summary = (
        "Pronto, atualizei isso! 🔁\n🔗 Sua pré-visualização está atualizada aqui embaixo 👇"
        if market == "br"
        else "Feito, atualizei isso! 🔁\n🔗 A tua pré-visualização está atualizada aqui em baixo 👇"
    )
    return {
        "content": content,
        "preview_path": str(path),
        "messages": [AIMessage(content=summary)],
        "edit_target": None,
        "edit_awaiting_menu": False,
        "edit_feedback": None,
    }


def noop(state: InterviewState) -> dict:
    return {}


def route(state: InterviewState) -> str:
    """Conditional edge: edit-flow hint first, else the brief decides."""
    hint = state.get("edit_next")
    if hint:
        return hint
    return "choose_template" if is_complete(state["brief"]) else "ask"


def build_graph():
    g = StateGraph(InterviewState)
    g.add_node("capture", capture)
    g.add_node("ask", ask)
    g.add_node("choose_template", choose_template)
    g.add_node("generate_content", generate_content)
    g.add_node("build_preview", build_preview)
    g.add_node("offer_edit_menu", offer_edit_menu)
    g.add_node("ask_edit_value", ask_edit_value)
    g.add_node("apply_edit", apply_edit)
    g.add_node("noop", noop)

    g.add_edge(START, "capture")
    g.add_conditional_edges("capture", route, {
        "ask": "ask",
        "choose_template": "choose_template",
        "offer_edit_menu": "offer_edit_menu",
        "ask_edit_value": "ask_edit_value",
        "apply_edit": "apply_edit",
        "noop": "noop",
    })
    g.add_edge("ask", END)
    g.add_edge("choose_template", "generate_content")
    g.add_edge("generate_content", "build_preview")
    g.add_edge("build_preview", END)
    g.add_edge("offer_edit_menu", END)
    g.add_edge("ask_edit_value", END)
    g.add_edge("apply_edit", END)
    g.add_edge("noop", END)

    # Checkpointer keeps state (messages + brief) between invokes per thread_id.
    return g.compile(checkpointer=_make_checkpointer())


def _make_checkpointer():
    """Postgres in production (survives a Render free-tier idle spin-down or a
    redeploy); plain in-memory for local dev when there's no DATABASE_URL."""
    if not settings.database_url:
        return MemorySaver()

    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
    from langgraph.checkpoint.postgres import PostgresSaver

    pool = ConnectionPool(
        conninfo=settings.database_url,
        max_size=5,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    saver = PostgresSaver(pool)
    saver.setup()  # idempotent: creates/migrates the checkpoint tables if needed
    return saver
