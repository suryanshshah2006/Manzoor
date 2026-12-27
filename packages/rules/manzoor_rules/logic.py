"""Three-valued (Kleene) logic: TRUE, FALSE, UNKNOWN."""

from collections.abc import Iterable
from enum import StrEnum


class Tri(StrEnum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"


def tri(value: bool) -> Tri:
    return Tri.TRUE if value else Tri.FALSE


def tri_not(value: Tri) -> Tri:
    if value is Tri.TRUE:
        return Tri.FALSE
    if value is Tri.FALSE:
        return Tri.TRUE
    return Tri.UNKNOWN


def tri_and(values: Iterable[Tri]) -> Tri:
    """FALSE if any is FALSE; else UNKNOWN if any is UNKNOWN; else TRUE (empty -> TRUE)."""
    seen_unknown = False
    for value in values:
        if value is Tri.FALSE:
            return Tri.FALSE
        if value is Tri.UNKNOWN:
            seen_unknown = True
    return Tri.UNKNOWN if seen_unknown else Tri.TRUE


def tri_or(values: Iterable[Tri]) -> Tri:
    """TRUE if any is TRUE; else UNKNOWN if any is UNKNOWN; else FALSE (empty -> FALSE)."""
    seen_unknown = False
    for value in values:
        if value is Tri.TRUE:
            return Tri.TRUE
        if value is Tri.UNKNOWN:
            seen_unknown = True
    return Tri.UNKNOWN if seen_unknown else Tri.FALSE
