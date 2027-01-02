"""Fixed interview script + deterministic answer mapping.

Why deterministic: small local models (and even larger ones) are unreliable at
extracting a structured brief from free chat — they hallucinate pages, miss
fields and drift language. So the CODE owns the flow and the capture; the LLM is
saved for where it is genuinely good (content generation, later phases).

All question text is client-facing. The base dict (QUESTIONS) is PT-PT; a
PT-BR variant (QUESTIONS_BR) exists for market="br" and is picked up by
questions_for(market) below — see DEFAULT_PAGES_BR / EDIT_MENU_EXTRAS_BR too.
"""
import re
import unicodedata

# One entry per brief field. `options` are numbered multiple-choice; an empty
# list means free text. `free_hint` is the "or type your own" line.
QUESTIONS: dict[str, dict] = {
    "business_type": {
        "intro": "Para começarmos, que tipo de negócio tem?",
        "options": [
            "Restaurante",
            "Café / Cafetaria",
            "Psicologia",
            "Dentista / Clínica Dentária",
            "Fisioterapia",
            "Saúde / Clínica (outra especialidade)",
            "Advocacia / Direito",
            "Desporto / Ginásio / Personal Trainer",
            "Barbearia / Salão de beleza",
            "Construção / Remodelações",
            "Loja online",
            "Portefólio / Serviços profissionais",
        ],
        "free_hint": "ou escreva o seu caso",
    },
    "name": {
        "intro": "Qual é o nome do negócio ou marca?",
        "options": [],
        "free_hint": "",
    },
    "services": {
        "intro": "Que tipos de serviços oferece?",
        "options": [],
        "free_hint": "ex: serviço A, serviço B, serviço C",
    },
    "colors": {
        "intro": "Que cores prefere para o site? 🎨",
        "options": [
            "Azul e branco (limpo, confiável)",
            "Verde e bege (natural, saudável)",
            "Preto e dourado (elegante, premium)",
        ],
        "free_hint": "ou escreva as cores que quer (ex: azul, cinza e vermelho)",
    },
    "pages": {
        "intro": "Que páginas quer no site?",
        "options": ["As habituais: Início, Serviços, Sobre, Contacto"],
        "free_hint": "ou escreva a lista de páginas que prefere",
    },
    "has_content": {
        "intro": "Já tem logótipo e textos, ou criamos tudo por si?",
        "options": ["Já tenho logótipo e textos", "Criem tudo por mim"],
        "free_hint": "",
    },
    "logo": {
        "intro": "Pode enviar o seu logótipo? 🖼️ Vamos colocá-lo no site e usar as cores dele automaticamente.",
        "options": [],
        "free_hint": "ou, se preferir não enviar agora, escreva as cores que quer",
    },
    "has_photos": {
        "intro": "Já tem fotos do seu negócio, ou geramos fotos para si?",
        "options": ["Já tenho fotos", "Gerem as fotos para mim"],
        "free_hint": "",
    },
    "photos": {
        "intro": "Pode enviar até 3 fotos do seu negócio? 📸 As que enviar entram no site; o resto fica com fotos geradas para si.",
        "options": [],
        "free_hint": "ou escreva 'sem fotos' para usar só as nossas",
    },
    "phone": {
        "intro": "Qual o telemóvel de contacto? (aparece no rodapé do site)",
        "options": [],
        "free_hint": "ex: +351 912 345 678",
    },
    "email": {
        "intro": "Tem email de contacto? (opcional)",
        "options": [],
        "free_hint": "escreva o email, ou 'não tenho'",
    },
    "wants_whatsapp": {
        "intro": "Quer um botão de WhatsApp no site?",
        "options": ["Sim", "Não"],
        "free_hint": "",
    },
    "domain": {
        "intro": "Por último: que domínio gostaria para o site? Vamos já verificar se está livre. 🌐",
        "options": [],
        "free_hint": "ex: nomedosite.pt",
    },
}

