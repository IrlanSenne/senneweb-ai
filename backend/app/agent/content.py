"""generate_content: the first node that uses the LLM.

It writes each page from the CLEAN brief (not the raw conversation). Structured
output forces a fixed shape, ready to drop into the Elementor build later.

One page per LLM call: a smaller, tighter task that even a small local model
handles well. Dev uses Ollama (free); prod swaps to Claude via .env. The
generated strings and prompts are Portuguese (client-facing); code is English.
"""
import unicodedata

from pydantic import BaseModel, Field

from app.agent.llm import get_llm


def _is_about(page: str) -> bool:
    n = unicodedata.normalize("NFKD", page).encode("ascii", "ignore").decode().lower()
    return any(k in n for k in ("sobre", "quem somos", "quem-somos", "historia"))


class Section(BaseModel):
    heading: str = Field(description="Section heading")
    body: str = Field(description="One short paragraph for the section")


class PageContent(BaseModel):
    title: str = Field(description="Main page / hero title")
    subtitle: str = Field(description="Short supporting tagline")
    sections: list[Section] = Field(description="2 to 3 content sections")
    cta: str = Field(description="Short call-to-action button text")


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
    services = ", ".join(brief.get("services") or [])
    language_line = (
        "em português do Brasil (nunca de Portugal).\n"
        if market == "br"
        else "em português de Portugal (nunca do Brasil).\n"
    )
    about_note = (
        'Esta é a página "Sobre"/"Quem somos". Escreve sobre a missão, os '
        "valores e o compromisso do negócio em termos GENÉRICOS e PERSUASIVOS "
        "(dedicação, qualidade, atenção personalizada, confiança, cuidado com "
        "o cliente) — tem de servir qualquer negócio deste tipo sem soar vago. "
        "NÃO inventes história, ano de fundação, número de anos de experiência, "
        "nomes de fundadores nem qualquer facto específico que não foi dado.\n"
        if _is_about(page) else ""
    )
    prompt = (
        f'Escreve o conteúdo da página "{page}" de um site profissional, '
        + language_line
        + f'Negócio: {brief["business_type"]}, chamado "{brief["name"]}".\n'
        f'REGRA ABSOLUTA: escreve o nome EXATAMENTE como "{brief["name"]}" — '
        "nunca o corrijas, traduzas, completes nem mudes a ortografia.\n"
        + (f"Serviços oferecidos: {services}.\n" if services else "")
        + f"Cores da marca: {', '.join(brief['colors'])}.\n"
        + about_note
        + "Tom profissional, claro e acolhedor, objetivo (sem rodeios).\n"
        "REGRA IMPORTANTE: não inventes FACTOS sobre o negócio — nada de história, "
        "datas, números, anos de experiência, nomes de pessoas, moradas, telefones, "
        "emails nem testemunhos. Escreve apenas apresentação e benefícios genéricos "
        "e verdadeiros para este tipo de negócio e serviços.\n"
        "Devolve um título, um subtítulo, 2 a 3 secções (cabeçalho + texto) "
        "e uma call-to-action curta."
        + (
            f'\nO cliente pediu esta alteração a uma versão anterior desta página: '
            f'"{feedback}". Escreve a página já com isso em conta.'
            if feedback else ""
        )
    )
    result: PageContent = llm.invoke(prompt)
    return result.model_dump()
