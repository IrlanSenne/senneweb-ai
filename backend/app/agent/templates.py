"""Deterministic mapping: business type -> niche -> Elementor Template Kit.

The kit slugs are PLACEHOLDERS for now. Later they map to real Elementor
Template Kits in templates/. Kit display names are client-facing (PT-PT).
"""

# niche -> kit (placeholder slugs, replace with real Elementor kits later)
KITS = {
    "health": {"slug": "health-clinic", "name": "Clínica & Saúde"},
    "food": {"slug": "restaurant", "name": "Restaurante & Café"},
    "ecommerce": {"slug": "online-shop", "name": "Loja Online"},
    "services": {"slug": "pro-services", "name": "Serviços & Portefólio"},
    "generic": {"slug": "generic-business", "name": "Negócio"},
}

# Keywords found in the business_type text -> niche. First match wins.
NICHE_KEYWORDS = {
    "health": ["dentist", "clínic", "clinic", "saúde", "saude", "médic", "medic",
               "fisio", "terap", "estétic", "estetic", "psico"],
    "food": ["restaurante", "café", "cafe", "bar", "pizza", "padaria", "food",
             "cozinha", "catering", "gelat", "pastelar"],
    "ecommerce": ["loja", "shop", "venda", "e-commerce", "ecommerce", "produto",
                  "comércio", "comercio", "store"],
    "services": ["serviço", "servico", "portef", "portfólio", "portfolio",
                 "advogad", "arquitet", "design", "consult", "freelance", "profiss"],
}


def choose_kit(business_type: str) -> dict:
    """Pick the best kit for a business type. Falls back to 'generic'."""
    text = (business_type or "").lower()
    for niche, words in NICHE_KEYWORDS.items():
        if any(word in text for word in words):
            return {"niche": niche, **KITS[niche]}
    return {"niche": "generic", **KITS["generic"]}
