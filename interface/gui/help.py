"""Help: the Markdown pages of interface/help/<language>/, read on GitHub.

The window opens them in the browser: Help > HarmoLab help (F1) gives the page
of what is shown or selected (the Smith chart when it is on screen, the ports
when a port is selected, ...), the "?" button of the Result tool bar the page
of that result. A page exists in English (en) and French (fr); the page of the
interface's language is opened.

The links point to HELP_BRANCH of the GitHub repository: the pages must have
been pushed there. Set it to "main" once the interface is merged.
"""

from __future__ import annotations

from pathlib import Path

REPOSITORY = "https://github.com/FahdilOuro/harmolab"
HELP_BRANCH = "feature/interface"
HELP_DIR = Path(__file__).resolve().parents[1] / "help"   # interface/help
HELP_LANGUAGES = ("en", "fr")

# Every page, by topic: interface/help/<language>/<topic>.md
TOPICS = (
    "index",            # contents, first steps
    "getting_started",  # project, mesh, units
    "ports",
    "study",
    "surface_current",
    "far_field",
    "s11",
    "input_impedance",
    "smith_chart",
    "plot_tools",       # mouse, markers, lines, imported curves, Touchstone
)


def help_path(topic: str = "index", language: str = "en") -> Path:
    """The file of the page `topic` in `language` (English if not a help language)."""
    if topic not in TOPICS:
        raise ValueError(f"Unknown help topic {topic!r}; available: {', '.join(TOPICS)}")
    if language not in HELP_LANGUAGES:
        language = "en"
    return HELP_DIR / language / f"{topic}.md"


def help_url(topic: str = "index", language: str = "en") -> str:
    """Address of the page `topic` in `language` on GitHub."""
    relative = help_path(topic, language).relative_to(HELP_DIR.parents[1]).as_posix()
    return f"{REPOSITORY}/blob/{HELP_BRANCH}/{relative}"


def issues_url() -> str:
    """Where to report a problem."""
    return f"{REPOSITORY}/issues"
