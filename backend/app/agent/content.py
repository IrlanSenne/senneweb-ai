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


def write_page(brief: dict, kit: dict, page: str) -> dict:
    """Generate the content for one page as a fixed structure.

    The "about" page is NOT written by the LLM: a business's real history,
    mission and facts cannot be invented — the client fills them in. We return
    an honest placeholder instead.
    """
    if _is_about(page):
        name = brief["name"]
        return {
            "title": f"Sobre a {name}",
            "subtitle": "A sua história, nas suas palavras",
            "sections": [
                {
                    "heading": "Este espaço é seu",
                    "body": f"A história, a missão e os valores da {name} são escritos "
                    "consigo. Não inventamos nada sobre o seu negócio — "
                    "conte-nos o que o torna único e colocamos aqui.",
                }
            ],
            "cta": "Partilhar a minha história",
        }

    llm = get_llm().with_structured_output(PageContent)
    services = ", ".join(brief.get("services") or [])
    prompt = (
        f'Escreve o conteúdo da página "{page}" de um site profissional, '
        "em português de Portugal (nunca do Brasil).\n"
        f'Negócio: {brief["business_type"]}, chamado "{brief["name"]}".\n'
        f'REGRA ABSOLUTA: escreve o nome EXATAMENTE como "{brief["name"]}" — '
        "nunca o corrijas, traduzas, completes nem mudes a ortografia.\n"
        + (f"Serviços oferecidos: {services}.\n" if services else "")
        + f"Cores da marca: {', '.join(brief['colors'])}.\n"
        "Tom profissional, claro e acolhedor.\n"
        "REGRA IMPORTANTE: não inventes FACTOS sobre o negócio — nada de história, "
        "datas, números, anos de experiência, nomes de pessoas, moradas, telefones, "
        "emails nem testemunhos. Escreve apenas apresentação e benefícios genéricos "
        "e verdadeiros para este tipo de negócio e serviços.\n"
        "Devolve um título, um subtítulo, 2 a 3 secções (cabeçalho + texto) "
        "e uma call-to-action curta."
    )
    result: PageContent = llm.invoke(prompt)
    return result.model_dump()