QUESTIONS_BR: dict[str, dict] = {
    "business_type": {
        "intro": "Para começarmos, que tipo de negócio você tem?",
        "options": [
            "Restaurante / Lanchonete",
            "Café / Cafeteria",
            "Psicologia",
            "Dentista / Clínica Odontológica",
            "Fisioterapia",
            "Saúde / Clínica (outra especialidade)",
            "Advocacia / Direito",
            "Esportes / Academia / Personal Trainer",
            "Barbearia / Salão de beleza",
            "Construção / Reformas",
            "Loja virtual",
            "Portfólio / Serviços profissionais",
        ],
        "free_hint": "ou escreva o seu caso",
    },
    "name": {
        "intro": "Qual é o nome do negócio ou marca?",
        "options": [],
        "free_hint": "",
    },
    "services": {
        "intro": "Que tipos de serviços você oferece?",
        "options": [],
        "free_hint": "ex: serviço A, serviço B, serviço C",
    },
    "colors": {
        "intro": "Que cores você prefere para o site? 🎨",
        "options": [
            "Azul e branco (limpo, confiável)",
            "Verde e bege (natural, saudável)",
            "Preto e dourado (elegante, premium)",
        ],
        "free_hint": "ou escreva as cores que você quer (ex: azul, cinza e vermelho)",
    },
    "pages": {
        "intro": "Que páginas você quer no site?",
        "options": ["As de sempre: Início, Serviços, Sobre, Contato"],
        "free_hint": "ou escreva a lista de páginas que prefere",
    },
    "has_content": {
        "intro": "Você já tem logotipo e textos, ou a gente cria tudo pra você?",
        "options": ["Já tenho logotipo e textos", "Criem tudo pra mim"],
        "free_hint": "",
    },
    "logo": {
        "intro": "Pode enviar seu logotipo? 🖼️ A gente coloca ele no site e usa as cores dele automaticamente.",
        "options": [],
        "free_hint": "ou, se preferir não enviar agora, escreva as cores que você quer",
    },
    "has_photos": {
        "intro": "Você já tem fotos do seu negócio, ou a gente gera fotos pra você?",
        "options": ["Já tenho fotos", "Gerem as fotos pra mim"],
        "free_hint": "",
    },
    "photos": {
        "intro": "Pode enviar até 3 fotos do seu negócio? 📸 As que você enviar entram no site; o resto fica com fotos geradas pra você.",
        "options": [],
        "free_hint": "ou escreva 'sem fotos' pra usar só as nossas",
    },
    "phone": {
        "intro": "Qual o telefone de contato? (aparece no rodapé do site)",
        "options": [],
        "free_hint": "ex: +55 11 91234-5678",
    },
    "email": {
        "intro": "Tem email de contato? (opcional)",
        "options": [],
        "free_hint": "escreva o email, ou 'não tenho'",
    },
    "wants_whatsapp": {
        "intro": "Quer um botão de WhatsApp no site?",
        "options": ["Sim", "Não"],
        "free_hint": "",
    },
    "domain": {
        "intro": "Por último: qual domínio você gostaria pro site? Já vamos verificar se está disponível. 🌐",
        "options": [],
        "free_hint": "ex: nomedosite.com.br",
    },
}


def questions_for(market: str) -> dict[str, dict]:
    return QUESTIONS_BR if market == "br" else QUESTIONS


# Maps a chosen color option (1-based) to concrete colors.
COLOR_PALETTES = {1: ["azul", "branco"], 2: ["verde", "bege"], 3: ["preto", "dourado"]}
DEFAULT_PAGES = ["Início", "Serviços", "Sobre", "Contacto"]
DEFAULT_PAGES_BR = ["Início", "Serviços", "Sobre", "Contato"]


def default_pages_for(market: str) -> list[str]:
    return DEFAULT_PAGES_BR if market == "br" else DEFAULT_PAGES


# Post-interview edit menu: fixed extra targets (besides the client's own
# pages) and how their labels map to a brief field. "Serviços" as a page
# name maps here too (see resolve_edit_target) instead of to "page:Serviços".
EDIT_MENU_EXTRAS = ["Cores", "Fotos", "Telefone", "Email", "Botão de WhatsApp"]
EDIT_MENU_EXTRAS_BR = ["Cores", "Fotos", "Telefone", "Email", "Botão de WhatsApp"]


def edit_menu_extras_for(market: str) -> list[str]:
    return EDIT_MENU_EXTRAS_BR if market == "br" else EDIT_MENU_EXTRAS


_EDIT_EXTRA_FIELDS = {
    "cores": "colors",
    "fotos": "photos",
    "telefone": "phone",
    "email": "email",
    "botão de whatsapp": "wants_whatsapp",
    "botao de whatsapp": "wants_whatsapp",
}


def resolve_edit_target(answer: str, menu_labels: list[str]) -> str:
    """Map the client's answer to the edit menu into a target key.

    A target is either a brief field ("colors", "services", "phone", "email",
    "wants_whatsapp") or "page:<Name>" for a page whose content has no
    dedicated field (Início, Sobre, Contacto, ...) and is edited by feedback.
    """
    choice = parse_choice(answer, menu_labels)
    if choice:
        label = menu_labels[choice - 1]
    else:
        low = answer.strip().lower()
        label = next((l for l in menu_labels if l.lower() in low or low in l.lower()), menu_labels[0])
    key = _EDIT_EXTRA_FIELDS.get(label.lower())
    if key:
        return key
    if label.lower() in ("serviços", "servicos"):
        return "services"
    return f"page:{label}"

# Niche-tailored examples shown in the "services" question label.
SERVICE_EXAMPLES = {
    "health": "ex: consultas, fisioterapia, massagem terapêutica, apoio psicológico",
    "food": "ex: menu do dia, eventos, take-away",
    "ecommerce": "ex: roupa, acessórios, envios para casa",
    "legal": "ex: direito criminal, tributário, direito de família",
    "sports": "ex: personal training, aulas de grupo, avaliação física",
    "barber": "ex: corte, barba, sobrancelha",
    "construction": "ex: remodelações, obras de raiz, alvenaria",
    "services": "ex: consultoria, projetos, manutenção",
    "generic": "ex: serviço A, serviço B, serviço C",
}

