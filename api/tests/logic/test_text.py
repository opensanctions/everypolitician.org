import pytest
from rigour.langs import LangStr

from cadre.logic.text import pick_label


@pytest.mark.parametrize(
    ("names", "aliases", "label"),
    [
        ([("Deutschland", "deu"), ("Germany", "eng")], [], "Germany"),
        ([("Saksa", "fin"), ("Germany", None)], [], "Germany"),
        ([("Олаф Шольц", "rus"), ("Olaf Scholz", "deu")], [], "Olaf Scholz"),
        ([], [("BRD", None)], "BRD"),
        ([("Germany", "eng")], [("BRD", "eng")], "Germany"),
        (
            [("Olaf Scholz", None), ("Olaf Scholz", None), ("Olaf Scholtz", None)],
            [],
            "Olaf Scholz",
        ),
        ([], [], None),
    ],
    ids=[
        "english",
        "untagged before unpreferred",
        "preferred language",
        "aliases only",
        "names before aliases",
        "most supported spelling",
        "nothing",
    ],
)
def test_label_prefers_english_names_then_aliases(
    names: list[tuple[str, str | None]],
    aliases: list[tuple[str, str | None]],
    label: str | None,
) -> None:
    def lang_strs(values: list[tuple[str, str | None]]) -> list[LangStr]:
        return [LangStr(value, lang=lang) for value, lang in values]

    assert pick_label(lang_strs(names), lang_strs(aliases)) == label
    assert pick_label(lang_strs(names[::-1]), lang_strs(aliases)) == label
