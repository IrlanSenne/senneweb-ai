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
    "dentist": {"slug": "dental-clinic", "name": "Clínica Dentária"},
    "physio": {"slug": "physio-clinic", "name": "Fisioterapia"},
    "psychology": {"slug": "psychology-clinic", "name": "Psicologia"},
    "food": {"slug": "restaurant", "name": "Restaurante & Café"},
    "cafe": {"slug": "cafe", "name": "Café"},
    "restaurant": {"slug": "restaurant-fine", "name": "Restaurante"},
    "ecommerce": {"slug": "online-shop", "name": "Loja Online"},
    "legal": {"slug": "law-firm", "name": "Advocacia & Jurídico"},
    "sports": {"slug": "sports-fitness", "name": "Desporto & Fitness"},
    "barber": {"slug": "barbershop", "name": "Barbearia"},
    "construction": {"slug": "construction-remodel", "name": "Construção & Remodelações"},
    "services": {"slug": "pro-services", "name": "Serviços & Portefólio"},
    "generic": {"slug": "generic-business", "name": "Negócio"},
}

KITS_BR = {
    "health": {"slug": "health-clinic", "name": "Clínica & Saúde"},
    "dentist": {"slug": "dental-clinic", "name": "Clínica Odontológica"},
    "physio": {"slug": "physio-clinic", "name": "Fisioterapia"},
    "psychology": {"slug": "psychology-clinic", "name": "Psicologia"},
    "food": {"slug": "restaurant", "name": "Restaurante & Lanchonete"},
    "cafe": {"slug": "cafe", "name": "Cafeteria"},
    "restaurant": {"slug": "restaurant-fine", "name": "Restaurante"},
    "ecommerce": {"slug": "online-shop", "name": "Loja Virtual"},
    "legal": {"slug": "law-firm", "name": "Advocacia & Jurídico"},
    "sports": {"slug": "sports-fitness", "name": "Esportes & Fitness"},
    "barber": {"slug": "barbershop", "name": "Barbearia"},
    "construction": {"slug": "construction-remodel", "name": "Construção & Reformas"},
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
    # Dentist / physio / psychology split out of "health" into their own
    # niches (own hero/FAQ/steps/photos, no longer just an LLM-prompt hint) —
    # checked before "health" so they win first. "psico" alone would also
    # match "psiquiatr", so that word is left in "health"'s own list below.
    "dentist": ["dentist", "odont"],
    "physio": ["fisioterap", "fisio"],
    "psychology": ["psicolog", "psico"],
    "health": ["clinic", "saude", "medic",
               "massag", "massoterap", "terap", "estetic",
               "psiquiatr", "nutricion"],
    # Café / restaurant split out of "food" into their own niches — checked
    # before "food" so they win first; "food" is left as the fallback for
    # the remaining specialties (pizzaria, padaria, lanchonete, gelateria,
    # catering).
    "cafe": ["cafe", "cafeteria", "coffee"],
    "restaurant": ["restaurante", "cozinha"],
    "food": ["bar", "pizza", "padaria", "food",
             "catering", "gelat", "pastelar", "lanchonete", "menu"],
    "ecommerce": ["loja", "shop", "venda", "e-commerce", "ecommerce", "produto",
                  "comercio", "store"],
    # Construction proper (building/renovation companies, a strong sector in
    # Portugal) gets its own niche, checked before 'services' — otherwise a
    # broad services word like "profiss"/"empreit..." would win first.
    # "pedreir" (mason) moved here from 'services': it's construction work,
    # not an individual home-repair trade.
    "construction": ["construt", "construcao", "construção", "empreiteir", "empreitad",
                      "obras", "remodelac", "renovac", "reforma", "reformas",
                      "engenharia civil", "alvenaria", "pedreir"],
    "services": ["servico", "portef", "portfolio",
                 "arquitet", "design", "consult", "freelance", "profiss",
                 # trades / home-repair — same niche (professional, no-nonsense
                 # theme fits these fine; they don't need their own template)
                 "encanador", "canaliza", "picheleiro", "desentupi",
                 "eletricista", "electricista", "serralh",
                 "pintor", "pintura", "carpinteir", "marcenari", "jardinag",
                 "climatiza", "ar condicionado", "chaveir"],
}


