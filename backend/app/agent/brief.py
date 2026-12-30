"""The structured 'brief' as a plain dict.

Kept as a plain dict (not a Pydantic model) so the LangGraph checkpointer
serializes it without warnings. Field names are English (code); the VALUES may
be in Portuguese because they hold client content.
"""

# Order in which fields are asked. The first still-empty one is asked next.
# has_content comes BEFORE colors on purpose: a client who already has a logo
# (has_content=True) gets asked to upload it instead of the normal colors
# question — see the "logo" special-case in first_missing() below — so the
# branch has to be known before we reach the colors slot.
FIELD_ORDER = [
    "business_type", "name", "services", "pages",
    "has_content", "colors", "phone", "email", "wants_whatsapp",
]


def empty_brief() -> dict:
    return {
        "business_type": None,  # str
        "name": None,           # str
        "services": [],         # list[str] — services the business offers
        "colors": [],           # list[str] — color names, or hex (incl. extracted from a logo)
        "pages": [],            # list[str]
        "has_content": None,    # bool (False is a valid answer, None = unknown)
        "logo_path": None,      # str — local filesystem path to the uploaded logo, if any
        "logo_url": None,       # str — its public URL, used by preview.py in the rendered page
        "phone": None,          # str — contact phone (required)
        "email": None,          # str — contact email ("" = client has none)
        "wants_whatsapp": None, # bool — show a WhatsApp button?
    }


def first_missing(brief: dict) -> str | None:
    """Return the first required field still empty, or None if the brief is complete.

    Special case: once has_content=True, the normal "colors" question is
    swapped for "logo" (an upload, handled by POST /upload-logo, not by the
    text-based capture flow) until a logo has actually been uploaded — at
    which point brief["colors"] is already filled (extracted from the logo)
    and this loop moves straight past it.
    """
    for field in FIELD_ORDER:
        if field == "colors" and brief.get("has_content") and not brief.get("colors"):
            return "logo"
        value = brief.get(field)
        # None = not answered yet. For these, "" / False are valid answers.
        if field in ("has_content", "wants_whatsapp", "email"):
            if value is None:
                return field
        elif field in ("services", "colors", "pages"):
            if not value:
                return field
        elif not value:  # business_type, name, phone (required, non-empty)
            return field
    return None


def is_complete(brief: dict) -> bool:
    return first_missing(brief) is None
