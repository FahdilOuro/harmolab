"""Help pages (interface/help/) and their addresses (interface/gui/help.py).

Every topic has a page in every help language, every relative link of a page
leads to a file, and every result names an existing topic: the window never
opens a page that does not exist.
"""

import os
import re

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyside6")
pytest.importorskip("PySide6.QtWidgets")

from interface.gui import help as help_pages  # noqa: E402
from interface.gui.results import RESULT_VIEWS  # noqa: E402

LINK = re.compile(r"\]\(([^)\s]+)\)")


def pages():
    return [help_pages.help_path(topic, language)
            for topic in help_pages.TOPICS for language in help_pages.HELP_LANGUAGES]


def test_every_topic_has_a_page_in_every_language():
    missing = [str(path) for path in pages() if not path.is_file()]
    assert not missing
    files = {p.relative_to(help_pages.HELP_DIR).as_posix()
             for p in help_pages.HELP_DIR.glob("*/*.md")}
    assert files == {p.relative_to(help_pages.HELP_DIR).as_posix() for p in pages()}


@pytest.mark.parametrize("path", pages(), ids=lambda p: f"{p.parent.name}/{p.name}")
def test_links_of_a_page_lead_to_files(path):
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# ")
    for target in LINK.findall(text):
        if target.startswith(("http://", "https://")):
            assert target.startswith(help_pages.REPOSITORY)
            continue
        assert (path.parent / target.split("#")[0]).resolve().is_file(), target


def test_each_page_links_to_its_other_language():
    for topic in help_pages.TOPICS:
        en = help_pages.help_path(topic, "en").read_text(encoding="utf-8")
        fr = help_pages.help_path(topic, "fr").read_text(encoding="utf-8")
        assert f"(../fr/{topic}.md)" in en and f"(../en/{topic}.md)" in fr


def test_every_result_has_a_help_page():
    for view in RESULT_VIEWS.values():
        assert view.help in help_pages.TOPICS, view.key
    assert RESULT_VIEWS["smith"].help == "smith_chart"


def test_help_addresses():
    assert help_pages.help_url("smith_chart", "fr") == (
        "https://github.com/FahdilOuro/harmolab/blob/"
        f"{help_pages.HELP_BRANCH}/interface/help/fr/smith_chart.md")
    assert help_pages.help_url("index", "de").endswith("/interface/help/en/index.md")
    assert help_pages.issues_url() == "https://github.com/FahdilOuro/harmolab/issues"
    with pytest.raises(ValueError, match="Unknown help topic"):
        help_pages.help_url("nothing")