# Specialty inside each niche: doesn't change the template/theme (that stays
# at the niche level — too many combinations to give each its own canned
# hero/FAQ/steps), but tells the LLM exactly what the client does, so the
# free-written pages (Serviços/Sobre) stop being generic "sports place" or
# "health clinic" copy and actually read like they were written for a
# personal trainer, or a dentist, specifically. Matched the same way as
# NICHE_KEYWORDS (substring, business_type checked first, then services) but
# scoped to the chosen niche's own list, so it can't collide with another
# niche's words. First match wins; label is what goes in the LLM prompt.
SPECIALTIES: dict[str, list[tuple[list[str], str]]] = {
    "health": [
        (["psiquiatr"], "Psiquiatria"),
        (["nutricion"], "Nutrição"),
        (["massoterap", "massag"], "Massoterapia / Massagem Terapêutica"),
        (["esteticista", "estetic"], "Clínica de Estética"),
        (["dermatolog"], "Dermatologia"),
        (["pediatr"], "Pediatria"),
        (["veterinari"], "Clínica Veterinária"),
    ],
    "sports": [
        (["personal trainer", "treinador pessoal"], "Personal Trainer"),
        (["crossfit"], "Box de CrossFit"),
        (["pilates"], "Estúdio de Pilates"),
        (["yoga"], "Estúdio de Yoga"),
        (["educacao fisica", "professor de educacao"], "Educação Física"),
        (["ginasio", "academia", "gym", "musculacao", "aparelhos", "aulas em grupo"], "Ginásio / Academia"),
    ],
    "food": [
        (["pizza", "pizzaria"], "Pizzaria"),
        (["padaria", "pastelar"], "Padaria / Pastelaria"),
        (["gelat"], "Gelataria"),
        (["lanchonete", "fast food", "hamburg"], "Lanchonete / Fast-food"),
        (["catering", "buffet", "marmita", "marmitex"], "Catering / Marmitas"),
    ],
    "legal": [
        (["solicitador"], "Solicitadoria"),
        (["notari"], "Cartório / Notariado"),
        (["tributari", "fiscal"], "Advocacia Tributária"),
        (["trabalhista", "laboral"], "Advocacia Trabalhista"),
        (["familia", "divorcio"], "Advocacia de Família"),
        (["advo", "jurid", "jurista", "direito"], "Advocacia"),
    ],
    "barber": [
        (["salao de beleza", "cabeleireir", "salao"], "Salão de Beleza / Cabeleireiro"),
        (["barbear", "barbeiro", "barber", "barbershop", "barba"], "Barbearia"),
    ],
    "ecommerce": [
        (["roupa", "vestuari", "boutique"], "Loja de Moda"),
        (["eletronic", "tecnologi", "gadget"], "Loja de Eletrónicos"),
        (["artesanat", "handmade"], "Artesanato"),
        (["cosmetic", "beleza"], "Loja de Cosméticos"),
        (["suplement"], "Loja de Suplementos"),
    ],
    "construction": [
        (["empreiteir", "empreitad", "construtora", "construcao civil"], "Construção Civil / Empreiteiro"),
        (["remodelac", "renovac", "reforma"], "Remodelações e Renovações"),
        (["engenharia civil"], "Engenharia Civil"),
        (["alvenaria", "pedreir"], "Alvenaria / Pedreiro"),
    ],
    "services": [
        (["arquitet"], "Arquitetura"),
        (["design grafic", "designer grafic"], "Design Gráfico"),
        (["design"], "Design"),
        (["consultori", "consultor"], "Consultoria"),
        (["contabil", "contador", "contabilidade"], "Contabilidade"),
        (["fotograf"], "Fotografia"),
        (["freelance"], "Freelancer"),
        (["encanador", "canaliza", "picheleiro", "desentupi"], "Canalização / Encanador"),
        (["eletricista", "electricista"], "Eletricista"),
        (["serralh"], "Serralharia"),
        (["pintor", "pintura"], "Pintura"),
        (["carpinteir", "marcenari"], "Carpintaria / Marcenaria"),
        (["jardinag"], "Jardinagem"),
        (["climatiza", "ar condicionado"], "Climatização / Ar Condicionado"),
        (["chaveir"], "Chaveiro"),
    ],
}


def _match_specialty(niche: str, text: str) -> str | None:
    for words, label in SPECIALTIES.get(niche, []):
        if any(word in text for word in words):
            return label
    return None


def choose_kit(business_type: str, market: str = "pt", services: list[str] | None = None) -> dict:
    """Pick the best kit for a business type. Falls back to 'generic'.

    `services` is an optional fallback source: when business_type is a broad
    bundled option ("Restaurante / Café") or something typo'd/vague that
    matches no niche keyword, the client's own services text is usually more
    concrete ("corte, barba" -> barber) and worth a second look before
    giving up to 'generic'. It's also checked (together with business_type)
    for a specialty inside whichever niche gets picked — see SPECIALTIES.
    """
    kits = KITS_BR if market == "br" else KITS
    text = _norm(business_type or "")
    services_text = _norm(" ".join(services)) if services else ""

    niche = None
    for n, words in NICHE_KEYWORDS.items():
        if any(word in text for word in words):
            niche = n
            break
    if niche is None and services_text:
        for n, words in NICHE_KEYWORDS.items():
            if any(word in services_text for word in words):
                niche = n
                break
    if niche is None:
        return {"niche": "generic", "specialty": None, **kits["generic"]}

    # Services checked first here (opposite order from the niche pick above):
    # business_type is often one of OUR OWN bundled menu options (e.g. "Desporto
    # / Ginásio / Personal Trainer"), which by construction contains more than
    # one specialty's keyword at once — the client's own services text is the
    # one place that actually disambiguates which of those it is.
    specialty = _match_specialty(niche, services_text) or _match_specialty(niche, text)
    return {"niche": niche, "specialty": specialty, **kits[niche]}
