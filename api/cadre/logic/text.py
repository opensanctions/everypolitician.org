"""Decisions over names and other text that carries a language."""

from collections.abc import Sequence

from rigour.langs import LangStr
from rigour.names.pick import pick_lang_name


def pick_label(names: Sequence[LangStr], aliases: Sequence[LangStr]) -> str | None:
    """Pick the display label of a resource from its names, else its aliases.

    For a resource whose label column is empty. English wins, then untagged and
    multi-language names, then rigour's other preferred languages, then any; within
    them `pick_name` takes the most central spelling, so a name repeated by several
    facts weighs more. The pick does not depend on the order of the input.
    """
    for candidates in (names, aliases):
        picked = pick_lang_name(sorted(candidates, key=lambda n: (n, n.lang or "")))
        if picked is not None:
            return picked
    return None
