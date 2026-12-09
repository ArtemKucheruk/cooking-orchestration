"""The 14 EU allergens (Regulation 1169/2011) and the words people use for them.

Recipes store the EU names in their front matter ("tree nuts"), but users and the router say
"nuts", "walnuts" or "dairy". An allergen filter only works when both sides use the same name:
Chroma keeps every recipe that lacks the has_<x> key, so has_nuts != 1 filtered out nothing.
So every name is mapped to EU names here, and a name we can't map raises instead of being dropped.
"""

EU14 = (
    "celery", "gluten", "crustaceans", "eggs", "fish", "lupin", "milk",
    "molluscs", "mustard", "tree nuts", "peanuts", "sesame", "soya", "sulphites",
)

# one word can mean more than one EU allergen: when unsure, exclude more, never less
SYNONYMS = {
    "nuts": ("tree nuts", "peanuts"),   # "allergic to nuts" usually includes peanuts too
    "nut": ("tree nuts", "peanuts"),
    "tree nut": ("tree nuts",),
    "walnut": ("tree nuts",), "walnuts": ("tree nuts",),
    "hazelnut": ("tree nuts",), "hazelnuts": ("tree nuts",),
    "almond": ("tree nuts",), "almonds": ("tree nuts",),
    "cashew": ("tree nuts",), "cashews": ("tree nuts",),
    "pistachio": ("tree nuts",), "pistachios": ("tree nuts",),
    "pecan": ("tree nuts",), "pecans": ("tree nuts",),
    "peanut": ("peanuts",), "groundnut": ("peanuts",), "groundnuts": ("peanuts",),
    "egg": ("eggs",),
    "dairy": ("milk",), "lactose": ("milk",),
    "wheat": ("gluten",),
    "soy": ("soya",), "soybean": ("soya",), "soybeans": ("soya",),
    "sulphite": ("sulphites",), "sulfite": ("sulphites",), "sulfites": ("sulphites",),
    "sesame seeds": ("sesame",),
    "shellfish": ("crustaceans", "molluscs"),
    "crustacean": ("crustaceans",), "shrimp": ("crustaceans",), "prawn": ("crustaceans",),
    "prawns": ("crustaceans",), "crab": ("crustaceans",), "lobster": ("crustaceans",),
    "mollusc": ("molluscs",), "mollusk": ("molluscs",), "mollusks": ("molluscs",),
    "mussels": ("molluscs",), "squid": ("molluscs",), "octopus": ("molluscs",),
}


def to_eu14(name: str) -> tuple[str, ...]:
    """'Walnuts' -> ('tree nuts',), 'nuts' -> ('tree nuts', 'peanuts'). Raises ValueError if unknown."""
    key = " ".join(name.strip().lower().split())
    if key in EU14:
        return (key,)
    if key in SYNONYMS:
        return SYNONYMS[key]
    raise ValueError(f"Unknown allergen {name!r}: use one of the EU-14 names {', '.join(EU14)}")