SERVICE_EXAMPLES_BR = {
    "health": "ex: consultas, fisioterapia, massoterapia, acompanhamento psicológico",
    "food": "ex: prato do dia, eventos, delivery",
    "ecommerce": "ex: roupas, acessórios, entrega em casa",
    "legal": "ex: direito criminal, tributário, direito de família",
    "sports": "ex: personal training, aulas em grupo, avaliação física",
    "barber": "ex: corte, barba, sobrancelha",
    "construction": "ex: reformas, obras do zero, alvenaria",
    "services": "ex: consultoria, projetos, manutenção",
    "generic": "ex: serviço A, serviço B, serviço C",
}


def service_examples_for(market: str) -> dict:
    return SERVICE_EXAMPLES_BR if market == "br" else SERVICE_EXAMPLES


def parse_choice(answer: str, options: list[str]) -> int | None:
    """If the answer starts with a valid option number, return it (1-based)."""
    match = re.match(r"\s*(\d+)", answer)
    if match:
        n = int(match.group(1))
        if 1 <= n <= len(options):
            return n
    return None


def looks_like_skip(answer: str) -> bool:
    """True when the client's free text, while a photo upload is pending,
    clearly declines it ("sem fotos", "não tenho", "agora não"...) rather
    than just chatting ("vou enviar") — see graph.py's "photos" fallback."""
    low = answer.strip().lower()
    return any(w in low for w in ["não", "nao", "sem foto", "pular", "skip", "agora não", "depois"])


def parse_domain(answer: str) -> tuple[str, str | None]:
    """Normalize a free-text domain answer into (name, explicit_tld).

    "MeuSite.pt" -> ("meusite", "pt"); "meu site" -> ("meu-site", None);
    "www.meusite.com.br" -> ("meusite", "com.br") — compound ccTLDs are
    checked before the generic single-dot split, so they aren't cut wrong.
    """
    text = answer.strip().lower()
    text = re.sub(r"^https?://", "", text)
    text = re.sub(r"^www\.", "", text)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    explicit_tld = None
    for compound in ("com.br", "com.pt"):
        if text.endswith("." + compound):
            explicit_tld = compound
            text = text[: -(len(compound) + 1)]
            break
    if explicit_tld is None and "." in text:
        text, explicit_tld = text.rsplit(".", 1)
    name = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return name, explicit_tld


def parse_list(answer: str) -> list[str]:
    """Split free text like 'azul, cinza e vermelho' into a clean list.

    Separators: comma, / ; & +, newline, and the standalone words 'e' and 'com'.
    Word boundaries (\\b) keep words like 'verde'/'bege'/'creme' intact.
    """
    parts = re.split(r",|/|;|&|\+|\n|\be\b|\bcom\b", answer)
    return [p.strip() for p in parts if p.strip()]


def capture_answer(field: str, answer: str, options: list[str], market: str = "pt"):
    """Map the client's reply to the value stored in the brief — deterministic."""
    answer = answer.strip()
    choice = parse_choice(answer, options)
    default_pages = default_pages_for(market)

    if field == "business_type":
        return options[choice - 1] if choice else answer
    if field == "name":
        return answer
    if field == "services":
        return parse_list(answer)
    if field == "colors":
        if choice:
            return COLOR_PALETTES.get(choice, parse_list(answer))
        return parse_list(answer)
    if field == "pages":
        if choice == 1:
            return default_pages
        low = answer.lower()
        # The client may accept the default in words ("as habituais", "sim"...).
        if any(w in low for w in ["habitua", "normais", "básic", "basic", "essas", "sim", "de sempre"]):
            return default_pages
        return parse_list(answer)
    if field == "has_content":
        if choice == 1:
            return True
        if choice == 2:
            return False
        low = answer.lower()
        return not any(w in low for w in ["não", "nao", "criem", "cria", "crie", "façam", "facam"])
    if field == "has_photos":
        if choice == 1:
            return True
        if choice == 2:
            return False
        low = answer.lower()
        return not any(w in low for w in ["não", "nao", "usem", "exemplo", "gerem", "gerar", "gera"])
    if field == "phone":
        return answer
    if field == "email":
        # Only keep a real email; anything else means "no email".
        match = re.search(r"\S+@\S+\.\S+", answer)
        return match.group(0) if match else ""
    if field == "wants_whatsapp":
        if choice == 1:
            return True
        if choice == 2:
            return False
        low = answer.lower()
        return any(w in low for w in ["sim", "quero", "claro", "yes", "ok"]) and not any(
            w in low for w in ["não", "nao"]
        )
    return answer
