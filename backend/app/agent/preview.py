"""build_preview: turn the brief + content into a real, professional landing page.

Deterministic renderer (no LLM, no cost): a self-contained, responsive landing
page styled from the brand colors — header, hero, stats, services, benefits, a
CTA band and a contact section. Later this is swapped for a WordPress/Elementor
build without touching the graph. Client-facing text is Portuguese; code English.
"""
import colorsys
import html
import re
import unicodedata
from pathlib import Path

from app.agent import images as IMG

PREVIEW_DIR = Path(__file__).resolve().parents[2] / "previews"

# Portuguese color names -> hex. Unknown names are ignored.
COLOR_HEX = {
    "azul": "#1e5fa8", "branco": "#ffffff", "preto": "#141414",
    "cinza": "#64748b", "cinzento": "#64748b", "vermelho": "#d92d20",
    "verde": "#2e8b57", "bege": "#cbb890", "dourado": "#c9a227",
    "rosa": "#e3568f", "creme": "#efe6d4", "amarelo": "#f2c21b",
    "laranja": "#e8792b", "roxo": "#6b3fa0", "castanho": "#7a4b2b",
    "turquesa": "#1aa6a6", "navy": "#17365d",
}

_HEX_RE = re.compile(r"^#?[0-9a-fA-F]{6}$")


def _to_hex(color: str) -> str | None:
    """A PT color name or a raw hex code -> "#rrggbb", or None if neither."""
    c = color.strip()
    if _HEX_RE.match(c):
        return c if c.startswith("#") else f"#{c}"
    return COLOR_HEX.get(c.lower())


def has_recognizable_color(tokens: list[str]) -> bool:
    """True if at least one token is a real color (hex or known PT name) —
    used by graph.py to tell an actual colors answer apart from the client
    just typing something ("vou enviar", "ok"...) while a logo upload is
    pending, which must NOT be swallowed as a colors answer."""
    return any(_to_hex(t) for t in tokens)


# ---- color helpers ---------------------------------------------------------
def _rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(r, g, b):
    return "#%02x%02x%02x" % (max(0, min(255, int(r))), max(0, min(255, int(g))), max(0, min(255, int(b))))


def _mix(c1: str, c2: str, t: float) -> str:
    a, b = _rgb(c1), _rgb(c2)
    return _hex(*(a[i] + (b[i] - a[i]) * t for i in range(3)))


def _darken(c: str, t: float) -> str:
    return _mix(c, "#000000", t)


def _lighten(c: str, t: float) -> str:
    return _mix(c, "#ffffff", t)


def _readable(bg: str) -> str:
    r, g, b = _rgb(bg)
    return "#12151b" if (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.6 else "#ffffff"


def _pick_accent(primary: str) -> str:
    """Curated, high-contrast accent when the brand has only one strong color."""
    r, g, b = (x / 255 for x in _rgb(primary))
    hue = colorsys.rgb_to_hls(r, g, b)[0] * 360
    if 20 <= hue <= 70:          # yellow / gold / orange primary -> deep navy
        return "#17365d"
    if hue <= 18 or hue >= 330:  # red / pink primary -> teal
        return "#14b8a6"
    return "#f5a524"             # cool/green primary -> premium amber/gold


def _palette(colors: list[str]) -> dict:
    known = [h for c in colors if (h := _to_hex(c))]
    non_white = [c for c in known if c.lower() != "#ffffff"]
    primary = non_white[0] if non_white else "#1e5fa8"
    rest = [c for c in non_white if c != primary]
    # accent = the most vivid remaining brand color, else a curated pop color
    accent = max(rest, key=lambda c: colorsys.rgb_to_hls(*(x / 255 for x in _rgb(c)))[2]) if rest else _pick_accent(primary)
    return {
        "primary": primary,
        "primary_d": _darken(primary, 0.32),
        "primary_soft": _lighten(primary, 0.9),
        "accent": accent,
        "accent_ink": _readable(accent),
    }


# ---- text helpers ----------------------------------------------------------
def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return text.lower().strip()


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", _norm(text))
    return s.strip("-") or "sec"


def _find(content: dict, *keys: str):
    """Return (name, page) for the first page whose name contains any key."""
    for name, page in content.items():
        n = _norm(name)
        if any(k in n for k in keys):
            return name, page
    return None


def _initials(name: str) -> str:
    """Monogram for the auto logo: up to 2 initials from the business name."""
    words = [w for w in re.split(r"\s+", name.strip()) if w]
    letters = "".join(w[0] for w in words[:2]).upper()
    return letters or name[:2].upper()


# Large niche icons (stroke) for the hero visual.
NICHE_ICON = {
    "health": '<circle cx="12" cy="12" r="9"/><path d="M7 12h2l1.5-3 2 6 1.5-3H17"/>',
    "dentist": '<path d="M7 3c-2 0-3 1.6-3 4 0 3 1 5 1.5 8 .3 2 .5 4 1.5 4s1.3-2 1.7-3.5c.3-1.2.6-2 1.3-2s1 .8 1.3 2C12.7 20 13 22 14 22s1.2-2 1.5-4c.5-3 1.5-5 1.5-8 0-2.4-1-4-3-4-1.2 0-1.8.6-3 .6S8.2 3 7 3z"/>',
    "physio": '<circle cx="12" cy="4" r="1.8"/><path d="M12 6v6l-4 7M12 12l5 2M12 9l5-2"/>',
    "psychology": '<path d="M9 3a3 3 0 0 0-3 3c0 .3 0 .6.1.9A3 3 0 0 0 5 9.5 3 3 0 0 0 6.5 12a3 3 0 0 0-.5 1.7A3.3 3.3 0 0 0 9 17"/><path d="M9 3c1 0 2 .5 2 2v10c0 1.5-1 2-2 2"/><path d="M15 3a3 3 0 0 1 3 3c0 .3 0 .6-.1.9A3 3 0 0 1 19 9.5 3 3 0 0 1 17.5 12a3 3 0 0 1 .5 1.7A3.3 3.3 0 0 1 15 17"/><path d="M15 3c-1 0-2 .5-2 2v10c0 1.5 1 2 2 2"/>',
    "food": '<path d="M4 8h13v4a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5z"/><path d="M17 9h2a2 2 0 0 1 0 5h-2"/><path d="M8 2v2M11 2v2M14 2v2"/>',
    "cafe": '<path d="M4 8h13v4a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5z"/><path d="M17 9h2a2 2 0 0 1 0 5h-2"/><path d="M8 2v2M11 2v2M14 2v2"/>',
    "restaurant": '<path d="M6 2v8a2 2 0 0 0 2 2v10"/><path d="M6 2v6M9 2v6"/><path d="M16 2c-1.6 0-2.5 1.6-2.5 4.2s1 4.6 2.5 5.8v10"/>',
    "ecommerce": '<path d="M6 8h12l1 12H5z"/><path d="M9 8a3 3 0 0 1 6 0"/>',
    "services": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M3 12h18"/>',
    "legal": '<path d="M12 3v17M7.5 20h9M5 8h14"/><path d="M5 8l-2.3 4.6a2.7 2.7 0 0 0 5.4 0z"/><path d="M19 8l-2.3 4.6a2.7 2.7 0 0 0 5.4 0z"/>',
    "sports": '<circle cx="6.5" cy="6.5" r="3.5"/><circle cx="17.5" cy="17.5" r="3.5"/><path d="M9 9l6 6"/>',
    "barber": '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><line x1="20" y1="4" x2="8.12" y2="15.88"/><line x1="14.47" y1="14.48" x2="20" y2="20"/><line x1="8.12" y1="8.12" x2="12" y2="12"/>',
    "construction": '<path d="M4 18a8 8 0 0 1 16 0z"/><path d="M2 18h20"/><path d="M12 6V3"/><path d="M9 6h6"/>',
    "generic": '<path d="M12 3l2.5 5.5L20 11l-5.5 2.5L12 19l-2.5-5.5L4 11l5.5-2.5z"/>',
}


def _niche_svg(niche: str, size: int = 22, color: str = "currentColor") -> str:
    """The niche icon as a clean line-icon — used for the logo mark and cards."""
    path = NICHE_ICON.get(niche, NICHE_ICON["generic"])
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" '
        f'stroke-linejoin="round">{path}</svg>'
    )

# Catchy, landing-style hero copy per niche. {name} is the business name.
# These are generic marketing lines — they state NO invented facts.
HERO = {
    "health": ("A sua <span class='hl'>saúde</span> em primeiro lugar.",
               "Cuide de si com quem entende de verdade — a {name} alia um atendimento humano a cuidados modernos, sem demoras nem complicações.", "Marcar consulta"),
    "dentist": ("O seu <span class='hl'>sorriso</span>, em boas mãos.",
                "Cuide do seu sorriso com quem trata cada detalhe com rigor e delicadeza — a {name} acompanha-o em cada etapa, sem desconforto nem pressas.", "Marcar consulta"),
    "physio": ("Recupere o seu <span class='hl'>movimento</span>.",
               "Trate a dor e recupere a mobilidade com quem o acompanha de perto — a {name} desenha um plano de tratamento ajustado a si, passo a passo.", "Marcar sessão"),
    "psychology": ("Cuide da sua <span class='hl'>mente</span>.",
                   "Um espaço seguro para falar e ser ouvido, sem julgamentos — a {name} acompanha-o ao seu próprio ritmo, com total confidencialidade.", "Marcar consulta"),
    "food": ("Sabor que o faz <span class='hl'>voltar</span>.",
             "Sabores que ficam na memória. Na {name}, cada prato é feito para surpreender — venha sentir a diferença.", "Ver o espaço"),
    "cafe": ("O seu momento de <span class='hl'>pausa</span>.",
             "Um café como deve ser, num espaço pensado para abrandar — a {name} é o sítio certo para parar, respirar e saborear.", "Ver o espaço"),
    "restaurant": ("Uma mesa à sua <span class='hl'>espera</span>.",
                   "Pratos pensados ao pormenor, num ambiente que convida a ficar — a {name} é o sítio certo para uma refeição memorável.", "Reservar mesa"),
    "ecommerce": ("As suas compras, à distância de um <span class='hl'>clique</span>.",
                  "Tudo o que precisa, a um clique de distância. Descubra a coleção da {name} e receba em casa, com toda a comodidade.", "Ver produtos"),
    "services": ("Soluções à <span class='hl'>medida</span> do que precisa.",
                 "Resolva o que precisa sem complicações. A {name} trata de tudo com profissionalismo, rapidez e total confiança.", "Pedir orçamento"),
    "legal": ("Defendemos os seus <span class='hl'>direitos</span>.",
              "Os seus direitos em boas mãos. A {name} dá-lhe aconselhamento jurídico claro e direto, quando mais precisa.", "Marcar reunião"),
    "sports": ("Supere os seus <span class='hl'>limites</span>.",
               "Supere-se com quem o acompanha de perto. Na {name}, cada treino é pensado para o levar mais longe.", "Marcar aula experimental"),
    "barber": ("O seu visual, no <span class='hl'>ponto certo</span>.",
               "Saia daqui diferente. Na {name}, cada corte é feito com precisão, estilo e atenção a cada detalhe.", "Marcar corte"),
    "construction": ("Construímos o seu <span class='hl'>projeto</span>, do início ao fim.",
                      "Concretize o projeto que imagina. A {name} transforma o seu espaço do início ao fim, com rigor, segurança e sem surpresas.", "Pedir orçamento"),
    "generic": ("Bem-vindo à <span class='hl'>{name}</span>.",
                "A solução que procurava está aqui. Fale com a {name} e descubra como o podemos ajudar.", "Fale connosco"),
}

HERO_BR = {
    "health": ("Sua <span class='hl'>saúde</span> em primeiro lugar.",
               "Cuide de você com quem entende de verdade — a {name} une atendimento humano e cuidados modernos, sem demora nem complicação.", "Marcar consulta"),
    "dentist": ("Seu <span class='hl'>sorriso</span>, em boas mãos.",
                "Cuide do seu sorriso com quem trata cada detalhe com rigor e delicadeza — a {name} acompanha você em cada etapa, sem desconforto e sem pressa.", "Marcar consulta"),
    "physio": ("Recupere seu <span class='hl'>movimento</span>.",
               "Trate a dor e recupere a mobilidade com quem te acompanha de perto — a {name} monta um plano de tratamento sob medida pra você, passo a passo.", "Marcar sessão"),
    "psychology": ("Cuide da sua <span class='hl'>mente</span>.",
                   "Um espaço seguro pra falar e ser ouvido, sem julgamentos — a {name} acompanha você no seu próprio ritmo, com total sigilo.", "Marcar consulta"),
    "food": ("Sabor que faz você <span class='hl'>voltar</span>.",
             "Sabores que ficam na memória. Na {name}, cada prato é feito para surpreender — venha sentir a diferença.", "Ver o espaço"),
    "cafe": ("Seu momento de <span class='hl'>pausa</span>.",
             "Um café como deve ser, num espaço pensado pra desacelerar — a {name} é o lugar certo pra parar, respirar e saborear.", "Ver o espaço"),
    "restaurant": ("Uma mesa à sua <span class='hl'>espera</span>.",
                   "Pratos pensados nos mínimos detalhes, num ambiente que convida a ficar — a {name} é o lugar certo pra uma refeição inesquecível.", "Reservar mesa"),
    "ecommerce": ("Suas compras, a um <span class='hl'>clique</span> de distância.",
                  "Tudo que você precisa, a um clique de distância. Descubra a coleção da {name} e receba em casa, com toda comodidade.", "Ver produtos"),
    "services": ("Soluções sob <span class='hl'>medida</span> pro que você precisa.",
                 "Resolva o que precisa sem complicação. A {name} cuida de tudo com profissionalismo, agilidade e total confiança.", "Pedir orçamento"),
    "legal": ("Defendemos os seus <span class='hl'>direitos</span>.",
              "Seus direitos em boas mãos. A {name} oferece assessoria jurídica clara e direta, na hora que você mais precisa.", "Marcar reunião"),
    "sports": ("Supere seus <span class='hl'>limites</span>.",
               "Supere seus limites com quem te acompanha de perto. Na {name}, cada treino é pensado pra te levar mais longe.", "Marcar aula experimental"),
    "barber": ("Seu visual, no <span class='hl'>ponto certo</span>.",
               "Saia daqui diferente. Na {name}, cada corte é feito com precisão, estilo e atenção a cada detalhe.", "Marcar horário"),
    "construction": ("Construímos seu <span class='hl'>projeto</span>, do início ao fim.",
                      "Realize o projeto que você imagina. A {name} transforma seu espaço do início ao fim, com rigor, segurança e sem surpresas.", "Pedir orçamento"),
    "generic": ("Bem-vindo à <span class='hl'>{name}</span>.",
                "A solução que você procurava está aqui. Fale com a {name} e descubra como podemos ajudar.", "Fale conosco"),
}


