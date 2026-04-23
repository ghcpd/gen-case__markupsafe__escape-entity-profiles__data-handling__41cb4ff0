"""Pure-Python implementation of the escape inner function.

Provides configurable HTML entity mappings for escaping special characters.
The ``ESCAPE_ENTITIES`` dict maps each unsafe character to its replacement
entity string, and can be inspected for benchmarking or analysis purposes.
"""

#: Mapping of characters to their HTML entity replacements. The order
#: matters: ``&`` must be replaced first to avoid double-escaping.
ESCAPE_ENTITIES: dict[str, str] = {
    "&": "&amp;",
    ">": "&gt;",
    "<": "&lt;",
    "'": "&#39;",
    '"': "&quot;",
}


def _escape_inner(s: str, /) -> str:
    """Replace HTML-unsafe characters with their entity equivalents.

    Iterates over :data:`ESCAPE_ENTITIES` to apply each replacement in
    the defined order.  The mapping can be inspected by benchmark and
    analysis tools.
    """
    for char, entity in ESCAPE_ENTITIES.items():
        s = s.replace(char, entity)
    return s
