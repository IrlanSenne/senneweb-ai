"""Default, generic photos per business niche for the preview.

Curated, verified Unsplash CDN photos (free to hotlink, no API key). Which
photos a business gets is chosen by a seed, so the same business always gets
the same ones (stable across edits/rebuilds). These are generic placeholders
— a client's own photos (see agent/photos.py) replace some or all of them.

Upgrade path: with a Pexels/Unsplash API key you can SEARCH by keyword for an
exact niche match. Swap `distinct_photos` for that call — this is the only
place that changes.
"""
import hashlib

_U = "https://images.unsplash.com/photo-"
_PARAMS = "?auto=format&fit=crop&w=760&h=600&q=70"

# Verified photo IDs per niche (all return 200 on the Unsplash CDN). Each
# niche has at least 3 so the template never has to repeat a photo across its
# hero / mid-page / CTA band image slots.
NICHE_PHOTOS = {
    # "health" is now the FALLBACK for specialties that aren't one of the 3
    # split out below (psiquiatria, nutrição, estética, dermatologia,
    # pediatria, veterinária) — plain doctor-consultation photos, no longer
    # dentist-skewed now that dentist has its own niche/photos.
    "health": ["1758691462863-9e1b8a863140", "1758691462858-f1286e5daf40", "1758691462954-e6fa5005474b"],
    "dentist": ["1588776814546-1ffcf47267a5", "1629909613654-28e377c37b09", "1606811841689-23dfddce3e95"],
    "physio": ["1544161515-4ab6ce6db874", "1600334089648-b0d9d3028eb2", "1650044252595-cacd425982ff"],
    "psychology": ["1758273241078-8eec353836be", "1758273240631-59d44c8f5b66", "1758273241086-f3585ef8c2f8"],
    # "food" stays the fallback for other specialties (pizzaria, padaria,
    # lanchonete, gelateria, catering) now that cafe/restaurant are split out.
    "food": ["1511920170033-f8396924c348", "1559925393-8be0ec4767c8", "1414235077428-338989a2e8c0"],
    "cafe": ["1741265805852-32186a6d0dd3", "1778142375628-73010ebde16a", "1554118811-1e0d58224f24"],
    "restaurant": ["1780397453393-cfc5aac82666", "1667388969250-1c7220bf3f37", "1414235077428-338989a2e8c0"],
    "ecommerce": ["1441986300917-64674bd600d8", "1567401893414-76b7b1e5a7a5", "1472851294608-062f824d29cc", "1556740758-90de374c12ad"],
    "services": ["1497366754035-f200968a6e72", "1521737604893-d14cc237f11d", "1556742049-0cfed4f6a45d"],
    "legal": ["1521737604893-d14cc237f11d", "1497366754035-f200968a6e72", "1556742049-0cfed4f6a45d"],
    "sports": ["1571019613454-1cb2f99b2d8b", "1517836357463-d25dfeac3438", "1534438327276-14e5300c3a48"],
    "barber": ["1599351431202-1e0f0137899a", "1621605815971-fbc98d665033", "1517832606299-7ae9b720a186"],
    "construction": ["1504307651254-35680f356dfd", "1541888946425-d81bb19240f5",
                      "1581094288338-2314dddb7ece", "1600566752355-35792bedcfea",
                      "1581092160562-40aa08e78837", "1487754180451-c456f719a1fc",
                      "1541976590-713941681591"],
    "generic": ["1497366811353-6870744d04b2", "1507003211169-0a1dd7228f2d", "1522071820081-009f0129c71c"],
}

# Override for specialties that would otherwise look visibly wrong under
# their niche's default photos (e.g. a massage client getting a dental
# X-ray — the "health" niche's photos skew dentist/clinic). Keyed by the
# exact label SPECIALTIES (templates.py) produces. Not every specialty has
# one yet — those fall back to the niche pool above, which is still at
# least generically plausible (a reception desk, a professional at work).
_MASSAGE_THERAPY_PHOTOS = [
    "1544161515-4ab6ce6db874", "1600334089648-b0d9d3028eb2", "1519823551278-64ac92734fb1",
]
SPECIALTY_PHOTOS = {
    "Massoterapia / Massagem Terapêutica": _MASSAGE_THERAPY_PHOTOS,
    "Remodelações e Renovações": [
        "1581094288338-2314dddb7ece", "1600566752355-35792bedcfea", "1504307651254-35680f356dfd",
    ],
    "Engenharia Civil": [
        "1581092160562-40aa08e78837", "1487754180451-c456f719a1fc", "1541976590-713941681591",
    ],
}


def distinct_photos(niche: str, seed: str, count: int = 3, specialty: str | None = None) -> list[str]:
    """`count` DISTINCT stock photo URLs for this niche, deterministic by
    seed (same business -> same photos every rebuild). Every niche above has
    at least 3 entries, so for the template's normal count=3 this never
    repeats a photo across the page — the one thing that looked broken
    before (hero and CTA band landing on the same image for some names)."""
    photos = list(SPECIALTY_PHOTOS.get(specialty or "") or NICHE_PHOTOS.get(niche) or NICHE_PHOTOS["generic"])
    start = int(hashlib.md5(seed.encode()).hexdigest(), 16) % len(photos)
    rotated = photos[start:] + photos[:start]  # stable starting point, still a cycle
    chosen = (rotated * ((count // len(rotated)) + 1))[:count]
    return [_U + pid + _PARAMS for pid in chosen]
