"""The structured 'brief' as a plain dict.

Kept as a plain dict (not a Pydantic model) so the LangGraph checkpointer
serializes it without warnings. Field names are English (code); the VALUES may
be in Portuguese because they hold client content.
"""

# Order in which fields are asked. The first still-empty one is asked next.
FIELD_ORDER = ["business_type", "name", "colors", "pages", "has_content"]


def empty_brief() -> dict:
    return {
        "business_type": None,  # str
        "name": None,           # str
        "colors": [],           # list[str]
        "pages": [],            # list[str]
        "has_content": None,    # bool (False is a valid answer, None = unknown)
    }


def first_missing(brief: dict) -> str | None:
    """Return the first required field still empty, or None if the brief is complete."""
    for field in FIELD_ORDER:
        value = brief.get(field)
        if field == "has_content":
            if value is None:
                return field
        elif field in ("colors", "pages"):
            if not value:
                return field
        elif not value:
            return field
    return None


def is_complete(brief: dict) -> bool:
    return first_missing(brief) is None