# Closing CTA band — (headline, supporting line) per niche, natural and
# fact-safe (no invented specifics, same spirit as FAQ/WHY_US above).
CTA_BAND = {
    "health": ("Cuide de si hoje — marque a sua consulta.",
               "Escolha o horário que lhe for mais conveniente — tratamos do resto."),
    "dentist": ("Marque a sua consulta e cuide do seu sorriso.",
                "Escolha o horário que lhe for mais conveniente — tratamos do resto."),
    "physio": ("Comece hoje a recuperar o seu movimento.",
               "Marque a sua primeira sessão e trace connosco o seu plano de recuperação."),
    "psychology": ("Dê o primeiro passo — fale connosco.",
                   "Marque a sua primeira consulta, sem compromisso, quando se sentir pronto."),
    "food": ("Venha provar. Esperamos por si.",
             "Reserve a sua mesa ou simplesmente apareça — temos sempre um lugar à sua espera."),
    "cafe": ("Venha tomar um café com calma.",
             "Apareça quando lhe der jeito — temos sempre um lugar à sua espera."),
    "restaurant": ("Reserve já a sua mesa.",
                   "Venha viver uma experiência gastronómica que vai querer repetir."),
    "ecommerce": ("Descubra tudo o que temos para si.",
                  "Explore o catálogo e encontre o que procura, com entrega e pagamento simples."),
    "services": ("Vamos começar? Fale connosco hoje.",
                 "Conte-nos o que precisa e temos todo o gosto em apresentar uma proposta à sua medida."),
    "legal": ("Precisa de aconselhamento? Fale connosco.",
              "Marque uma consulta inicial e analisamos a sua situação com toda a confidencialidade."),
    "sports": ("Pronto para começar? Marque o seu treino.",
               "Dê o primeiro passo hoje — adaptamos o plano ao seu nível e aos seus objetivos."),
    "barber": ("Pronto para um corte à altura?",
               "Marque o seu horário — tratamos do resto, do corte à barba."),
    "construction": ("Pronto para começar a sua obra?",
                      "Fale connosco e receba um orçamento sem compromisso."),
    "generic": ("Vamos conversar sobre o que precisa.",
                "Fale connosco e vamos perceber juntos a melhor forma de o ajudar."),
}

CTA_BAND_BR = {
    "health": ("Cuide de você hoje — marque sua consulta.",
               "Escolha o horário que for melhor pra você — cuidamos do resto."),
    "dentist": ("Marque sua consulta e cuide do seu sorriso.",
                "Escolha o horário que for melhor pra você — cuidamos do resto."),
    "physio": ("Comece hoje a recuperar seu movimento.",
               "Marque sua primeira sessão e trace com a gente seu plano de recuperação."),
    "psychology": ("Dê o primeiro passo — fale conosco.",
                   "Marque sua primeira consulta, sem compromisso, quando se sentir pronto."),
    "food": ("Venha experimentar. Esperamos por você.",
             "Reserve sua mesa ou simplesmente apareça — sempre temos um lugar esperando por você."),
    "cafe": ("Venha tomar um café com calma.",
             "Apareça quando for melhor pra você — sempre temos um lugar esperando por você."),
    "restaurant": ("Reserve já sua mesa.",
                   "Venha viver uma experiência gastronômica que você vai querer repetir."),
    "ecommerce": ("Descubra tudo o que temos pra você.",
                  "Explore o catálogo e encontre o que procura, com entrega e pagamento simples."),
    "services": ("Vamos começar? Fale conosco hoje.",
                 "Conte pra gente o que você precisa e teremos prazer em apresentar uma proposta sob medida."),
    "legal": ("Precisa de assessoria? Fale conosco.",
              "Agende uma consulta inicial e analisamos sua situação com total sigilo."),
    "sports": ("Pronto pra começar? Marque seu treino.",
               "Dê o primeiro passo hoje — adaptamos o plano ao seu nível e aos seus objetivos."),
    "barber": ("Pronto pra um corte à altura?",
               "Marque seu horário — a gente cuida do resto, do corte à barba."),
    "construction": ("Pronto pra começar sua obra?",
                      "Fale conosco e receba um orçamento sem compromisso."),
    "generic": ("Vamos conversar sobre o que você precisa.",
                "Fale com a gente e vamos entender juntos a melhor forma de ajudar você."),
}


# Value band = 4 (icon, title, subtitle) tiles. Generic, niche-true, no facts.
VALUE_TILES = {
    "health": [("calendar", "Marcação fácil", "Telefone, WhatsApp ou online"),
               ("heart", "Atendimento próximo", "Ouvimos cada paciente"),
               ("shield", "Higiene e confidencialidade", "A sua segurança primeiro"),
               ("smile", "Foco no seu bem-estar", "Prevenção e acompanhamento")],
    "dentist": [("calendar", "Marcação fácil", "Telefone, WhatsApp ou online"),
                ("shield", "Higiene rigorosa", "Esterilização em cada consulta"),
                ("smile", "Tratamento sem dor", "Conforto em primeiro lugar"),
                ("heart", "Acompanhamento próximo", "Cuidamos do seu sorriso a longo prazo")],
    "physio": [("calendar", "Marcação fácil", "Telefone, WhatsApp ou online"),
               ("heart", "Acompanhamento próximo", "Avaliação e evolução passo a passo"),
               ("shield", "Plano personalizado", "Ajustado à sua recuperação"),
               ("bolt", "Resultados reais", "Foco em recuperar o seu movimento")],
    "psychology": [("calendar", "Marcação fácil", "Telefone, WhatsApp ou online"),
                   ("shield", "Confidencialidade total", "O que partilha fica entre nós"),
                   ("heart", "Escuta sem julgamentos", "Um espaço seguro para si"),
                   ("smile", "Ao seu ritmo", "Sem pressas, sem pressões")],
    "food": [("clock", "A qualquer hora", "A sua pausa do dia"),
             ("heart", "Feito com carinho", "Cada detalhe conta"),
             ("star", "Qualidade", "Ingredientes selecionados"),
             ("chat", "Atendimento simpático", "Sinta-se em casa")],
    "cafe": [("clock", "A qualquer hora", "A sua pausa do dia"),
             ("heart", "Feito com carinho", "Cada chávena conta"),
             ("star", "Qualidade", "Grãos e ingredientes selecionados"),
             ("chat", "Atendimento simpático", "Sinta-se em casa")],
    "restaurant": [("calendar", "Reserva fácil", "Telefone, WhatsApp ou online"),
                   ("heart", "Feito com carinho", "Cada prato é cuidado ao detalhe"),
                   ("star", "Qualidade", "Ingredientes selecionados"),
                   ("chat", "Atendimento atento", "Uma experiência a lembrar")],
    "ecommerce": [("mobile", "Compra fácil", "A partir do telemóvel"),
                  ("shield", "Pagamento seguro", "Com toda a confiança"),
                  ("bolt", "Entrega rápida", "Receba em casa"),
                  ("chat", "Apoio ao cliente", "Estamos cá para ajudar")],
    "services": [("calendar", "Marcação simples", "Quando lhe der jeito"),
                 ("shield", "Profissionalismo", "Trabalho de confiança"),
                 ("bolt", "Resposta rápida", "Sem o deixar à espera"),
                 ("chat", "Orçamento claro", "Sem surpresas")],
    "legal": [("calendar", "Reunião rápida", "Presencial ou online"),
              ("shield", "Confidencialidade", "O seu caso em segurança"),
              ("chat", "Linguagem clara", "Sem juridiquês"),
              ("check", "Acompanhamento", "Do início ao fim")],
    "sports": [("calendar", "Horários flexíveis", "Treina quando lhe der jeito"),
               ("heart", "Acompanhamento próximo", "Atenção a cada evolução"),
               ("star", "Treinadores certificados", "Experiência comprovada"),
               ("bolt", "Resultados reais", "Planos à sua medida")],
    "barber": [("calendar", "Marcação fácil", "Telefone ou WhatsApp"),
               ("scissors", "Barbeiros experientes", "Técnica e precisão"),
               ("star", "Produtos de qualidade", "Cuidado completo"),
               ("clock", "Sem demoras", "O seu tempo importa")],
    "construction": [("shield", "Trabalho seguro", "Normas em primeiro lugar"),
                      ("calendar", "Prazos cumpridos", "Planeamento rigoroso"),
                      ("star", "Mão de obra qualificada", "Equipa experiente"),
                      ("chat", "Orçamento claro", "Sem surpresas no final")],
    "generic": [("calendar", "Fácil de contactar", "Quando precisar"),
                ("shield", "Confiança", "Trabalho sério"),
                ("bolt", "Resposta rápida", "Sem esperas"),
                ("heart", "Atendimento próximo", "Pensado em si")],
}

VALUE_TILES_BR = {
    "health": [("calendar", "Agendamento fácil", "Telefone, WhatsApp ou online"),
               ("heart", "Atendimento próximo", "Ouvimos cada paciente"),
               ("shield", "Higiene e confidencialidade", "Sua segurança em primeiro lugar"),
               ("smile", "Foco no seu bem-estar", "Prevenção e acompanhamento")],
    "dentist": [("calendar", "Agendamento fácil", "Telefone, WhatsApp ou online"),
                ("shield", "Higiene rigorosa", "Esterilização em cada consulta"),
                ("smile", "Tratamento sem dor", "Conforto em primeiro lugar"),
                ("heart", "Acompanhamento próximo", "Cuidamos do seu sorriso a longo prazo")],
    "physio": [("calendar", "Agendamento fácil", "Telefone, WhatsApp ou online"),
               ("heart", "Acompanhamento próximo", "Avaliação e evolução passo a passo"),
               ("shield", "Plano personalizado", "Ajustado à sua recuperação"),
               ("bolt", "Resultados reais", "Foco em recuperar seu movimento")],
    "psychology": [("calendar", "Agendamento fácil", "Telefone, WhatsApp ou online"),
                   ("shield", "Sigilo total", "O que você compartilha fica entre nós"),
                   ("heart", "Escuta sem julgamentos", "Um espaço seguro pra você"),
                   ("smile", "No seu ritmo", "Sem pressa, sem pressão")],
    "food": [("clock", "A qualquer hora", "Sua pausa do dia"),
             ("heart", "Feito com carinho", "Cada detalhe conta"),
             ("star", "Qualidade", "Ingredientes selecionados"),
             ("chat", "Atendimento simpático", "Sinta-se em casa")],
    "cafe": [("clock", "A qualquer hora", "Sua pausa do dia"),
             ("heart", "Feito com carinho", "Cada xícara conta"),
             ("star", "Qualidade", "Grãos e ingredientes selecionados"),
             ("chat", "Atendimento simpático", "Sinta-se em casa")],
    "restaurant": [("calendar", "Reserva fácil", "Telefone, WhatsApp ou online"),
                   ("heart", "Feito com carinho", "Cada prato é cuidado no detalhe"),
                   ("star", "Qualidade", "Ingredientes selecionados"),
                   ("chat", "Atendimento atento", "Uma experiência pra lembrar")],
    "ecommerce": [("mobile", "Compra fácil", "Direto do celular"),
                  ("shield", "Pagamento seguro", "Com toda a confiança"),
                  ("bolt", "Entrega rápida", "Receba em casa"),
                  ("chat", "Suporte ao cliente", "Estamos aqui pra ajudar")],
    "services": [("calendar", "Agendamento simples", "Quando for melhor pra você"),
                 ("shield", "Profissionalismo", "Trabalho de confiança"),
                 ("bolt", "Resposta rápida", "Sem deixar você esperando"),
                 ("chat", "Orçamento claro", "Sem surpresas")],
    "legal": [("calendar", "Reunião rápida", "Presencial ou online"),
              ("shield", "Confidencialidade", "Seu caso em segurança"),
              ("chat", "Linguagem clara", "Sem juridiquês"),
              ("check", "Acompanhamento", "Do início ao fim")],
    "sports": [("calendar", "Horários flexíveis", "Treine quando for melhor pra você"),
               ("heart", "Acompanhamento próximo", "Atenção a cada evolução"),
               ("star", "Treinadores certificados", "Experiência comprovada"),
               ("bolt", "Resultados reais", "Planos sob medida")],
    "barber": [("calendar", "Agendamento fácil", "Telefone ou WhatsApp"),
               ("scissors", "Barbeiros experientes", "Técnica e precisão"),
               ("star", "Produtos de qualidade", "Cuidado completo"),
               ("clock", "Sem demora", "Seu tempo importa")],
    "construction": [("shield", "Trabalho seguro", "Normas em primeiro lugar"),
                      ("calendar", "Prazos cumpridos", "Planejamento rigoroso"),
                      ("star", "Mão de obra qualificada", "Equipe experiente"),
                      ("chat", "Orçamento claro", "Sem surpresas no final")],
    "generic": [("calendar", "Fácil de contatar", "Quando você precisar"),
                ("shield", "Confiança", "Trabalho sério"),
                ("bolt", "Resposta rápida", "Sem demora"),
                ("heart", "Atendimento próximo", "Pensado pra você")],
}

