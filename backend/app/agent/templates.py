"""Deterministic mapping: business type -> niche -> Elementor Template Kit.

The kit slugs are PLACEHOLDERS for now. Later they map to real Elementor
Template Kits in templates/. Kit display names are client-facing (PT-PT by
default; KITS_BR holds the PT-BR wording for market="br").
"""

# niche -> kit (placeholder slugs, replace with real Elementor kits later)
KITS = {
    "health": {"slug": "health-clinic", "name": "Clínica & Saúde"},
    "food": {"slug": "restaurant", "name": "Restaurante & Café"},
    "ecommerce": {"slug": "online-shop", "name": "Loja Online"},
    "legal": {"slug": "law-firm", "name": "Advocacia & Jurídico"},
    "sports": {"slug": "sports-fitness", "name": "Desporto & Fitness"},
    "services": {"slug": "pro-services", "name": "Serviços & Portefólio"},
    "generic": {"slug": "generic-business", "name": "Negócio"},
}

KITS_BR = {
    "health": {"slug": "health-clinic", "name": "Clínica & Saúde"},
    "food": {"slug": "restaurant", "name": "Restaurante & Lanchonete"},
    "ecommerce": {"slug": "online-shop", "name": "Loja Virtual"},
    "legal": {"slug": "law-firm", "name": "Advocacia & Jurídico"},
    "sports": {"slug": "sports-fitness", "name": "Esportes & Fitness"},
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
    "legal": ["advo", "juríd", "jurid", "jurista", "direito", "solicitador",
              "legal", "notári", "notari", "tribunal"],
    "sports": ["personal trainer", "ginásio", "ginasio", "academia", "gym",
               "fitness", "educação física", "educacao fisica", "treinador",
               "desporto", "esporte", "crossfit", "pilates", "yoga"],
    "health": ["dentist", "clínic", "clinic", "saúde", "saude", "médic", "medic",
               "fisio", "fisioterap", "massag", "terap", "estétic", "estetic",
               "psico", "nutricion"],
    "food": ["restaurante", "café", "cafe", "bar", "pizza", "padaria", "food",
             "cozinha", "catering", "gelat", "pastelar", "lanchonete", "menu"],
    "ecommerce": ["loja", "shop", "venda", "e-commerce", "ecommerce", "produto",
                  "comércio", "comercio", "store"],
    "services": ["serviço", "servico", "portef", "portfólio", "portfolio",
                 "arquitet", "design", "consult", "freelance", "profiss"],
}


def choose_kit(business_type: str, market: str = "pt") -> dict:
    """Pick the best kit for a business type. Falls back to 'generic'."""
    text = (business_type or "").lower()
    kits = KITS_BR if market == "br" else KITS
    for niche, words in NICHE_KEYWORDS.items():
        if any(word in text for word in words):
            return {"niche": niche, **kits[niche]}
    return {"niche": "generic", **kits["generic"]}
