"""Default, generic photos per business niche for the preview.

Curated, verified Unsplash CDN photos (free to hotlink, no API key). The image
is chosen by a seed so the same business always gets the same photo (stable).
These are generic placeholders — a client's own photos replace them later.

Upgrade path: with a Pexels/Unsplash API key you can SEARCH by keyword for an
exact niche match. Swap `hero_image_url` for that call — this is the only place
that changes.
"""
import hashlib

_U = "https://images.unsplash.com/photo-"
_PARAMS = "?auto=format&fit=crop&w=760&h=600&q=70"

# Verified photo IDs per niche (all return 200 on the Unsplash CDN). Each
# niche has at least 3 so the gallery section never has to repeat a photo.
NICHE_PHOTOS = {
    "health": ["1588776814546-1ffcf47267a5", "1629909613654-28e377c37b09", "1606811841689-23dfddce3e95"],
    "food": ["1511920170033-f8396924c348", "1559925393-8be0ec4767c8", "1414235077428-338989a2e8c0"],
    "ecommerce": ["1441986300917-64674bd600d8", "1567401893414-76b7b1e5a7a5", "1472851294608-062f824d29cc", "1556740758-90de374c12ad"],
    "services": ["1497366754035-f200968a6e72", "1521737604893-d14cc237f11d", "1556742049-0cfed4f6a45d"],
    "legal": ["1521737604893-d14cc237f11d", "1497366754035-f200968a6e72", "1556742049-0cfed4f6a45d"],
    "sports": ["1571019613454-1cb2f99b2d8b", "1517836357463-d25dfeac3438", "1534438327276-14e5300c3a48"],
    "generic": ["1497366811353-6870744d04b2", "1507003211169-0a1dd7228f2d", "1522071820081-009f0129c71c"],
}


def hero_image_url(niche: str, seed: str) -> str:
    photos = NICHE_PHOTOS.get(niche) or NICHE_PHOTOS["generic"]
    idx = int(hashlib.md5(seed.encode()).hexdigest(), 16) % len(photos)
    return _U + photos[idx] + _PARAMS


def gallery_images(niche: str, seed: str, count: int = 3) -> list[str]:
    """Up to `count` DISTINCT photo URLs for this niche. Prefers excluding the
    one already used as the hero image, but falls back to the full list
    (hero photo included) rather than ever repeating a photo within the
    gallery itself — two identical thumbnails side by side looks broken."""
    photos = list(NICHE_PHOTOS.get(niche) or NICHE_PHOTOS["generic"])
    hero_idx = int(hashlib.md5(seed.encode()).hexdigest(), 16) % len(photos)
    rest = photos[:hero_idx] + photos[hero_idx + 1:]
    pool = rest if len(rest) >= count else photos
    chosen = pool[:count]
    return [_U + pid + _PARAMS for pid in chosen]