# "Why us" feature grid per niche: a title + (icon, title, text) items.
WHY_US = {
    "health": ("Um cuidado que faz a diferença", [
        ("heart", "Atendimento próximo", "Ouvimos as suas preocupações e explicamos cada passo, sem pressas."),
        ("shield", "Higiene e segurança", "Levamos a esterilização e a sua segurança muito a sério."),
        ("calendar", "Marcação simples", "Agende a sua consulta por telefone, WhatsApp ou online."),
        ("smile", "Foco no seu bem-estar", "Da prevenção ao acompanhamento, cuidamos da sua saúde."),
        ("clock", "Horários que lhe dão jeito", "Encontramos um horário que se adapta ao seu dia."),
        ("chat", "Explicamos tudo", "Sem linguagem complicada — fica a perceber cada opção.")]),
    "dentist": ("Um sorriso tratado com rigor e carinho", [
        ("smile", "Tratamento sem dor", "Técnicas e anestesia pensadas para o seu conforto."),
        ("shield", "Esterilização rigorosa", "Seguimos os mais altos padrões de higiene em cada consulta."),
        ("calendar", "Marcação simples", "Agende a sua consulta por telefone, WhatsApp ou online."),
        ("heart", "Atendimento próximo", "Explicamos cada tratamento, sem pressas."),
        ("star", "Equipa experiente", "Profissionais dedicados à sua saúde oral."),
        ("clock", "Horários que lhe dão jeito", "Encontramos um horário que se adapta ao seu dia.")]),
    "physio": ("Recuperação acompanhada de perto", [
        ("heart", "Acompanhamento próximo", "Seguimos a sua evolução em cada sessão."),
        ("shield", "Plano personalizado", "Ajustado à sua lesão e aos seus objetivos."),
        ("calendar", "Marcação simples", "Agende a sua sessão por telefone, WhatsApp ou online."),
        ("bolt", "Foco em resultados", "Cada sessão pensada para o fazer avançar."),
        ("star", "Equipa qualificada", "Profissionais experientes em reabilitação."),
        ("chat", "Avaliação inicial", "Começamos por perceber a sua condição e objetivos.")]),
    "psychology": ("Um espaço seguro para si", [
        ("shield", "Confidencialidade total", "Tudo o que partilha fica entre nós."),
        ("heart", "Escuta sem julgamentos", "Ouvimos com atenção e sem pressas."),
        ("calendar", "Marcação simples", "Agende a sua consulta por telefone, WhatsApp ou online."),
        ("smile", "Ao seu ritmo", "Cada pessoa avança ao seu próprio tempo."),
        ("star", "Acompanhamento profissional", "Formação e experiência comprovadas."),
        ("chat", "Primeira consulta", "Começamos por perceber o que o traz até nós.")]),
    "food": ("Porque nos vai querer visitar", [
        ("heart", "Feito com carinho", "Cada prato é preparado com cuidado e dedicação."),
        ("star", "Ingredientes de qualidade", "Escolhemos bem o que serve a sua mesa."),
        ("clock", "A sua pausa perfeita", "Um espaço para abrandar a qualquer hora do dia."),
        ("chat", "Atendimento caloroso", "Sinta-se sempre bem-vindo e em casa."),
        ("smile", "Ambiente acolhedor", "Pensado para momentos bem passados."),
        ("pin", "Fácil de encontrar", "Venha ter connosco — esperamos por si.")]),
    "cafe": ("Porque nos vai querer visitar", [
        ("heart", "Feito com carinho", "Cada chávena é preparada com cuidado."),
        ("star", "Grãos selecionados", "Escolhemos bem o que serve a sua chávena."),
        ("clock", "A sua pausa perfeita", "Um espaço para abrandar a qualquer hora do dia."),
        ("chat", "Atendimento caloroso", "Sinta-se sempre bem-vindo."),
        ("smile", "Ambiente acolhedor", "Pensado para momentos bem passados."),
        ("pin", "Fácil de encontrar", "Venha ter connosco — esperamos por si.")]),
    "restaurant": ("Porque nos vai querer visitar", [
        ("heart", "Feito com carinho", "Cada prato é preparado com cuidado e dedicação."),
        ("star", "Ingredientes de qualidade", "Escolhemos bem o que serve a sua mesa."),
        ("calendar", "Reserva simples", "Reserve a sua mesa por telefone, WhatsApp ou online."),
        ("chat", "Atendimento atento", "Cuidamos de cada detalhe da sua experiência."),
        ("smile", "Ambiente acolhedor", "Pensado para momentos bem passados."),
        ("pin", "Fácil de encontrar", "Venha ter connosco — esperamos por si.")]),
    "ecommerce": ("Comprar aqui é simples e seguro", [
        ("mobile", "Compra em qualquer lado", "A loja acompanha-o no telemóvel."),
        ("shield", "Pagamento protegido", "Os seus dados ficam seguros."),
        ("bolt", "Entrega rápida", "Receba as suas compras em casa."),
        ("chat", "Apoio quando precisa", "Estamos cá para qualquer dúvida."),
        ("star", "Produtos escolhidos a dedo", "Selecionamos o que vale a pena."),
        ("heart", "Feito a pensar em si", "Uma experiência de compra sem complicações.")]),
    "services": ("Trabalho em que pode confiar", [
        ("shield", "Profissionalismo", "Fazemos o trabalho bem feito, à primeira."),
        ("calendar", "Marcação simples", "Agende quando lhe for mais conveniente."),
        ("bolt", "Resposta rápida", "Não o deixamos à espera."),
        ("chat", "Orçamento claro", "Sabe sempre o que vai pagar, sem surpresas."),
        ("heart", "Atendimento próximo", "Tratamos de tudo com atenção ao detalhe."),
        ("star", "Qualidade garantida", "Comprometemo-nos com o resultado.")]),
    "legal": ("Apoio jurídico em que pode confiar", [
        ("shield", "Confidencialidade total", "O seu caso tratado com total discrição."),
        ("chat", "Sem juridiquês", "Explicamos cada passo em linguagem simples."),
        ("calendar", "Disponibilidade", "Reuniões presenciais ou online, quando precisar."),
        ("check", "Acompanhamento próximo", "Estamos consigo do início à resolução."),
        ("star", "Rigor e profissionalismo", "Defendemos os seus interesses com seriedade."),
        ("heart", "Atenção ao seu caso", "Cada situação é única e tratada como tal.")]),
    "sports": ("Treino feito para si", [
        ("heart", "Acompanhamento próximo", "Seguimos a sua evolução passo a passo."),
        ("star", "Treinadores certificados", "Experiência e formação comprovadas."),
        ("calendar", "Horários flexíveis", "Encaixe o treino na sua rotina."),
        ("bolt", "Resultados reais", "Planos ajustados aos seus objetivos."),
        ("shield", "Ambiente motivador", "Um espaço onde se sente bem-vindo."),
        ("chat", "Avaliação inicial", "Começamos por perceber o que precisa.")]),
    "barber": ("Uma barbearia em que pode confiar", [
        ("scissors", "Técnica apurada", "Cortes e acabamentos com precisão e atenção ao detalhe."),
        ("star", "Barbeiros experientes", "Anos de ofício dedicados ao cuidado masculino."),
        ("calendar", "Marcação simples", "Reserve o seu horário por telefone ou WhatsApp."),
        ("heart", "Ambiente descontraído", "Um espaço pensado para relaxar enquanto é tratado."),
        ("shield", "Higiene em primeiro lugar", "Material e espaço sempre cuidados."),
        ("clock", "Pontualidade", "O seu tempo é respeitado.")]),
    "construction": ("Uma obra em que pode confiar", [
        ("shield", "Segurança em primeiro lugar", "Cumprimos as normas em cada fase da obra."),
        ("calendar", "Planeamento rigoroso", "Prazos definidos e cumpridos."),
        ("star", "Equipa qualificada", "Profissionais experientes em cada especialidade."),
        ("chat", "Orçamento transparente", "Sabe sempre o que vai pagar, sem surpresas."),
        ("bolt", "Resposta rápida", "Visitamos o local e respondemos com agilidade."),
        ("heart", "Acompanhamento próximo", "Mantemo-lo informado em cada etapa.")]),
    "generic": ("Porque somos a escolha certa", [
        ("heart", "Atendimento próximo", "Tratamos cada cliente como único."),
        ("shield", "Confiança", "Um trabalho sério, do início ao fim."),
        ("bolt", "Resposta rápida", "Estamos cá quando precisa."),
        ("star", "Qualidade", "Comprometidos com o melhor resultado."),
        ("calendar", "Fácil de contactar", "A um telefonema de distância."),
        ("chat", "Comunicação clara", "Explicamos tudo sem complicar.")]),
}

WHY_US_BR = {
    "health": ("Um cuidado que faz a diferença", [
        ("heart", "Atendimento próximo", "Ouvimos suas preocupações e explicamos cada passo, sem pressa."),
        ("shield", "Higiene e segurança", "Levamos a esterilização e sua segurança muito a sério."),
        ("calendar", "Agendamento simples", "Marque sua consulta por telefone, WhatsApp ou online."),
        ("smile", "Foco no seu bem-estar", "Da prevenção ao acompanhamento, cuidamos da sua saúde."),
        ("clock", "Horários que funcionam pra você", "Encontramos um horário que se encaixa no seu dia."),
        ("chat", "Explicamos tudo", "Sem linguagem complicada — você entende cada opção.")]),
    "dentist": ("Um sorriso tratado com rigor e carinho", [
        ("smile", "Tratamento sem dor", "Técnicas e anestesia pensadas pro seu conforto."),
        ("shield", "Esterilização rigorosa", "Seguimos os mais altos padrões de higiene em cada consulta."),
        ("calendar", "Agendamento simples", "Marque sua consulta por telefone, WhatsApp ou online."),
        ("heart", "Atendimento próximo", "Explicamos cada tratamento, sem pressa."),
        ("star", "Equipe experiente", "Profissionais dedicados à sua saúde bucal."),
        ("clock", "Horários que funcionam pra você", "Encontramos um horário que se encaixa no seu dia.")]),
    "physio": ("Recuperação acompanhada de perto", [
        ("heart", "Acompanhamento próximo", "Seguimos sua evolução em cada sessão."),
        ("shield", "Plano personalizado", "Ajustado à sua lesão e aos seus objetivos."),
        ("calendar", "Agendamento simples", "Marque sua sessão por telefone, WhatsApp ou online."),
        ("bolt", "Foco em resultados", "Cada sessão pensada pra te fazer avançar."),
        ("star", "Equipe qualificada", "Profissionais experientes em reabilitação."),
        ("chat", "Avaliação inicial", "Começamos entendendo sua condição e seus objetivos.")]),
    "psychology": ("Um espaço seguro pra você", [
        ("shield", "Sigilo total", "Tudo que você compartilha fica entre nós."),
        ("heart", "Escuta sem julgamentos", "Ouvimos com atenção e sem pressa."),
        ("calendar", "Agendamento simples", "Marque sua consulta por telefone, WhatsApp ou online."),
        ("smile", "No seu ritmo", "Cada pessoa avança no seu próprio tempo."),
        ("star", "Acompanhamento profissional", "Formação e experiência comprovadas."),
        ("chat", "Primeira consulta", "Começamos entendendo o que te traz até aqui.")]),
    "food": ("Por que você vai querer nos visitar", [
        ("heart", "Feito com carinho", "Cada prato é preparado com cuidado e dedicação."),
        ("star", "Ingredientes de qualidade", "Escolhemos bem o que vai pra sua mesa."),
        ("clock", "Sua pausa perfeita", "Um espaço pra desacelerar a qualquer hora do dia."),
        ("chat", "Atendimento caloroso", "Sinta-se sempre bem-vindo e em casa."),
        ("smile", "Ambiente acolhedor", "Pensado pra momentos bem vividos."),
        ("pin", "Fácil de encontrar", "Venha nos visitar — esperamos por você.")]),
    "cafe": ("Por que você vai querer nos visitar", [
        ("heart", "Feito com carinho", "Cada xícara é preparada com cuidado."),
        ("star", "Grãos selecionados", "Escolhemos bem o que vai pra sua xícara."),
        ("clock", "Sua pausa perfeita", "Um espaço pra desacelerar a qualquer hora do dia."),
        ("chat", "Atendimento caloroso", "Sinta-se sempre bem-vindo."),
        ("smile", "Ambiente acolhedor", "Pensado pra momentos bem vividos."),
        ("pin", "Fácil de encontrar", "Venha nos visitar — esperamos por você.")]),
    "restaurant": ("Por que você vai querer nos visitar", [
        ("heart", "Feito com carinho", "Cada prato é preparado com cuidado e dedicação."),
        ("star", "Ingredientes de qualidade", "Escolhemos bem o que vai pra sua mesa."),
        ("calendar", "Reserva simples", "Reserve sua mesa por telefone, WhatsApp ou online."),
        ("chat", "Atendimento atento", "Cuidamos de cada detalhe da sua experiência."),
        ("smile", "Ambiente acolhedor", "Pensado pra momentos bem vividos."),
        ("pin", "Fácil de encontrar", "Venha nos visitar — esperamos por você.")]),
    "ecommerce": ("Comprar aqui é simples e seguro", [
        ("mobile", "Compre de qualquer lugar", "A loja vai com você no celular."),
        ("shield", "Pagamento protegido", "Seus dados ficam seguros."),
        ("bolt", "Entrega rápida", "Receba suas compras em casa."),
        ("chat", "Suporte quando precisar", "Estamos aqui pra qualquer dúvida."),
        ("star", "Produtos escolhidos a dedo", "Selecionamos o que vale a pena."),
        ("heart", "Feito pensando em você", "Uma experiência de compra sem complicação.")]),
    "services": ("Trabalho em que você pode confiar", [
        ("shield", "Profissionalismo", "Fazemos o trabalho bem feito, de primeira."),
        ("calendar", "Agendamento simples", "Marque quando for melhor pra você."),
        ("bolt", "Resposta rápida", "Não deixamos você esperando."),
        ("chat", "Orçamento claro", "Você sempre sabe o que vai pagar, sem surpresas."),
        ("heart", "Atendimento próximo", "Cuidamos de tudo com atenção aos detalhes."),
        ("star", "Qualidade garantida", "Nos comprometemos com o resultado.")]),
    "legal": ("Assessoria jurídica em que você pode confiar", [
        ("shield", "Confidencialidade total", "Seu caso tratado com total discrição."),
        ("chat", "Sem juridiquês", "Explicamos cada passo em linguagem simples."),
        ("calendar", "Disponibilidade", "Reuniões presenciais ou online, quando você precisar."),
        ("check", "Acompanhamento próximo", "Estamos com você do início à resolução."),
        ("star", "Rigor e profissionalismo", "Defendemos seus interesses com seriedade."),
        ("heart", "Atenção ao seu caso", "Cada situação é única e tratada como tal.")]),
    "sports": ("Treino feito pra você", [
        ("heart", "Acompanhamento próximo", "Seguimos sua evolução passo a passo."),
        ("star", "Treinadores certificados", "Experiência e formação comprovadas."),
        ("calendar", "Horários flexíveis", "Encaixe o treino na sua rotina."),
        ("bolt", "Resultados reais", "Planos ajustados aos seus objetivos."),
        ("shield", "Ambiente motivador", "Um espaço onde você se sente bem-vindo."),
        ("chat", "Avaliação inicial", "Começamos entendendo o que você precisa.")]),
    "barber": ("Uma barbearia em que você pode confiar", [
        ("scissors", "Técnica apurada", "Cortes e acabamentos com precisão e atenção ao detalhe."),
        ("star", "Barbeiros experientes", "Anos de ofício dedicados ao cuidado masculino."),
        ("calendar", "Agendamento simples", "Reserve seu horário por telefone ou WhatsApp."),
        ("heart", "Ambiente descontraído", "Um espaço pensado pra você relaxar enquanto é atendido."),
        ("shield", "Higiene em primeiro lugar", "Material e espaço sempre cuidados."),
        ("clock", "Pontualidade", "Seu tempo é respeitado.")]),
    "construction": ("Uma obra em que você pode confiar", [
        ("shield", "Segurança em primeiro lugar", "Cumprimos as normas em cada fase da obra."),
        ("calendar", "Planejamento rigoroso", "Prazos definidos e cumpridos."),
        ("star", "Equipe qualificada", "Profissionais experientes em cada especialidade."),
        ("chat", "Orçamento transparente", "Você sempre sabe o que vai pagar, sem surpresas."),
        ("bolt", "Resposta rápida", "Visitamos o local e respondemos com agilidade."),
        ("heart", "Acompanhamento próximo", "Mantemos você informado em cada etapa.")]),
    "generic": ("Por que somos a escolha certa", [
        ("heart", "Atendimento próximo", "Tratamos cada cliente como único."),
        ("shield", "Confiança", "Um trabalho sério, do início ao fim."),
        ("bolt", "Resposta rápida", "Estamos aqui quando você precisar."),
        ("star", "Qualidade", "Comprometidos com o melhor resultado."),
        ("calendar", "Fácil de contatar", "A um telefonema de distância."),
        ("chat", "Comunicação clara", "Explicamos tudo sem complicar.")]),
}

