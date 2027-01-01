"""generate_content: the first node that uses the LLM.

It writes each page from the CLEAN brief (not the raw conversation). Structured
output forces a fixed shape, ready to drop into the Elementor build later.

One page per LLM call: a smaller, tighter task that even a small local model
handles well. Dev uses Ollama (free); prod swaps to Claude via .env. The
generated strings and prompts are Portuguese (client-facing); code is English.
"""
import unicodedata

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.agent.llm import get_llm


def _is_about(page: str) -> bool:
    n = unicodedata.normalize("NFKD", page).encode("ascii", "ignore").decode().lower()
    return any(k in n for k in ("sobre", "quem somos", "quem-somos", "historia"))


class Section(BaseModel):
    heading: str = Field(description="Section heading")
    body: str = Field(
        description="A substantive paragraph for the section (3-5 sentences) — "
        "persuasive and concrete, never a single throwaway line"
    )


class PageContent(BaseModel):
    title: str = Field(description="Main page / hero title")
    subtitle: str = Field(description="Short supporting tagline")
    sections: list[Section] = Field(description="2 to 3 content sections")
    cta: str = Field(description="Short call-to-action button text")


# Fixed per market (pt/br) — identical on every call that shares a market, so
# it's the same prefix whether this is client #1's "Início" or client #400's
# "Contacto". That's what makes it worth separating from the human turn:
# Anthropic's prompt caching keys off an exact, reused prefix, and a rule that
# never changes between calls is exactly what belongs in `system`, not mixed
# in with each call's client-specific data (see write_page below). It also
# means our hardest rule (never invent facts) sits where the model treats
# instructions as authoritative, instead of competing with per-call content.
def _system_prompt(market: str) -> str:
    language_line = (
        "Escreve sempre em português do Brasil (nunca de Portugal)."
        if market == "br"
        else "Escreve sempre em português de Portugal (nunca do Brasil)."
    )
    return (
        "Escreves o conteúdo de páginas de um site profissional para negócios "
        "reais, a pedido de uma agência de criação de sites com IA.\n"
        f"{language_line}\n\n"
        "REGRA ABSOLUTA sobre o nome do negócio: NUNCA escrevas o nome tu mesmo "
        "— nem mesmo copiando-o. Sempre que precisares de o mencionar, escreve "
        "literalmente o marcador {NOME} (com chavetas, exatamente assim, sem "
        "traduzir nem explicar o marcador). O nosso sistema substitui {NOME} "
        "pelo nome real depois — isto evita erros de ortografia do nome.\n\n"
        "REGRA IMPORTANTE: não inventes FACTOS sobre o negócio — nada de história, "
        "datas, números, anos de experiência, nomes de pessoas, moradas, telefones, "
        "emails nem testemunhos. Escreve apenas apresentação e benefícios genéricos "
        "e verdadeiros para este tipo de negócio e serviços.\n\n"
        "Sempre que a página pedida for \"Sobre\"/\"Quem somos\" (ou equivalente), "
        "escreve sobre a missão, os valores e o compromisso do negócio em termos "
        "GENÉRICOS e PERSUASIVOS (dedicação, qualidade, atenção personalizada, "
        "confiança, cuidado com o cliente) — tem de servir qualquer negócio deste "
        "tipo sem soar vago. NÃO inventes história, ano de fundação, número de "
        "anos de experiência nem nomes de fundadores.\n\n"
        "O campo 'Negócio' que receberes pode ser uma categoria ampla (ex: "
        "'Restaurante / Café' pode ser só um dos dois), pode estar com erros de "
        "escrita, ou pode ser vago. Interpreta o tipo de negócio MAIS PROVÁVEL "
        "cruzando esse campo com os serviços oferecidos e o nome do negócio, e "
        "escreve o texto já ajustado a essa interpretação — sem mencionar que "
        "interpretaste nada e sem pedir esclarecimentos.\n\n"
        "Tom profissional, claro e acolhedor, objetivo (sem rodeios). Podes ser "
        "PERSUASIVO — realça com convicção os benefícios genuínos deste tipo de "
        "negócio — mas sem exagerar nem soar a publicidade vazia ou cheia de "
        "adjetivos: mantém-te credível e concreto. Cada secção deve ter um "
        "parágrafo substancial (3 a 5 frases), nunca uma ou duas linhas soltas — "
        "a página deve parecer completa, não um esboço.\n\n"
        "Devolve sempre um título, um subtítulo, 2 a 3 secções (cabeçalho + "
        "texto) e uma call-to-action curta."
    )


# Everything that actually changes from call to call: which page, which
# client, which services/colors/specialty, and any edit feedback. No rules
# here — those all live in _system_prompt above.
def _human_prompt(brief: dict, kit: dict, page: str, feedback: str | None) -> str:
    services = ", ".join(brief.get("services") or [])
    specialty = kit.get("specialty")
    specialty_line = (
        f"Especialidade específica deste negócio: {specialty}. Escreve o texto já "
        "focado nisso (não em termos genéricos do setor todo)."
        if specialty else ""
    )
    lines = [
        f'Escreve o conteúdo da página "{page}".',
        f'Negócio: {brief["business_type"]}.',
    ]
    if specialty_line:
        lines.append(specialty_line)
    if services:
        lines.append(f"Serviços oferecidos: {services}.")
    lines.append(f"Cores da marca: {', '.join(brief['colors'])}.")
    if feedback:
        lines.append(
            f'O cliente pediu esta alteração a uma versão anterior desta página: '
            f'"{feedback}". Escreve a página já com isso em conta.'
        )
    return "\n".join(lines)


def write_page(
    brief: dict, kit: dict, page: str, feedback: str | None = None, market: str = "pt"
) -> dict:
    """Generate the content for one page as a fixed structure.

    Every page (including "about") is LLM-written under the same hard rule:
    no invented facts (no history, dates, founders, numbers, testimonials).
    For "about" specifically we additionally steer the LLM to write generic,
    persuasive mission/values copy instead of a placeholder asking the client
    to fill it in themselves — it should read like a real, usable section.

    `feedback`: an optional client correction when re-generating this page
    through the post-interview edit flow (e.g. "fala mais da entrega ao
    domicílio"). None on the first, normal generation.

    `market`: "pt" (default, Portugal) or "br" (Brazil) — only changes which
    Portuguese variant the LLM is told to write in.
    """
    llm = get_llm().with_structured_output(PageContent)
    messages = [
        SystemMessage(content=_system_prompt(market)),
        HumanMessage(content=_human_prompt(brief, kit, page, feedback)),
    ]
    result: PageContent = llm.invoke(messages)
    return _fill_name(result.model_dump(), brief["name"])


def _fill_name(data: dict, name: str) -> dict:
    """Replace the {NOME} marker with the real business name, EXACTLY as
    given — a deterministic string substitution, not the LLM's own typing of
    it, so a misspelling (seen once: "Novo" -> "Novi") can't happen again."""
    def fix(s: str) -> str:
        return s.replace("{NOME}", name).replace("{nome}", name)

    for field in ("title", "subtitle", "cta"):
        if field in data:
            data[field] = fix(data[field])
    for section in data.get("sections", []):
        section["heading"] = fix(section.get("heading", ""))
        section["body"] = fix(section.get("body", ""))
    return data
