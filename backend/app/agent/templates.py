"""Deterministic mapping: business type -> niche -> Elementor Template Kit.

The kit slugs are PLACEHOLDERS for now. Later they map to real Elementor
Template Kits in templates/. Kit display names are client-facing (PT-PT by
default; KITS_BR holds the PT-BR wording for market="br").
"""
import unicodedata


def _norm(text: str) -> str:
    """Lowercase and strip accents, so 'psicólogo' matches 'psicolog' and a
    client typing without accents still matches an accented keyword."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return text.lower()

# niche -> kit (placeholder slugs, replace with real Elementor kits later)
KITS = {
    "health": {"slug": "health-clinic", "name": "Clínica & Saúde"},
    "food": {"slug": "restaurant", "name": "Restaurante & Café"},
    "ecommerce": {"slug": "online-shop", "name": "Loja Online"},
    "legal": {"slug": "law-firm", "name": "Advocacia & Jurídico"},
    "sports": {"slug": "sports-fitness", "name": "Desporto & Fitness"},
    "barber": {"slug": "barbershop", "name": "Barbearia"},
    "services": {"slug": "pro-services", "name": "Serviços & Portefólio"},
    "generic": {"slug": "generic-business", "name": "Negócio"},
}

KITS_BR = {
    "health": {"slug": "health-clinic", "name": "Clínica & Saúde"},
    "food": {"slug": "restaurant", "name": "Restaurante & Lanchonete"},
    "ecommerce": {"slug": "online-shop", "name": "Loja Virtual"},
    "legal": {"slug": "law-firm", "name": "Advocacia & Jurídico"},
    "sports": {"slug": "sports-fitness", "name": "Esportes & Fitness"},
    "barber": {"slug": "barbershop", "name": "Barbearia"},
    "services": {"slug": "pro-services", "name": "Serviços & Portfólio"},
    "generic": {"slug": "generic-business", "name": "Negócio"},
}

# Keywords found in the business_type text -> niche. First match wins, so more
# specific niches (legal, sports) come before the broad 'services'. Each list
# is hand-tuned per niche (not just generic category words) so common ways a
# client actually types their profession land correctly:
#   legal: solicitador, advocacia, advogado(s), jurista(s)
#   sports: personal trainer, ginásio/academia (PT/BR), PE teacher
#   health: dentist, physio, massage therapist, aesthetics, psychology
#   food: restaurant/café/bar + "menu" (digital/QR menu clients)
NICHE_KEYWORDS = {
    # "barber" MUST be checked before "food" (dict order below): "bar" (food,
    # the venue) is a substring of "barba"/"barbeiro"/"barbearia", so without
    # this order a barber client describing "corte, barba" would wrongly
    # match food's "bar" keyword first.
    "barber": ["barbear", "barbeiro", "barber", "barbershop", "barba"],
    "legal": ["advo", "jurid", "jurista", "direito", "solicitador",
              "legal", "notari", "tribunal"],
    "sports": ["personal trainer", "ginasio", "academia", "gym",
               "fitness", "educacao fisica", "treinador",
               "desporto", "esporte", "crossfit", "pilates", "yoga"],
    "health": ["dentist", "clinic", "saude", "medic",
               "fisio", "fisioterap", "massag", "massoterap", "terap", "estetic",
               "psico", "psiquiatr", "nutricion"],
    "food": ["restaurante", "cafe", "bar", "pizza", "padaria", "food",
             "cozinha", "catering", "gelat", "pastelar", "lanchonete", "menu"],
    "ecommerce": ["loja", "shop", "venda", "e-commerce", "ecommerce", "produto",
                  "comercio", "store"],
    "services": ["servico", "portef", "portfolio",
                 "arquitet", "design", "consult", "freelance", "profiss"],
}


def choose_kit(business_type: str, market: str = "pt", services: list[str] | None = None) -> dict:
    """Pick the best kit for a business type. Falls back to 'generic'.

    `services` is an optional fallback source: when business_type is a broad
    bundled option ("Restaurante / Café") or something typo'd/vague that
    matches no niche keyword, the client's own services text is usually more
    concrete ("corte, barba" -> barber) and worth a second look before
    giving up to 'generic'.
    """
    kits = KITS_BR if market == "br" else KITS
    text = _norm(business_type or "")
    for niche, words in NICHE_KEYWORDS.items():
        if any(word in text for word in words):
            return {"niche": niche, **kits[niche]}
    if services:
        services_text = _norm(" ".join(services))
        for niche, words in NICHE_KEYWORDS.items():
            if any(word in services_text for word in words):
                return {"niche": niche, **kits[niche]}
    return {"niche": "generic", **kits["generic"]}