# Process steps per niche: title + (step title, text) list.
STEPS = {
    "health": ("A sua visita, passo a passo", [
        ("Marque a consulta", "Escolha o horário que lhe der jeito."),
        ("Avaliação", "Ouvimos e observamos com atenção."),
        ("Plano de tratamento", "Explicamos as opções com clareza."),
        ("Acompanhamento", "Cuidamos da sua saúde ao longo do tempo.")]),
    "dentist": ("A sua consulta, passo a passo", [
        ("Marque a consulta", "Escolha o horário que lhe der jeito."),
        ("Avaliação", "Observamos e explicamos o que encontramos."),
        ("Plano de tratamento", "Apresentamos as opções, com clareza."),
        ("Acompanhamento", "Cuidamos do seu sorriso ao longo do tempo.")]),
    "physio": ("A sua recuperação, passo a passo", [
        ("Marque a sessão", "Escolha o horário que lhe der jeito."),
        ("Avaliação inicial", "Percebemos a sua condição e objetivos."),
        ("Plano de tratamento", "Definimos os exercícios e sessões certas para si."),
        ("Acompanhamento", "Ajustamos o plano conforme a sua evolução.")]),
    "psychology": ("A sua consulta, passo a passo", [
        ("Marque a consulta", "Escolha o horário que lhe der jeito."),
        ("Primeira conversa", "Ouvimos o que o traz até nós, sem pressas."),
        ("Plano de acompanhamento", "Definimos juntos o caminho a seguir."),
        ("Sessões regulares", "Continuamos a trabalhar ao seu ritmo.")]),
    "food": ("Como funciona", [
        ("Venha ou reserve", "Apareça ou reserve a sua mesa."),
        ("Escolha", "Descubra o que temos para si."),
        ("Saboreie", "Deixe-se ficar e aproveite."),
        ("Volte sempre", "Esperamos por si da próxima vez.")]),
    "cafe": ("Como funciona", [
        ("Apareça", "Venha quando lhe der jeito."),
        ("Escolha", "Descubra o que temos para si."),
        ("Saboreie", "Sente-se e aproveite o momento."),
        ("Volte sempre", "Esperamos por si da próxima vez.")]),
    "restaurant": ("Como funciona", [
        ("Reserve ou apareça", "Reserve a sua mesa ou simplesmente apareça."),
        ("Escolha", "Descubra o que temos para si."),
        ("Saboreie", "Deixe-se ficar e aproveite."),
        ("Volte sempre", "Esperamos por si da próxima vez.")]),
    "ecommerce": ("Comprar é rápido", [
        ("Explore", "Veja tudo o que temos para si."),
        ("Adicione ao carrinho", "Escolha o que mais gosta."),
        ("Pague em segurança", "Vários métodos à escolha."),
        ("Receba em casa", "Entregamos onde quiser.")]),
    "services": ("Como trabalhamos", [
        ("Fale connosco", "Conte-nos o que precisa."),
        ("Orçamento", "Apresentamos uma proposta clara."),
        ("Mãos à obra", "Tratamos de tudo por si."),
        ("Resultado", "Entregamos com qualidade.")]),
    "legal": ("Como podemos ajudar", [
        ("Marque uma reunião", "Conte-nos a sua situação."),
        ("Análise do caso", "Avaliamos as suas opções."),
        ("Estratégia", "Definimos o melhor caminho, consigo."),
        ("Resolução", "Acompanhamos até ao fim.")]),
    "sports": ("Como começar", [
        ("Avaliação inicial", "Percebemos o seu objetivo e condição física."),
        ("Plano de treino", "Montamos um plano à sua medida."),
        ("Primeiras sessões", "Começa a treinar com acompanhamento."),
        ("Evolução contínua", "Ajustamos o plano ao longo do tempo.")]),
    "barber": ("Como funciona", [
        ("Marque o seu horário", "Escolha o dia e a hora que lhe der jeito."),
        ("Diga o que pretende", "Corte, barba ou os dois — à sua escolha."),
        ("Deixe-se cuidar", "Relaxe enquanto tratamos do seu visual."),
        ("Saia renovado", "Pronto para o que vier a seguir.")]),
    "construction": ("Como trabalhamos", [
        ("Visita ao local", "Avaliamos o espaço e as suas necessidades."),
        ("Orçamento", "Apresentamos uma proposta clara e detalhada."),
        ("Execução da obra", "Tratamos de tudo, com rigor e segurança."),
        ("Entrega final", "Vistoria final e obra pronta a usar.")]),
    "generic": ("Como funciona", [
        ("Fale connosco", "Diga-nos o que precisa."),
        ("Proposta", "Apresentamos a melhor solução."),
        ("Execução", "Tratamos de tudo por si."),
        ("Resultado", "Entregamos com qualidade.")]),
}

STEPS_BR = {
    "health": ("Sua visita, passo a passo", [
        ("Marque sua consulta", "Escolha o horário que funciona melhor pra você."),
        ("Avaliação", "Ouvimos e observamos com atenção."),
        ("Plano de tratamento", "Explicamos as opções com clareza."),
        ("Acompanhamento", "Cuidamos da sua saúde ao longo do tempo.")]),
    "dentist": ("Sua consulta, passo a passo", [
        ("Marque a consulta", "Escolha o horário que funciona melhor pra você."),
        ("Avaliação", "Observamos e explicamos o que encontramos."),
        ("Plano de tratamento", "Apresentamos as opções, com clareza."),
        ("Acompanhamento", "Cuidamos do seu sorriso ao longo do tempo.")]),
    "physio": ("Sua recuperação, passo a passo", [
        ("Marque a sessão", "Escolha o horário que funciona melhor pra você."),
        ("Avaliação inicial", "Entendemos sua condição e seus objetivos."),
        ("Plano de tratamento", "Definimos os exercícios e sessões certas pra você."),
        ("Acompanhamento", "Ajustamos o plano conforme sua evolução.")]),
    "psychology": ("Sua consulta, passo a passo", [
        ("Marque a consulta", "Escolha o horário que funciona melhor pra você."),
        ("Primeira conversa", "Ouvimos o que te traz até aqui, sem pressa."),
        ("Plano de acompanhamento", "Definimos juntos o caminho a seguir."),
        ("Sessões regulares", "Continuamos a trabalhar no seu ritmo.")]),
    "food": ("Como funciona", [
        ("Venha ou reserve", "Apareça ou reserve sua mesa."),
        ("Escolha", "Descubra o que temos pra você."),
        ("Saboreie", "Aproveite e fique à vontade."),
        ("Volte sempre", "Esperamos por você na próxima vez.")]),
    "cafe": ("Como funciona", [
        ("Apareça", "Venha quando for melhor pra você."),
        ("Escolha", "Descubra o que temos pra você."),
        ("Saboreie", "Sente-se e aproveite o momento."),
        ("Volte sempre", "Esperamos por você na próxima vez.")]),
    "restaurant": ("Como funciona", [
        ("Reserve ou apareça", "Reserve sua mesa ou simplesmente apareça."),
        ("Escolha", "Descubra o que temos pra você."),
        ("Saboreie", "Aproveite e fique à vontade."),
        ("Volte sempre", "Esperamos por você na próxima vez.")]),
    "ecommerce": ("Comprar é rápido", [
        ("Explore", "Veja tudo o que temos pra você."),
        ("Adicione ao carrinho", "Escolha o que mais gosta."),
        ("Pague com segurança", "Vários métodos à escolha."),
        ("Receba em casa", "Entregamos onde você quiser.")]),
    "services": ("Como trabalhamos", [
        ("Fale conosco", "Conte pra gente o que você precisa."),
        ("Orçamento", "Apresentamos uma proposta clara."),
        ("Mãos à obra", "Cuidamos de tudo pra você."),
        ("Resultado", "Entregamos com qualidade.")]),
    "legal": ("Como podemos ajudar", [
        ("Marque uma reunião", "Conte pra gente sua situação."),
        ("Análise do caso", "Avaliamos suas opções."),
        ("Estratégia", "Definimos o melhor caminho, com você."),
        ("Resolução", "Acompanhamos até o fim.")]),
    "sports": ("Como começar", [
        ("Avaliação inicial", "Entendemos seu objetivo e condição física."),
        ("Plano de treino", "Montamos um plano sob medida pra você."),
        ("Primeiras sessões", "Você começa a treinar com acompanhamento."),
        ("Evolução contínua", "Ajustamos o plano ao longo do tempo.")]),
    "barber": ("Como funciona", [
        ("Marque seu horário", "Escolha o dia e a hora que for melhor pra você."),
        ("Diga o que você quer", "Corte, barba ou os dois — à sua escolha."),
        ("Relaxe e aproveite", "A gente cuida do seu visual."),
        ("Saia renovado", "Pronto pra onde você for.")]),
    "construction": ("Como trabalhamos", [
        ("Visita ao local", "Avaliamos o espaço e suas necessidades."),
        ("Orçamento", "Apresentamos uma proposta clara e detalhada."),
        ("Execução da obra", "Cuidamos de tudo, com rigor e segurança."),
        ("Entrega final", "Vistoria final e obra pronta pra usar.")]),
    "generic": ("Como funciona", [
        ("Fale conosco", "Diga pra gente o que você precisa."),
        ("Proposta", "Apresentamos a melhor solução."),
        ("Execução", "Cuidamos de tudo pra você."),
        ("Resultado", "Entregamos com qualidade.")]),
}

# Frequently asked questions, per niche — generic and safe (no invented facts
# about any specific business): every answer either states something true for
# any business of this type, or points the visitor to contact instead of
# asserting a concrete policy we were never given. Title + 4 (question,
# answer) pairs, same shape as STEPS/WHY_US above.
FAQS = {
    "health": ("Perguntas frequentes", [
        ("Preciso de marcação prévia?", "Sim, recomendamos sempre marcação prévia para garantir o melhor atendimento — contacte-nos por telefone ou WhatsApp para ver a disponibilidade."),
        ("Que documentos devo levar?", "Depende da consulta ou tratamento. Contacte-nos antes da marcação e indicamos tudo o que precisa de trazer."),
        ("Aceitam seguros ou subsistemas de saúde?", "Contacte-nos para confirmar se o seu seguro ou subsistema é aceite neste atendimento."),
        ("Como posso cancelar ou remarcar?", "Avise-nos com antecedência por telefone ou WhatsApp e encontramos o melhor horário alternativo.")]),
    "dentist": ("Perguntas frequentes", [
        ("Preciso de marcação prévia?", "Sim, recomendamos sempre marcação prévia para garantir o melhor atendimento — contacte-nos por telefone ou WhatsApp para ver a disponibilidade."),
        ("O tratamento dói?", "Trabalhamos sempre com o seu conforto em mente — contacte-nos para saber mais sobre as opções disponíveis para o seu caso."),
        ("Aceitam seguros de saúde?", "Contacte-nos para confirmar se o seu seguro é aceite neste atendimento."),
        ("Como posso cancelar ou remarcar?", "Avise-nos com antecedência por telefone ou WhatsApp e encontramos o melhor horário alternativo.")]),
    "physio": ("Perguntas frequentes", [
        ("Preciso de marcação prévia?", "Sim, recomendamos sempre marcação prévia para garantir o melhor atendimento — contacte-nos por telefone ou WhatsApp para ver a disponibilidade."),
        ("Preciso de referência médica?", "Depende do caso — contacte-nos e esclarecemos o que precisa de trazer para a primeira sessão."),
        ("Aceitam seguros de saúde?", "Contacte-nos para confirmar se o seu seguro é aceite neste atendimento."),
        ("Quantas sessões vou precisar?", "Depende da avaliação inicial — após a primeira sessão, damos-lhe uma estimativa realista.")]),
    "psychology": ("Perguntas frequentes", [
        ("Preciso de marcação prévia?", "Sim, recomendamos sempre marcação prévia — contacte-nos por telefone ou WhatsApp para ver a disponibilidade."),
        ("As consultas são confidenciais?", "Sim, tudo o que é partilhado numa consulta é tratado com total sigilo profissional."),
        ("Fazem consultas online?", "Contacte-nos para confirmar se este atendimento está disponível também por videochamada."),
        ("Como posso cancelar ou remarcar?", "Avise-nos com antecedência por telefone ou WhatsApp e encontramos o melhor horário alternativo.")]),
    "food": ("Perguntas frequentes", [
        ("Fazem entregas?", "Contacte-nos para confirmar se entregamos na sua zona e qual o prazo."),
        ("Têm opções vegetarianas ou sem glúten?", "Pergunte-nos sobre o menu do dia — ajustamos sempre que possível às suas preferências."),
        ("É preciso reservar mesa?", "Recomendamos reservar, principalmente ao fim de semana, para garantir lugar."),
        ("Que formas de pagamento aceitam?", "Contacte-nos para confirmar os métodos de pagamento disponíveis no local.")]),
    "cafe": ("Perguntas frequentes", [
        ("Fazem entregas?", "Contacte-nos para confirmar se entregamos na sua zona e qual o prazo."),
        ("Têm opções vegetarianas ou sem glúten?", "Pergunte-nos sobre as opções do dia — ajustamos sempre que possível às suas preferências."),
        ("Posso reservar lugar?", "Contacte-nos para confirmar se aceitamos reservas."),
        ("Que formas de pagamento aceitam?", "Contacte-nos para confirmar os métodos de pagamento disponíveis no local.")]),
    "restaurant": ("Perguntas frequentes", [
        ("É preciso reservar mesa?", "Recomendamos reservar, principalmente ao fim de semana, para garantir lugar."),
        ("Têm opções vegetarianas ou sem glúten?", "Pergunte-nos sobre o menu do dia — ajustamos sempre que possível às suas preferências."),
        ("Fazem entregas ou takeaway?", "Contacte-nos para confirmar as opções disponíveis."),
        ("Que formas de pagamento aceitam?", "Contacte-nos para confirmar os métodos de pagamento disponíveis no local.")]),
    "ecommerce": ("Perguntas frequentes", [
        ("Quanto tempo demora a entrega?", "O prazo varia consoante o destino — contacte-nos ou consulte o checkout para ver a estimativa exata."),
        ("Posso trocar ou devolver um produto?", "Sim, contacte-nos após a compra e explicamos todo o processo de troca ou devolução."),
        ("Que formas de pagamento aceitam?", "Trabalhamos com os métodos de pagamento mais comuns — consulte o checkout para ver todas as opções."),
        ("Enviam para fora do país?", "Contacte-nos para confirmar se fazemos envios para a sua localização.")]),
    "services": ("Perguntas frequentes", [
        ("Como peço um orçamento?", "Contacte-nos por telefone, email ou WhatsApp com os detalhes do que precisa e respondemos o mais rápido possível."),
        ("Trabalham na minha zona?", "Contacte-nos com a sua localização e confirmamos se conseguimos atendê-lo."),
        ("Quanto tempo demora o serviço?", "Depende do trabalho — depois de avaliarmos o pedido, damos-lhe um prazo realista."),
        ("O orçamento tem algum custo?", "Contacte-nos para conhecer as nossas condições de orçamento.")]),
    "legal": ("Perguntas frequentes", [
        ("Como marco uma consulta?", "Contacte-nos por telefone, email ou WhatsApp e encontramos o melhor horário."),
        ("A primeira consulta é paga?", "Contacte-nos para conhecer as nossas condições de consulta inicial."),
        ("O meu caso é tratado com confidencialidade?", "Sim, toda a informação partilhada é tratada com total sigilo profissional."),
        ("Fazem reuniões online?", "Sim, podemos reunir presencialmente ou por videochamada, consoante o que for mais conveniente.")]),
    "sports": ("Perguntas frequentes", [
        ("Preciso de experiência para começar?", "Não, adaptamos o plano ao seu nível, seja qual for o ponto de partida."),
        ("Como funciona a primeira sessão?", "Começamos por uma avaliação inicial para perceber os seus objetivos e definir o plano certo."),
        ("Posso treinar em qualquer horário?", "Contacte-nos para ver os horários disponíveis e encontrarmos o que melhor se adapta à sua rotina."),
        ("É preciso equipamento próprio?", "Depende da modalidade — contacte-nos e indicamos tudo o que precisa de trazer.")]),
    "barber": ("Perguntas frequentes", [
        ("Preciso de marcação?", "Recomendamos marcar com antecedência, mas contacte-nos para ver a disponibilidade na hora."),
        ("Fazem corte e barba na mesma marcação?", "Sim, pode combinar os dois serviços — contacte-nos para confirmar o tempo necessário."),
        ("Atendem crianças?", "Contacte-nos para confirmar se este serviço está disponível."),
        ("Como posso cancelar ou remarcar?", "Avise-nos com antecedência por telefone ou WhatsApp e encontramos um novo horário.")]),
    "construction": ("Perguntas frequentes", [
        ("Como peço um orçamento para a minha obra?", "Contacte-nos por telefone, email ou WhatsApp com os detalhes do projeto e agendamos uma visita ao local."),
        ("Trabalham em obras pequenas e grandes?", "Contacte-nos com os detalhes do seu projeto e confirmamos se conseguimos ajudar."),
        ("Quanto tempo demora a obra?", "Depende da dimensão e complexidade — após a visita ao local, damos-lhe um prazo realista."),
        ("Dão garantia no trabalho realizado?", "Contacte-nos para conhecer as condições de garantia aplicáveis ao seu projeto.")]),
    "generic": ("Perguntas frequentes", [
        ("Como posso entrar em contacto?", "Por telefone, email ou WhatsApp — escolha o que for mais conveniente."),
        ("Trabalham na minha zona?", "Contacte-nos com a sua localização e confirmamos se conseguimos ajudar."),
        ("Quanto tempo demora a resposta?", "Respondemos o mais rápido possível, normalmente no mesmo dia útil."),
        ("Como funciona o processo?", "Começamos por perceber o que precisa e, a partir daí, propomos a melhor solução.")]),
}

