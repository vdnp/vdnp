"""Shared accent colors for every card (hero, stats, languages, working-on,
activity). One fixed palette — change PALETTE below to restyle the whole
profile at once.

Each palette has three accents (c1, c2, c3) per theme. They drive the
glows, the animated border shimmer and the gradient text; content colors
(stat tiles, language dots, activity tags) are set per card.
"""

PALETTES = {
    # violet → cyan → pink (default)
    "aurora": {
        "dark":  dict(c1="#8B5CF6", c2="#22D3EE", c3="#F472B6"),
        "light": dict(c1="#7C3AED", c2="#0891B2", c3="#DB2777"),
    },
    # blue → teal → indigo
    "ocean": {
        "dark":  dict(c1="#0EA5E9", c2="#14B8A6", c3="#6366F1"),
        "light": dict(c1="#0284C7", c2="#0D9488", c3="#4F46E5"),
    },
    # pink → orange → violet
    "sunset": {
        "dark":  dict(c1="#EC4899", c2="#F97316", c3="#8B5CF6"),
        "light": dict(c1="#DB2777", c2="#EA580C", c3="#7C3AED"),
    },
}

PALETTE = "aurora"

ACCENTS = PALETTES[PALETTE]
