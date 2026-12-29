"""The structured 'brief' as a plain dict.

Kept as a plain dict (not a Pydantic model) so the LangGraph checkpointer
serializes it without warnings. Field names are English (code); the VALUES may
be in Portuguese because they hold client content.
"""

# Order in which fields are asked. The first still-empty one is asked next.
FIELD_ORDER = [
    "business_type", "name", "services", "colors", "pages",
    "has_content", "phone", "email", "wants_whatsapp",
]


def empty_brief() -> dict:
    return {
        "business_type": None,  # str
        "name": None,           # str
        "services": [],         # list[str] — services the business offers
        "colors": [],           # list[str]
        "pages": [],            # list[str]
        "has_content": None,    # bool (False is a valid answer, None = unknown)
        "phone": None,          # str — contact phone (required)
        "email": None,          # str — contact email ("" = client has none)
        "wants_whatsapp": None, # bool — show a WhatsApp button?
    }


def first_missing(brief: dict) -> str | None:
    """Return the first required field still empty, or None if the brief is complete."""
    for field in FIELD_ORDER:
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