FAQS_BR = {
    "health": ("Perguntas frequentes", [
        ("Preciso de agendamento prévio?", "Sim, recomendamos sempre agendar com antecedência para garantir o melhor atendimento — fale conosco por telefone ou WhatsApp para ver a disponibilidade."),
        ("Quais documentos devo levar?", "Depende da consulta ou tratamento. Fale conosco antes do agendamento e informamos tudo o que você precisa trazer."),
        ("Vocês aceitam convênio?", "Fale conosco para confirmar se o seu convênio é aceito neste atendimento."),
        ("Como posso cancelar ou remarcar?", "Avise com antecedência por telefone ou WhatsApp e encontramos o melhor horário alternativo.")]),
    "dentist": ("Perguntas frequentes", [
        ("Preciso de agendamento prévio?", "Sim, recomendamos sempre agendar com antecedência para garantir o melhor atendimento — fale conosco por telefone ou WhatsApp para ver a disponibilidade."),
        ("O tratamento dói?", "Trabalhamos sempre pensando no seu conforto — fale conosco pra saber mais sobre as opções disponíveis pro seu caso."),
        ("Vocês aceitam convênio?", "Fale conosco para confirmar se o seu convênio é aceito neste atendimento."),
        ("Como posso cancelar ou remarcar?", "Avise com antecedência por telefone ou WhatsApp e encontramos o melhor horário alternativo.")]),
    "physio": ("Perguntas frequentes", [
        ("Preciso de agendamento prévio?", "Sim, recomendamos sempre agendar com antecedência para garantir o melhor atendimento — fale conosco por telefone ou WhatsApp pra ver a disponibilidade."),
        ("Preciso de encaminhamento médico?", "Depende do caso — fale conosco e explicamos o que você precisa trazer pra primeira sessão."),
        ("Vocês aceitam convênio?", "Fale conosco para confirmar se o seu convênio é aceito neste atendimento."),
        ("Quantas sessões vou precisar?", "Depende da avaliação inicial — depois da primeira sessão, damos uma estimativa realista.")]),
    "psychology": ("Perguntas frequentes", [
        ("Preciso de agendamento prévio?", "Sim, recomendamos sempre agendar com antecedência — fale conosco por telefone ou WhatsApp pra ver a disponibilidade."),
        ("As consultas são sigilosas?", "Sim, tudo que é compartilhado numa consulta é tratado com total sigilo profissional."),
        ("Vocês fazem consultas online?", "Fale conosco para confirmar se esse atendimento está disponível também por videochamada."),
        ("Como posso cancelar ou remarcar?", "Avise com antecedência por telefone ou WhatsApp e encontramos o melhor horário alternativo.")]),
    "food": ("Perguntas frequentes", [
        ("Vocês fazem entrega?", "Fale conosco para confirmar se entregamos na sua região e qual o prazo."),
        ("Têm opções vegetarianas ou sem glúten?", "Pergunte sobre o cardápio do dia — ajustamos sempre que possível às suas preferências."),
        ("Preciso reservar mesa?", "Recomendamos reservar, principalmente no fim de semana, para garantir seu lugar."),
        ("Quais formas de pagamento vocês aceitam?", "Fale conosco para confirmar os meios de pagamento disponíveis no local.")]),
    "cafe": ("Perguntas frequentes", [
        ("Vocês fazem entrega?", "Fale conosco para confirmar se entregamos na sua região e qual o prazo."),
        ("Têm opções vegetarianas ou sem glúten?", "Pergunte sobre as opções do dia — ajustamos sempre que possível às suas preferências."),
        ("Posso reservar lugar?", "Fale conosco para confirmar se aceitamos reservas."),
        ("Quais formas de pagamento vocês aceitam?", "Fale conosco para confirmar os meios de pagamento disponíveis no local.")]),
    "restaurant": ("Perguntas frequentes", [
        ("Preciso reservar mesa?", "Recomendamos reservar, principalmente no fim de semana, para garantir seu lugar."),
        ("Têm opções vegetarianas ou sem glúten?", "Pergunte sobre o cardápio do dia — ajustamos sempre que possível às suas preferências."),
        ("Vocês fazem entrega ou delivery?", "Fale conosco para confirmar as opções disponíveis."),
        ("Quais formas de pagamento vocês aceitam?", "Fale conosco para confirmar os meios de pagamento disponíveis no local.")]),
    "ecommerce": ("Perguntas frequentes", [
        ("Quanto tempo demora a entrega?", "O prazo varia conforme o destino — fale conosco ou confira no checkout a estimativa exata."),
        ("Posso trocar ou devolver um produto?", "Sim, fale conosco depois da compra e explicamos todo o processo de troca ou devolução."),
        ("Quais formas de pagamento vocês aceitam?", "Trabalhamos com Pix, cartão e boleto — confira no checkout todas as opções."),
        ("Vocês entregam em todo o Brasil?", "Fale conosco para confirmar se entregamos na sua região.")]),
    "services": ("Perguntas frequentes", [
        ("Como peço um orçamento?", "Fale conosco por telefone, email ou WhatsApp com os detalhes do que você precisa e respondemos o mais rápido possível."),
        ("Vocês atendem na minha região?", "Fale conosco com sua localização e confirmamos se conseguimos atender você."),
        ("Quanto tempo demora o serviço?", "Depende do trabalho — depois de avaliarmos o pedido, damos um prazo realista."),
        ("O orçamento tem algum custo?", "Fale conosco para conhecer nossas condições de orçamento.")]),
    "legal": ("Perguntas frequentes", [
        ("Como agendo uma consulta?", "Fale conosco por telefone, email ou WhatsApp e encontramos o melhor horário."),
        ("A primeira consulta é paga?", "Fale conosco para conhecer nossas condições de consulta inicial."),
        ("Meu caso é tratado com sigilo?", "Sim, toda informação compartilhada é tratada com total sigilo profissional."),
        ("Vocês fazem reuniões online?", "Sim, podemos nos reunir presencialmente ou por videochamada, conforme o que for melhor para você.")]),
    "sports": ("Perguntas frequentes", [
        ("Preciso ter experiência para começar?", "Não, adaptamos o plano ao seu nível, seja qual for o seu ponto de partida."),
        ("Como funciona a primeira sessão?", "Começamos com uma avaliação inicial para entender seus objetivos e definir o plano certo."),
        ("Posso treinar em qualquer horário?", "Fale conosco para ver os horários disponíveis e encontrarmos o que melhor se encaixa na sua rotina."),
        ("Preciso de equipamento próprio?", "Depende da modalidade — fale conosco e informamos tudo o que você precisa trazer.")]),
    "barber": ("Perguntas frequentes", [
        ("Preciso agendar?", "Recomendamos agendar com antecedência, mas fale conosco para ver a disponibilidade na hora."),
        ("Vocês fazem corte e barba no mesmo horário?", "Sim, você pode combinar os dois serviços — fale conosco para confirmar o tempo necessário."),
        ("Vocês atendem crianças?", "Fale conosco para confirmar se esse serviço está disponível."),
        ("Como posso cancelar ou remarcar?", "Avise com antecedência por telefone ou WhatsApp e encontramos um novo horário.")]),
    "construction": ("Perguntas frequentes", [
        ("Como peço um orçamento pra minha obra?", "Fale conosco por telefone, email ou WhatsApp com os detalhes do projeto e agendamos uma visita ao local."),
        ("Vocês fazem obras pequenas e grandes?", "Fale conosco com os detalhes do seu projeto e confirmamos se conseguimos ajudar."),
        ("Quanto tempo demora a obra?", "Depende do tamanho e da complexidade — depois da visita ao local, damos um prazo realista."),
        ("Vocês dão garantia no trabalho realizado?", "Fale conosco para conhecer as condições de garantia aplicáveis ao seu projeto.")]),
    "generic": ("Perguntas frequentes", [
        ("Como posso entrar em contato?", "Por telefone, email ou WhatsApp — escolha o que for mais conveniente para você."),
        ("Vocês atendem na minha região?", "Fale conosco com sua localização e confirmamos se conseguimos ajudar você."),
        ("Quanto tempo demora a resposta?", "Respondemos o mais rápido possível, normalmente no mesmo dia útil."),
        ("Como funciona o processo?", "Começamos entendendo o que você precisa e, a partir daí, propomos a melhor solução para você.")]),
}


def hero_copy(niche: str, name: str, market: str = "pt") -> tuple[str, str, str]:
    hero = HERO_BR if market == "br" else HERO
    title, sub, cta = hero.get(niche, hero["generic"])
    return title.format(name=name), sub.format(name=name), cta


# hero.title is the one inline-editor field allowed to keep the default
# template's own <span class="hl">word</span> highlight — the frontend
# captures it as innerHTML (not textContent, which would throw the tag
# away; see INLINE_EDITOR_TEMPLATE's collectEdits), so a saved edit arrives
# as real markup, never trusted as-is. Only this one exact shape is
# accepted; anything else collapses to plain escaped text (no highlight,
# same as if the client had deleted the span themselves while editing).
_HL_SPAN_RE = re.compile(r'^(.*?)<span class=[\'"]hl[\'"]>(.*?)</span>(.*)$', re.DOTALL)


def _hero_title_html(raw: str) -> str:
    # `raw` is a live DOM's innerHTML — the browser already HTML-escapes its
    # ordinary text nodes, so stripping any *other* tag (a paste, a
    # browser-inserted <br>/<div> on Enter...) is enough; re-escaping these
    # already-escaped text pieces would double-escape "&amp;" into
    # "&amp;amp;". Only the one <span> the regex matches, if any, is ever
    # rendered as a real tag.
    strip = lambda s: re.sub(r"<[^>]*>", "", s)
    m = _HL_SPAN_RE.match(raw)
    if not m:
        return strip(raw)
    before, word, after = m.groups()
    return f"{strip(before)}<span class='hl'>{strip(word)}</span>{strip(after)}"


def _template_photos(brief: dict, niche: str, specialty: str | None) -> list[str]:
    """Exactly 3 photo URLs, for the hero / "why us" / CTA band slots — the
    client's own uploaded photos first (agent/photos.py + POST
    /upload-photos), stock niche/specialty photos filling whatever's left.
    Never the same photo twice (see images.distinct_photos)."""
    own = [u for u in (brief.get("photo_urls") or []) if u][:3]
    if len(own) >= 3:
        return own[:3]
    return own + IMG.distinct_photos(niche, brief["name"], count=3 - len(own), specialty=specialty)


def _hero_art(pal: dict, niche: str) -> str:
    """A brand-colored SVG hero visual featuring an icon for the business niche."""
    p, pd, acc = pal["primary"], pal["primary_d"], pal["accent"]
    icon = NICHE_ICON.get(niche, NICHE_ICON["generic"])
    return (
        '<svg viewBox="0 0 520 440" xmlns="http://www.w3.org/2000/svg">'
        f'<defs><linearGradient id="hg" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{p}"/><stop offset="1" stop-color="{pd}"/>'
        "</linearGradient></defs>"
        '<rect x="80" y="34" width="360" height="360" rx="32" fill="url(#hg)"/>'
        '<circle cx="260" cy="180" r="108" fill="#ffffff" opacity=".12"/>'
        '<circle cx="260" cy="180" r="76" fill="#ffffff" opacity=".10"/>'
        f'<g transform="translate(188,108) scale(6)" fill="none" stroke="#ffffff" '
        f'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">{icon}</g>'
        '<g transform="translate(24,66)">'
        '<rect width="200" height="66" rx="16" fill="#ffffff" stroke="#edf0f4"/>'
        f'<circle cx="36" cy="33" r="17" fill="{acc}" opacity=".16"/>'
        f'<path d="M30 33l4 4 8-8" fill="none" stroke="{acc}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>'
        '<rect x="62" y="22" width="112" height="9" rx="4.5" fill="#1f2430"/>'
        '<rect x="62" y="39" width="82" height="8" rx="4" fill="#c7cdd6"/></g>'
        '<g transform="translate(296,326)">'
        '<rect width="200" height="66" rx="16" fill="#ffffff" stroke="#edf0f4"/>'
        f'<circle cx="36" cy="33" r="17" fill="{p}" opacity=".16"/>'
        f'<circle cx="36" cy="33" r="6" fill="{p}"/>'
        '<rect x="62" y="22" width="112" height="9" rx="4.5" fill="#1f2430"/>'
        '<rect x="62" y="39" width="72" height="8" rx="4" fill="#c7cdd6"/></g>'
        "</svg>"
    )


# ---- inline SVG icons (stroke = currentColor) ------------------------------
ICON = {
    "star": '<path d="M12 3l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 17.8 6.8 19.2l1-5.8L3.5 9.2l5.9-.9z"/>',
    "bolt": '<path d="M13 3L5 13h6l-1 8 8-10h-6z"/>',
    "shield": '<path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z"/>',
    "heart": '<path d="M12 20s-7-4.4-9.2-8.3C1.2 8.6 2.8 5.5 6 5.5c2 0 3.2 1.3 4 2.4.8-1.1 2-2.4 4-2.4 3.2 0 4.8 3.1 3.2 6.2C19 15.6 12 20 12 20z"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
    "mobile": '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 18h2"/>',
    "check": '<path d="M20 6L9 17l-5-5"/>',
    "phone": '<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3 19.5 19.5 0 0 1-6-6 19.8 19.8 0 0 1-3-8.6A2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.3 1.8.6 2.7a2 2 0 0 1-.5 2.1L8 11.5a16 16 0 0 0 6 6l1-1.2a2 2 0 0 1 2.1-.5c.9.3 1.8.5 2.7.6a2 2 0 0 1 1.7 2z"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
    "calendar": '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "smile": '<circle cx="12" cy="12" r="9"/><path d="M8 14s1.5 2 4 2 4-2 4-2"/><path d="M9 9h.5M14.5 9h.5"/>',
    "chat": '<path d="M21 15a2 2 0 0 1-2 2H8l-4 4V5a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2z"/>',
    "pin": '<path d="M12 22s-7-6.5-7-12a7 7 0 0 1 14 0c0 5.5-7 12-7 12z"/><circle cx="12" cy="10" r="2.5"/>',
    "spark": '<path d="M12 3v18M3 12h18M6 6l12 12M18 6L6 18"/>',
    "scissors": '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><line x1="20" y1="4" x2="8.12" y2="15.88"/><line x1="14.47" y1="14.48" x2="20" y2="20"/><line x1="8.12" y1="8.12" x2="12" y2="12"/>',
}


def _icon(name: str, size: int = 24) -> str:
    body = ICON.get(name, ICON["star"])
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
            f'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            f'stroke-linejoin="round">{body}</svg>')


WA_SVG = (
    '<svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor">'
    '<path d="M12 2a10 10 0 0 0-8.6 15L2 22l5.2-1.4A10 10 0 1 0 12 2zm0 2a8 8 0 1 1-4.1 '
    '14.9l-.3-.2-2.6.7.7-2.5-.2-.3A8 8 0 0 1 12 4zm4.4 9.5c-.2-.1-1.3-.6-1.5-.7s-.3-.1-.5.1'
    '-.6.7-.7.9-.3.1-.5 0a6.6 6.6 0 0 1-3.2-2.8c-.2-.4.2-.4.6-1.1.1-.2 0-.3 0-.5l-.7-1.6c'
    '-.2-.4-.4-.4-.5-.4h-.5a1 1 0 0 0-.7.3A2.9 2.9 0 0 0 6.5 11a5 5 0 0 0 1 2.6 11.4 11.4 0 '
    '0 0 4.4 3.9c2 .7 2 .5 2.4.5a2.4 2.4 0 0 0 1.6-1.1 2 2 0 0 0 .1-1.1c-.1-.1-.3-.2-.5-.3z"/></svg>'
)


# Lightweight inline WYSIWYG for the client reviewing their own preview: a
# floating "Editar" button reveals a pencil beside every text block tagged
# data-sw-key="<path>" at render time — see _head/_cards above. Two flavors:
# real per-client content (the client's own pages — "<page>.title" etc.,
# written straight into content[page]) and the static niche-template text
# (hero title/subtitle; the "Porquê nós"/FAQ/"Como funciona" headings —
# "whyus.title", "faq.title", "steps.title"; and each of their own repeating
# items — "whyus.items.<i>.title/body", "faq.items.<i>.q/a",
# "steps.items.<i>.title/body"; "contact.title"/".subtitle" too, when there's
# no real Contacto page), none of which have a per-client field of their
# own — saved into content["_overrides"] instead (see main.py's
# _apply_content_edit's fallback branch) and read back by key at render
# time. Buttons (the CTA link text) and the value-tiles band are
# deliberately left untagged — out of the editable set rather than
# offering a "save" for text that isn't meant to be user-editable.
# hero.title is the one field allowed real markup (a <span class="hl">
# word highlight) — see _hero_title_html. "Salvar" POSTs the edited texts
# to /save-edits, which
# merges them into the thread's content and rebuilds this very file — so
# the next publish (whenever payment completes) already carries the edits.
# Must be stripped before a page is published to WordPress (see wp.py's
# _page_content_from_file) — once the site is live, self-editing stops per
# the support-only business rule.
INLINE_EDITOR_TEMPLATE = """
<div id="sw-inline-editor">
<style>
.sw-edit-btn{position:fixed;bottom:5.4rem;right:1.2rem;z-index:9999;border:none;border-radius:999px;
padding:.75rem 1.2rem;font-weight:700;font-family:inherit;font-size:.88rem;
background:var(--accent);color:var(--accent-ink);box-shadow:0 10px 30px -10px rgba(0,0,0,.6);cursor:pointer;
opacity:.72;transition:opacity .15s ease,transform .15s ease;}
.sw-edit-btn:hover{opacity:1;transform:translateY(-2px);}
.sw-edit-btn:disabled{opacity:.4;cursor:default;}
.sw-pencil{position:fixed;z-index:9998;width:28px;height:28px;border-radius:50%;
border:1px solid var(--line);background:var(--bg2);color:var(--ink);font-size:13px;line-height:1;
cursor:pointer;display:flex;align-items:center;justify-content:center;
box-shadow:0 4px 12px -4px rgba(0,0,0,.6);}
.sw-pencil:hover{background:var(--accent);color:var(--accent-ink);border-color:var(--accent);}
[data-sw-editing="true"]{outline:2px dashed var(--accent);outline-offset:3px;border-radius:4px;}
.sw-toast{position:fixed;bottom:9.2rem;right:1.2rem;z-index:9999;background:var(--bg2);color:var(--ink);
border:1px solid var(--line);border-radius:10px;padding:.6rem 1rem;font-size:.85rem;
box-shadow:0 10px 30px -10px rgba(0,0,0,.6);opacity:0;transition:opacity .2s ease;pointer-events:none;}
.sw-toast.show{opacity:1;}
</style>
<button id="sw-edit-toggle" class="sw-edit-btn" type="button">\u270f\ufe0f Editar</button>
<span id="sw-toast" class="sw-toast"></span>
<script>
(function(){
  var THREAD_ID = "__SW_THREAD_ID__";
  var API_BASE = "__SW_API_BASE__";
  var SELECTOR = '[data-sw-key]';
  var btn = document.getElementById('sw-edit-toggle');
  var toast = document.getElementById('sw-toast');
  var pencils = [];
  var editing = false;
  var saving = false;

  function showToast(msg){
    toast.textContent = msg;
    toast.classList.add('show');
    setTimeout(function(){ toast.classList.remove('show'); }, 2500);
  }

  function clearPencils(){
    pencils.forEach(function(p){ p.remove(); });
    pencils = [];
  }

  function makePencil(el){
    var p = document.createElement('button');
    p.type = 'button';
    p.className = 'sw-pencil';
    p.textContent = '\u270f\ufe0f';
    p.setAttribute('aria-label', 'Editar este texto');
    p._target = el;
    p.addEventListener('click', function(ev){
      ev.stopPropagation();
      el.setAttribute('contenteditable', 'true');
      el.setAttribute('data-sw-editing', 'true');
      el.focus();
      var range = document.createRange();
      range.selectNodeContents(el);
      range.collapse(false);
      var sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
    });
    document.body.appendChild(p);
    return p;
  }

  function placePencils(){
    pencils.forEach(function(p){
      var r = p._target.getBoundingClientRect();
      if (r.width === 0 && r.height === 0) { p.style.display = 'none'; return; }
      p.style.display = 'flex';
      p.style.top = Math.max(4, r.top - 2) + 'px';
      p.style.left = (r.right + 6) + 'px';
    });
  }

  // While editing, a click landing on an editable <a> (the CTA buttons are
  // tagged too) must not navigate away mid-edit.
  function guardLinks(ev){
    if (ev.target.closest('[data-sw-editing="true"]')) ev.preventDefault();
  }

  function enterEdit(){
    editing = true;
    btn.textContent = '\U0001f4be Salvar';
    document.querySelectorAll(SELECTOR).forEach(function(el){
      if (el.closest('#sw-inline-editor')) return;
      if (!el.textContent.trim()) return;
      pencils.push(makePencil(el));
    });
    placePencils();
    window.addEventListener('scroll', placePencils, true);
    window.addEventListener('resize', placePencils);
    document.addEventListener('click', guardLinks, true);
  }

  // hero.title is the one field allowed to keep a <span class="hl"> word
  // highlight (the curated default's own markup) — textContent would throw
  // it away, so that one key is captured as innerHTML instead (preserved
  // as long as the client doesn't retype over the highlighted word itself).
  // Saved verbatim, then sanitized/rebuilt on every render (see this same
  // file's _hero_title_html) — never trusted as raw HTML as-is. Every
  // other field stays plain textContent.
  function collectEdits(){
    var edits = {};
    document.querySelectorAll(SELECTOR).forEach(function(el){
      var key = el.getAttribute('data-sw-key');
      edits[key] = key === 'hero.title' ? el.innerHTML.trim() : el.textContent.trim();
    });
    return edits;
  }

  function exitEdit(){
    editing = false;
    document.querySelectorAll('[data-sw-editing="true"]').forEach(function(el){
      el.removeAttribute('contenteditable');
      el.removeAttribute('data-sw-editing');
    });
    clearPencils();
    window.removeEventListener('scroll', placePencils, true);
    window.removeEventListener('resize', placePencils);
    document.removeEventListener('click', guardLinks, true);
  }

  function save(){
    if (!THREAD_ID || saving) return;
    saving = true;
    btn.disabled = true;
    btn.textContent = 'A guardar...';
    var edits = collectEdits();
    exitEdit();
    fetch(API_BASE + '/save-edits', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({thread_id: THREAD_ID, edits: edits}),
    }).then(function(res){
      if (!res.ok) throw new Error('bad status');
      showToast('Guardado! Isto já vai para o site final.');
    }).catch(function(){
      showToast('Não consegui guardar agora. Tenta de novo.');
    }).finally(function(){
      saving = false;
      btn.disabled = false;
      btn.textContent = '\u270f\ufe0f Editar';
    });
  }

  btn.addEventListener('click', function(){
    if (editing) { save(); } else { enterEdit(); }
  });
})();
</script>
</div>
"""


def inline_editor_html(thread_id: str, api_base: str) -> str:
    return (
        INLINE_EDITOR_TEMPLATE
        .replace("__SW_THREAD_ID__", thread_id)
        .replace("__SW_API_BASE__", api_base)
    )


FEATURES = [
    ("search", "Pronto para o Google", "Otimizado para aparecer nas pesquisas."),
    ("mobile", "Perfeito no telemóvel", "Impecável em qualquer ecrã."),
    ("bolt", "Rápido", "Carrega num instante, sem esperas."),
    ("shield", "Seguro (SSL)", "Ligação encriptada e de confiança."),
    ("star", "Design exclusivo", "Um visual à medida da marca."),
    ("heart", "Suporte humano", "Fala com pessoas, não com robôs."),
]
STATS = [
    ("100%", "Design à sua medida"),
    ("SEO", "Preparado para o Google"),
    ("Mobile", "Perfeito em qualquer ecrã"),
    ("SSL", "Ligação segura"),
]
SERVICE_ICONS = ["star", "bolt", "shield", "heart", "search", "mobile"]


BIG_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{font-family:'Plus Jakarta Sans',system-ui,Segoe UI,Roboto,sans-serif;color:var(--ink);background:var(--bg);line-height:1.65;-webkit-font-smoothing:antialiased}
h1,h2,h3,h4,.brand{font-family:'Outfit','Plus Jakarta Sans',sans-serif;line-height:1.14;letter-spacing:-.02em;color:var(--heading)}
a{color:inherit;text-decoration:none}
img{max-width:100%}
.wrap{max-width:72rem;margin:0 auto;padding:0 1.5rem}
.hl{color:var(--accent)}
.eyebrow{display:inline-flex;align-items:center;gap:.5rem;font-size:.75rem;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:var(--accent);background:var(--accent-soft);border:1px solid var(--accent-line);padding:.42rem .9rem;border-radius:999px;margin-bottom:1.2rem}
.eyebrow::before{content:"";width:.45rem;height:.45rem;border-radius:50%;background:var(--accent)}
.btn{display:inline-flex;align-items:center;gap:.5rem;font-weight:600;font-size:.98rem;padding:.9rem 1.6rem;border-radius:999px;white-space:nowrap;transition:transform .15s ease,box-shadow .15s ease,background .15s ease;cursor:pointer;border:0}
.btn-primary{background:var(--accent);color:var(--accent-ink);box-shadow:0 14px 34px -12px var(--accent)}
.btn-primary:hover{transform:translateY(-2px)}
.btn-ghost{background:var(--ghost-bg);color:var(--heading);border:1px solid var(--ghost-bd)}
.btn-ghost:hover{background:var(--ghost-bg-h)}

header{position:sticky;top:0;z-index:30;backdrop-filter:blur(12px);background:var(--bg-blur);border-bottom:1px solid var(--line)}
.nav{display:flex;align-items:center;justify-content:space-between;min-height:4.6rem;gap:.8rem}
.brand{font-weight:800;font-size:1.25rem;color:var(--heading);display:flex;align-items:center;gap:.55rem}
.brand .mark{background:linear-gradient(135deg,var(--accent),var(--accent-d));color:var(--accent-ink);border-radius:12px;width:2.3rem;height:2.3rem;display:inline-flex;align-items:center;justify-content:center;box-shadow:0 8px 20px -8px var(--accent)}
.nav-links{display:flex;gap:1.7rem;align-items:center}
.nav-links a{font-size:.94rem;font-weight:500;color:var(--muted)}
.nav-links a:hover{color:var(--heading)}
@media(max-width:860px){.nav-links a:not(.btn){display:none}.nav .btn{padding:.65rem 1.1rem;font-size:.86rem}}
@media(max-width:400px){.brand{font-size:1.05rem}.brand .mark{width:2rem;height:2rem}.nav .btn{padding:.55rem .9rem;font-size:.78rem}}

.hero{position:relative;overflow:hidden;background:var(--bg)}
.hero::before{content:"";position:absolute;inset:0;background:radial-gradient(48rem 26rem at 80% -10%,var(--accent-glow),transparent 60%);pointer-events:none}
.hero .wrap{position:relative;padding:5.5rem 1.5rem 5rem}
.hero-grid{display:grid;grid-template-columns:1.05fr .95fr;gap:3.5rem;align-items:center}
.hero-text{max-width:36rem}
.hero h1{font-size:clamp(2.3rem,5vw,3.6rem);font-weight:800;margin:0 0 1.1rem}
.hero .lead{font-size:1.15rem;color:var(--muted);margin:0 0 2rem;max-width:34rem}
.hero-cta{display:flex;gap:.9rem;flex-wrap:wrap}
.hero-art img{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:22px;border:1px solid var(--img-bd);box-shadow:0 44px 80px -30px rgba(0,0,0,.45)}
.trust{margin-top:2rem;display:flex;gap:1.5rem;flex-wrap:wrap;font-size:.9rem;color:var(--muted)}
.trust span{display:flex;align-items:center;gap:.45rem}
.trust svg{color:var(--accent)}
@media(max-width:860px){.hero-grid{grid-template-columns:1fr;text-align:center}.hero-text{max-width:none;margin:0 auto}.hero-cta,.trust{justify-content:center}.hero-art{display:none}}

.vband{background:var(--bg2);border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.vband .grid{display:grid;grid-template-columns:repeat(4,1fr);gap:1.6rem;padding:2.3rem 0}
.vtile{display:flex;gap:.85rem;align-items:center}
.vtile .ic{flex:none;width:2.7rem;height:2.7rem;border-radius:12px;display:flex;align-items:center;justify-content:center;background:var(--accent-soft);color:var(--accent);border:1px solid var(--accent-line)}
.vtile b{display:block;color:var(--heading);font-size:.98rem;font-family:'Outfit';font-weight:700}
.vtile span{font-size:.83rem;color:var(--muted)}
@media(max-width:860px){.vband .grid{grid-template-columns:repeat(2,1fr)}}

section.block{padding:5.5rem 0;position:relative}
section.soft{background:var(--bg2)}
.head{text-align:center;max-width:44rem;margin:0 auto 3rem}
.head h2{font-size:clamp(1.9rem,3.6vw,2.6rem);font-weight:800;margin-bottom:.7rem}
.head p{color:var(--muted);font-size:1.06rem}

.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(16rem,1fr));gap:1.4rem}
.card{position:relative;overflow:hidden;background:var(--bg2);border:1px solid var(--line);border-radius:18px;padding:1.9rem;transition:transform .18s ease,border-color .18s ease,background .18s ease}
.card::before{content:"";position:absolute;left:0;right:0;top:0;height:3px;background:linear-gradient(90deg,var(--accent),var(--accent-d));opacity:0;transition:opacity .18s ease}
.card:hover{transform:translateY(-5px);border-color:var(--accent-line);background:var(--bg3)}
.card:hover::before{opacity:1}
section.soft .card{background:var(--bg3)}
.card .num{font-family:'Outfit';font-weight:700;color:var(--accent);font-size:.85rem;letter-spacing:.12em}
.card .ic{width:3rem;height:3rem;border-radius:13px;display:flex;align-items:center;justify-content:center;background:var(--accent-soft);color:var(--accent);border:1px solid var(--accent-line);margin:.9rem 0 1.1rem}
.card h3{font-size:1.18rem;margin-bottom:.5rem}
.card p{color:var(--muted);font-size:.97rem}

.feat{display:grid;grid-template-columns:repeat(auto-fit,minmax(17rem,1fr));gap:1.9rem}
.feat .item{display:flex;gap:1rem;align-items:flex-start}
.feat .ic{flex:none;width:2.8rem;height:2.8rem;border-radius:12px;display:flex;align-items:center;justify-content:center;background:var(--accent-soft);color:var(--accent);border:1px solid var(--accent-line)}
.feat h3{font-size:1.08rem;margin-bottom:.25rem}
.feat p{color:var(--muted);font-size:.95rem}
.feat-col{grid-template-columns:1fr;gap:1.4rem}

/* Image-beside-text layout — same visual language as the hero/CTA band
   (see .hero-grid/.hero-art, .cta-grid/.cta-art), reused by the "why us"
   section so its photo slot isn't a one-off. */
.imgtext{display:grid;grid-template-columns:.95fr 1.05fr;gap:3.5rem;align-items:center}
.imgtext-art img{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:20px;border:1px solid var(--img-bd);box-shadow:0 30px 64px -26px rgba(0,0,0,.4)}
@media(max-width:860px){.imgtext{grid-template-columns:1fr}.imgtext-art{order:-1}}

.steps{display:grid;grid-template-columns:repeat(4,1fr);gap:1.4rem}
.step{background:var(--bg3);border:1px solid var(--line);border-radius:16px;padding:1.7rem}
.step .n{width:2.5rem;height:2.5rem;border-radius:50%;background:var(--accent);color:var(--accent-ink);font-family:'Outfit';font-weight:700;display:flex;align-items:center;justify-content:center;margin-bottom:1rem}
.step h3{font-size:1.05rem;margin-bottom:.3rem}
.step p{color:var(--muted);font-size:.92rem}
@media(max-width:860px){.steps{grid-template-columns:1fr 1fr}}
@media(max-width:520px){.steps{grid-template-columns:1fr}}

.about{max-width:58rem;margin:0 auto}
.about .cards{text-align:left}

.faq{max-width:46rem;margin:0 auto;display:flex;flex-direction:column;gap:.9rem}
.faq details{background:var(--bg3);border:1px solid var(--line);border-radius:14px;padding:1.2rem 1.4rem;transition:border-color .15s ease}
section:not(.soft) .faq details{background:var(--bg2)}
.faq details[open]{border-color:var(--accent-line)}
.faq summary{cursor:pointer;list-style:none;font-weight:700;color:var(--heading);font-size:1.02rem;display:flex;justify-content:space-between;align-items:center;gap:1rem}
.faq summary::-webkit-details-marker{display:none}
.faq summary::after{content:"+";flex:none;font-size:1.3rem;font-weight:400;color:var(--accent);transition:transform .2s ease}
.faq details[open] summary::after{transform:rotate(45deg)}
.faq .ans{color:var(--muted);font-size:.96rem;margin-top:.8rem;line-height:1.6}

.ctaband{position:relative;overflow:hidden;background:linear-gradient(135deg,var(--accent),var(--accent-d))}
.ctaband .wrap{padding:4.8rem 1.5rem}
.cta-grid{display:grid;grid-template-columns:.9fr 1.1fr;gap:3rem;align-items:center}
.cta-art img{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:20px;box-shadow:0 20px 50px rgba(0,0,0,.25);border:1px solid rgba(255,255,255,.25)}
.cta-text{text-align:left}
.cta-text h2{color:var(--accent-ink);font-size:clamp(1.9rem,3.2vw,2.4rem);margin-bottom:1rem;max-width:18ch}
.cta-text p{color:var(--accent-ink);opacity:.88;font-size:1.05rem;margin-bottom:1.8rem;max-width:36ch}
.ctaband .btn{background:var(--accent-ink);color:var(--accent)}
@media(max-width:820px){.cta-grid{grid-template-columns:1fr;text-align:center}.cta-text{text-align:center}.cta-text h2,.cta-text p{max-width:none;margin-inline:auto}}

.contact-actions{display:flex;gap:1rem;justify-content:center;flex-wrap:wrap}
.cbtn{display:inline-flex;align-items:center;gap:.6rem;font-weight:600;padding:.95rem 1.7rem;border-radius:999px;border:1px solid var(--line);background:var(--bg3);color:var(--heading);transition:transform .15s ease,border-color .15s ease}
.cbtn:hover{transform:translateY(-2px);border-color:var(--accent-line)}
.cbtn.wa-btn{background:#25d366;color:#fff;border:0}
.cbtn.ghost{color:var(--accent);border-color:var(--accent-line)}

footer{background:#0b1020;border-top:1px solid rgba(255,255,255,.09);color:#9db0cc;padding:3.5rem 0 2rem}
footer .top{display:flex;justify-content:space-between;flex-wrap:wrap;gap:2rem;margin-bottom:2.2rem}
footer .brand{color:#fff}
footer .cols{display:flex;gap:3.5rem;flex-wrap:wrap}
footer a{display:block;color:#9db0cc;font-size:.92rem;margin:.4rem 0}
footer a:hover{color:#fff}
footer .fine{border-top:1px solid rgba(255,255,255,.09);padding-top:1.5rem;font-size:.82rem;color:#5d6b85;text-align:center}
footer .fcol h4{color:#fff;font-size:.95rem;margin-bottom:.7rem}
footer .fcol a{display:flex;align-items:center;gap:.5rem}
.badge{color:var(--accent)}
.wa{position:fixed;right:1.2rem;bottom:1.2rem;z-index:50;display:inline-flex;align-items:center;gap:.5rem;background:#25d366;color:#fff;font-weight:600;padding:.85rem 1.2rem;border-radius:999px;box-shadow:0 16px 34px -10px rgba(37,211,102,.7);transition:transform .15s ease}
.wa:hover{transform:translateY(-2px)}
"""


def _cards(sections: list[dict], niche: str = "generic", key_prefix: str = "") -> str:
    out = []
    icon = _niche_svg(niche, 22, "#fff")
    for i, s in enumerate(sections):
        h_key = f' data-sw-key="{html.escape(key_prefix)}.sections.{i}.heading"' if key_prefix else ""
        b_key = f' data-sw-key="{html.escape(key_prefix)}.sections.{i}.body"' if key_prefix else ""
        out.append(
            f'<div class="card"><div class="num">{i + 1:02d}</div>'
            f'<div class="ic">{icon}</div>'
            f'<h3{h_key}>{html.escape(s["heading"])}</h3><p{b_key}>{html.escape(s["body"])}</p></div>'
        )
    return '<div class="cards">' + "".join(out) + "</div>"


# Two surface themes. The accent (client colour) is layered on top of either.
THEMES = {
    "dark": {
        "bg": "#0b1020", "bg2": "#121a2e", "bg3": "#172138",
        "blur": "rgba(11,16,32,.72)", "line": "rgba(255,255,255,.09)",
        "ink": "#e9eef8", "muted": "#9db0cc", "heading": "#ffffff",
        "ghost_bg": "rgba(255,255,255,.06)", "ghost_bgh": "rgba(255,255,255,.12)",
        "ghost_bd": "rgba(255,255,255,.18)", "img_bd": "rgba(255,255,255,.12)",
    },
    "light": {
        "bg": "#ffffff", "bg2": "#f5f7fb", "bg3": "#eef2f8",
        "blur": "rgba(255,255,255,.8)", "line": "rgba(15,23,38,.1)",
        "ink": "#39465a", "muted": "#5b6b84", "heading": "#0f1726",
        "ghost_bg": "#eef2f8", "ghost_bgh": "#e3e9f2",
        "ghost_bd": "rgba(15,23,38,.12)", "img_bd": "rgba(15,23,38,.08)",
    },
}

_LIGHT_WORDS = {"claro", "clara", "claros", "pastel", "pastéis", "pasteis", "creme",
                "bege", "beige", "marfim", "areia", "lavanda", "menta", "pêssego",
                "pessego", "céu", "ceu", "light", "suave"}
_DARK_WORDS = {"preto", "preta", "negro", "black", "escuro", "escura", "navy",
               "grafite", "carvão", "carvao", "chumbo", "dark", "petróleo",
               "petroleo", "noite"}

# When the client's colors don't clearly signal light or dark (no explicit
# word, no hex given), fall back to what suits the niche: clean/white for
# health & fitness (trust, clarity), dark/premium for a barbershop and
# everything else (matches senneweb.online's own look).
NICHE_DEFAULT_THEME = {
    "health": "light",
    "dentist": "light",
    "physio": "light",
    "psychology": "light",
    "sports": "light",
    "barber": "dark",
    "food": "dark",
    "cafe": "dark",
    "restaurant": "dark",
    "ecommerce": "dark",
    "legal": "dark",
    "services": "dark",
    "construction": "dark",
    "generic": "dark",
}


def _pick_theme(colors: list[str], niche: str = "generic") -> str:
    """The client's explicit color choice wins when it clearly signals light
    or dark (by name, or a visibly light/dark hex); otherwise fall back to
    what suits the niche — see NICHE_DEFAULT_THEME."""
    named = [c for c in colors if not _HEX_RE.match(c.strip())]
    text = " ".join(_norm(c) for c in named)
    if any(w in text for w in _DARK_WORDS):
        return "dark"
    if any(w in text for w in _LIGHT_WORDS):
        return "light"
    hexes = [h for c in colors if (h := _to_hex(c)) and h.lower() != "#ffffff"]
    if hexes:
        r, g, b = _rgb(hexes[0])
        luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
        if luminance > 0.75:
            return "light"
        if luminance < 0.25:
            return "dark"
        # A mid-tone color (most real picks: blue, green, red, purple...) is
        # genuinely ambiguous on its own — let the niche break the tie
        # instead of mechanically forcing "dark" for every non-pastel color.
    return NICHE_DEFAULT_THEME.get(niche, "dark")


def render_html(
    brief: dict, kit: dict, content: dict, market: str = "pt",
    thread_id: str = "", api_base: str = "", published: bool = False,
) -> str:
    """`published=True` is for the client's OWN live site (uploaded as its
    index.html by hostinger.publish_site_to_hosting after payment) — it needs
    a real <title>/meta description/Open Graph/JSON-LD for Google, and must
    never say "pré-visualização" anywhere a visitor or a search engine can
    see it. `published=False` (default) keeps the existing preview-branded
    output (shown before the client approves/pays) unchanged."""
    esc = html.escape
    is_br = market == "br"
    pal = _palette(brief["colors"])
    name = esc(brief["name"])
    phone = (brief.get("phone") or "").strip()
    email = (brief.get("email") or "").strip()
    phone_digits = re.sub(r"\D", "", phone)
    wants_wa = bool(brief.get("wants_whatsapp")) and bool(phone_digits)
    niche = kit.get("niche", "generic")
    logo_url = (brief.get("logo_url") or "").strip()
    # The client's own uploaded logo, when there is one (see agent/logo.py +
    # POST /upload-logo); otherwise the auto-generated niche mark, same as always.
    logo_mark = (
        f'<img src="{esc(logo_url)}" alt="" '
        'style="width:100%;height:100%;object-fit:contain;border-radius:10px">'
        if logo_url else _niche_svg(niche, 19, "#fff")
    )
    # 3 photos for the whole template (hero / "why us" / CTA band), never the
    # same photo twice: the client's own uploaded photos first (see
    # agent/photos.py + POST /upload-photos), stock niche photos filling
    # whatever slots are left — see _template_photos below.
    hero_img, mid_img, cta_img = _template_photos(brief, niche, kit.get("specialty"))

    # Inline-editor overrides for text that has no per-client `content` page
    # behind it (hero copy, and the static niche-template section headers
    # below) — see main.py's _apply_content_edit: any data-sw-key whose
    # "page" prefix ("hero", "whyus", "faq", "steps", ...) isn't one of this
    # client's actual pages falls through into content["_overrides"][key],
    # and we read it back here, defaulting to the curated template text
    # until the client actually edits it. `_overrides` itself is never a
    # real page — excluded from `pages` below so nav/hero/last-CTA logic
    # (which assumes every item is a page with title/sections/cta) never
    # trips over it.
    overrides = content.get("_overrides") or {}

    # hero.title/subtitle are special: the curated default is itself
    # developer-authored HTML (the title always wraps one word in
    # <span class='hl'>, and both already carry `name` pre-escaped once via
    # the `name` variable above) — inserted as-is, same as it always was.
    # A saved override, by contrast, is a client's plain typed text with no
    # HTML meaning, so (and only then) it gets escaped here.
    h_title_d, h_sub_d, h_cta = hero_copy(niche, name, market)
    _ht_ov, _hs_ov = overrides.get("hero.title"), overrides.get("hero.subtitle")
    h_title = _hero_title_html(_ht_ov) if _ht_ov else h_title_d
    h_sub = esc(_hs_ov) if _hs_ov else h_sub_d

    pages = [(n, p) for n, p in content.items() if n != "_overrides"]
    contact = _find(content, "contac", "contato")
    services = _find(content, "servic") or (pages[1] if len(pages) > 1 else None)
    about = _find(content, "sobre", "quem", "hist")
    services_anchor = _slug(services[0]) if services else _slug(pages[-1][0])

    # nav
    nav_links = "".join(f'<a href="#{_slug(n)}">{esc(n)}</a>' for n, _ in pages)
    last_cta = esc(pages[-1][1]["cta"])
    # No data-sw-key on the CTA text: it renders as the nav/CTA-band
    # *buttons* below, and buttons must stay out of the inline editor even
    # though this field is itself content-backed.

    def _head(eyebrow_text, title, sub="", key_prefix=""):
        t_key = f' data-sw-key="{esc(key_prefix)}.title"' if key_prefix else ""
        s_key = f' data-sw-key="{esc(key_prefix)}.subtitle"' if key_prefix else ""
        sub_html = f"<p{s_key}>{esc(sub)}</p>" if sub else ""
        return f'<div class="head"><span class="eyebrow">{esc(eyebrow_text)}</span><h2{t_key}>{title}</h2>{sub_html}</div>'

    # value band (niche-generic, true, no invented facts)
    vtiles_src = VALUE_TILES_BR if is_br else VALUE_TILES
    value_tiles = "".join(
        f'<div class="vtile"><div class="ic">{_icon(ic, 20)}</div>'
        f'<div><b>{t}</b><span>{s}</span></div></div>'
        for ic, t, s in vtiles_src.get(niche, vtiles_src["generic"])
    )

    # services / treatments (from the generated content)
    services_sec = ""
    if services:
        sn, sp = services
        services_sec = (
            f'<section id="{_slug(sn)}" class="block"><div class="wrap">'
            f'{_head(sn, esc(sp["title"]), sp.get("subtitle", ""), key_prefix=sn)}'
            f'{_cards(sp.get("sections", []), niche, key_prefix=sn)}</div></section>'
        )

    # why-us feature list (niche-generic, true, no invented facts) — paired
    # with the template's 2nd photo in the same image-beside-text layout as
    # the hero and CTA band, replacing what used to be a separate gallery.
    why_title_d, why_items = (WHY_US_BR if is_br else WHY_US).get(niche, (WHY_US_BR if is_br else WHY_US)["generic"])
    why_title = esc(overrides.get("whyus.title") or why_title_d)
    why_feat = "".join(
        f'<div class="item"><div class="ic">{_icon(ic, 22)}</div>'
        f'<div><h3 data-sw-key="whyus.items.{i}.title">{esc(overrides.get(f"whyus.items.{i}.title") or t)}</h3>'
        f'<p data-sw-key="whyus.items.{i}.body">{esc(overrides.get(f"whyus.items.{i}.body") or d)}</p></div></div>'
        for i, (ic, t, d) in enumerate(why_items)
    )
    whyus_sec = (
        f'<section class="block"><div class="wrap imgtext">'
        f'<div class="imgtext-art"><img src="{mid_img}" alt="{esc(brief["business_type"])}" loading="lazy"></div>'
        f'<div class="imgtext-text">'
        f'{_head("Por que nós" if is_br else "Porquê nós", why_title, key_prefix="whyus")}'
        f'<div class="feat feat-col">{why_feat}</div>'
        f'</div></div></section>'
    )

    # about — ALL generated sections as cards (content.py already writes 2-3
    # for this page), not just the first paragraph, so it reads like a real
    # section instead of one lonely sentence. Still no invented facts.
    about_sec = ""
    if about:
        an, ap = about
        about_sec = (
            f'<section id="{_slug(an)}" class="block soft"><div class="wrap">'
            f'{_head(an, esc(ap["title"]), ap.get("subtitle", ""), key_prefix=an)}'
            f'<div class="about">{_cards(ap.get("sections", []), niche, key_prefix=an)}</div></div></section>'
        )

    # FAQ (niche-generic, no invented facts — see FAQS/FAQS_BR above)
    faq_title_d, faq_items = (FAQS_BR if is_br else FAQS).get(niche, (FAQS_BR if is_br else FAQS)["generic"])
    faq_title = esc(overrides.get("faq.title") or faq_title_d)
    faq_html = "".join(
        f'<details><summary data-sw-key="faq.items.{i}.q">{esc(overrides.get(f"faq.items.{i}.q") or q)}</summary>'
        f'<div class="ans" data-sw-key="faq.items.{i}.a">{esc(overrides.get(f"faq.items.{i}.a") or a)}</div></details>'
        for i, (q, a) in enumerate(faq_items)
    )
    faq_sec = (
        f'<section class="block"><div class="wrap">'
        f'{_head("Dúvidas", faq_title, key_prefix="faq")}<div class="faq">{faq_html}</div></div></section>'
    )

    # process steps (niche-generic)
    steps_src = STEPS_BR if is_br else STEPS
    steps_title_d, steps_list = steps_src.get(niche, steps_src["generic"])
    steps_title = esc(overrides.get("steps.title") or steps_title_d)
    steps_html = "".join(
        f'<div class="step"><div class="n">{i + 1}</div>'
        f'<h3 data-sw-key="steps.items.{i}.title">{esc(overrides.get(f"steps.items.{i}.title") or t)}</h3>'
        f'<p data-sw-key="steps.items.{i}.body">{esc(overrides.get(f"steps.items.{i}.body") or d)}</p></div>'
        for i, (t, d) in enumerate(steps_list)
    )
    steps_sec = (
        f'<section class="block soft"><div class="wrap">'
        f'{_head("Como funciona", steps_title, key_prefix="steps")}<div class="steps">{steps_html}</div></div></section>'
    )

    # hero trust chips = the client's real services (true, on-topic) — not our
    # website-selling claims. Hidden when no services were given.
    chips = (brief.get("services") or [])[:3]
    trust_row = (
        '<div class="trust">'
        + "".join(f'<span>{_icon("check", 16)} {esc(c[:1].upper() + c[1:])}</span>' for c in chips)
        + "</div>"
        if chips else ""
    )

    # contact — same content-backed title/subtitle as services/about when the
    # client actually has a contact page, so it gets the same editable
    # data-sw-key treatment via _head(); otherwise the hardcoded fallback
    # strings go through the "contact" override namespace like hero/faq/etc.
    if contact:
        cn, cp = contact
        c_title, c_sub = cp["title"], cp.get("subtitle", "")
        contact_key_prefix = cn
    else:
        cn = "Contato" if is_br else "Contacto"
        c_title = overrides.get("contact.title") or ("Fale conosco" if is_br else "Fale connosco")
        c_sub = overrides.get("contact.subtitle") or (
            "Estamos aqui pra ajudar." if is_br else "Estamos aqui para ajudar."
        )
        contact_key_prefix = "contact"
    # Contact actions only (no form) — WhatsApp / call / email, whichever exist.
    actions = ""
    if wants_wa and phone_digits:
        actions += (
            f'<a class="cbtn wa-btn" href="https://wa.me/{phone_digits}" '
            f'target="_blank" rel="noopener">{WA_SVG} {"Falar no WhatsApp"}</a>'
        )
    if phone_digits:
        contact_label = "Ligar" if is_br else "Contactar"
        actions += f'<a class="cbtn" href="tel:{esc(phone_digits)}">{_icon("phone", 20)} {contact_label}</a>'
    if email:
        actions += f'<a class="cbtn ghost" href="mailto:{esc(email)}">{_icon("mail", 20)} Email</a>'
    contact_block = (
        f'<section id="{_slug(cn)}" class="block soft"><div class="wrap">'
        f'{_head(cn, esc(c_title), c_sub, key_prefix=contact_key_prefix)}'
        f'<div class="contact-actions">{actions}</div>'
        f'</div></section>'
    )

    # footer contacts (only what the client provided)
    fc = []
    if phone:
        fc.append(f'<a href="tel:{esc(phone_digits)}">{_icon("phone", 16)} {esc(phone)}</a>')
    if email:
        fc.append(f'<a href="mailto:{esc(email)}">{_icon("mail", 16)} {esc(email)}</a>')
    footer_contacts = "".join(fc) or (
        '<span style="color:#5d6b85">Contatos a definir</span>' if is_br
        else '<span style="color:#5d6b85">Contactos a definir</span>'
    )

    # floating WhatsApp button (only if the client asked for one and gave a number)
    wa_button = (
        f'<a class="wa" href="https://wa.me/{phone_digits}" target="_blank" rel="noopener">{WA_SVG} WhatsApp</a>'
        if wants_wa and phone_digits else ""
    )

    accent = pal["primary"]
    r, g, b = _rgb(accent)
    t = THEMES[_pick_theme(brief["colors"], niche)]
    css = (
        f":root{{--bg:{t['bg']};--bg2:{t['bg2']};--bg3:{t['bg3']};"
        f"--bg-blur:{t['blur']};--line:{t['line']};--ink:{t['ink']};--muted:{t['muted']};"
        f"--heading:{t['heading']};--ghost-bg:{t['ghost_bg']};--ghost-bg-h:{t['ghost_bgh']};"
        f"--ghost-bd:{t['ghost_bd']};--img-bd:{t['img_bd']};"
        # --accent-d is the brand mark + CTA band gradient's 2nd stop: the
        # client's chosen secondary color when they gave one, else a curated
        # contrasting pop color (see _pick_accent) — never a flat darkened
        # primary, so a 2-color brand actually shows up in the design.
        f"--accent:{accent};--accent-d:{pal['accent']};--accent-ink:{_readable(accent)};"
        f"--accent-soft:rgba({r},{g},{b},.14);--accent-line:rgba({r},{g},{b},.32);"
        f"--accent-glow:rgba({r},{g},{b},.22);}}"
        + BIG_CSS
    )

    cta_band_src = CTA_BAND_BR if is_br else CTA_BAND
    cta_title, cta_para = cta_band_src.get(niche, cta_band_src["generic"])
    saber_mais = "Saiba mais" if is_br else "Saber mais"
    contato_heading = "Contato" if is_br else "Contacto"

    # --- SEO (published sites only — see the docstring) -------------------
    business_label = esc(brief.get("business_type") or kit.get("name") or "")
    site_url = f"https://{brief['domain']}/" if published and brief.get("domain") else ""
    page_title = f"{name} — {business_label}" if business_label else name
    # Meta description: the hero subtitle already reads like ad copy and
    # names the business — good enough on its own; truncate to Google's
    # effective limit rather than risk it being cut off mid-sentence.
    meta_desc = re.sub(r"\s+", " ", h_sub).strip()
    if len(meta_desc) > 155:
        meta_desc = meta_desc[:152].rsplit(" ", 1)[0] + "…"
    seo_head = ""
    footer_fine = f"{name} · pré-visualização gerada por <span class=\"badge\">senneweb-ai</span> · modelo {esc(kit['name'])}"
    if published:
        contact_points = []
        if phone:
            contact_points.append(f'"telephone":"{esc(phone)}"')
        if email:
            contact_points.append(f'"email":"{esc(email)}"')
        jsonld = (
            '{"@context":"https://schema.org","@type":"LocalBusiness",'
            f'"name":"{name}","description":"{esc(meta_desc)}"'
            + (f',"url":"{site_url}"' if site_url else "")
            + (f',"image":"{hero_img}"' if hero_img else "")
            + ("," + ",".join(contact_points) if contact_points else "")
            + "}"
        )
        seo_head = (
            f'<meta name="description" content="{esc(meta_desc)}">\n'
            + (f'<link rel="canonical" href="{site_url}">\n' if site_url else "")
            + f'<meta property="og:type" content="website">\n'
            + f'<meta property="og:title" content="{page_title}">\n'
            + f'<meta property="og:description" content="{esc(meta_desc)}">\n'
            + (f'<meta property="og:url" content="{site_url}">\n' if site_url else "")
            + (f'<meta property="og:image" content="{hero_img}">\n' if hero_img else "")
            + f'<meta name="robots" content="index, follow">\n'
            + f'<script type="application/ld+json">{jsonld}</script>\n'
        )
        # The real site a paying client ends up with must never say "preview"
        # anywhere a visitor (or Google) can read it — small, honest credit
        # line instead, same spirit as any agency's "built by" footer note.
        footer_fine = f"© {name} · site criado com IA por <span class=\"badge\">senneweb-ai</span>"
    else:
        seo_head = '<meta name="robots" content="noindex, nofollow">\n'

    return f"""<!DOCTYPE html>
<html lang="{"pt-BR" if is_br else "pt-PT"}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{page_title if published else f"{name} — pré-visualização"}</title>
{seo_head}<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{css}</style>
</head>
<body>
<header><div class="wrap nav">
  <div class="brand"><span class="mark">{logo_mark}</span>{name}</div>
  <nav class="nav-links">{nav_links}<a href="#{_slug(pages[-1][0])}" class="btn btn-primary" style="color:var(--accent-ink)">{last_cta}</a></nav>
</div></header>

<section class="hero" id="{_slug(pages[0][0])}"><div class="wrap hero-grid">
  <div class="hero-text">
    <span class="eyebrow">{esc(brief["business_type"])}</span>
    <h1 data-sw-key="hero.title">{h_title}</h1>
    <p class="lead" data-sw-key="hero.subtitle">{h_sub}</p>
    <div class="hero-cta">
      <a class="btn btn-primary" href="#{_slug(pages[-1][0])}">{esc(h_cta)}</a>
      <a class="btn btn-ghost" href="#{services_anchor}">{saber_mais}</a>
    </div>
    {trust_row}
  </div>
  <div class="hero-art"><img src="{hero_img}" alt="{esc(brief['business_type'])}" loading="lazy"></div>
</div></section>

<div class="vband"><div class="wrap"><div class="grid">{value_tiles}</div></div></div>

{services_sec}
{whyus_sec}
{about_sec}
{faq_sec}
{steps_sec}

<section class="ctaband"><div class="wrap cta-grid">
  <div class="cta-art"><img src="{cta_img}" alt="{esc(brief['business_type'])}" loading="lazy"></div>
  <div class="cta-text">
    <h2>{cta_title}</h2>
    <p>{cta_para}</p>
    <a class="btn" href="#{_slug(pages[-1][0])}">{last_cta}</a>
  </div>
</div></section>

{contact_block}

<footer><div class="wrap">
  <div class="top">
    <div class="brand"><span class="mark">{logo_mark}</span>{name}</div>
    <div class="cols">
      <div class="fcol"><h4>Navegação</h4>{nav_links}</div>
      <div class="fcol"><h4>{contato_heading}</h4>{footer_contacts}</div>
    </div>
  </div>
  <div class="fine">{footer_fine}</div>
</div></footer>
{wa_button}
{inline_editor_html(thread_id, api_base) if thread_id else ""}
</body>
</html>"""


def build(
    brief: dict, kit: dict, content: dict, market: str = "pt",
    thread_id: str = "", api_base: str = "",
) -> Path:
    """Render and write the preview HTML; return the file path."""
    PREVIEW_DIR.mkdir(exist_ok=True)
    path = PREVIEW_DIR / f"{_slug(brief['name'])}.html"
    path.write_text(render_html(brief, kit, content, market, thread_id, api_base), encoding="utf-8")
    return path


