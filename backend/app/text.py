"""Plain-text helpers shared by sources and triage."""

import re

from bs4 import BeautifulSoup

_BLOCK_TAGS = ["p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "ul", "ol"]


def html_to_text(html: str) -> str:
    """HTML to text with one line per paragraph or list item, so triage can read sections."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(_BLOCK_TAGS):
        tag.insert_before("\n")
        tag.insert_after("\n")
    for item in soup.find_all("li"):
        item.insert(0, "- ")
    text = soup.get_text()
    lines = [re.sub(r"[ \t\xa0]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


# Short, frequent words per language. Counting them is enough to tell
# English and Portuguese apart from Spanish, French or German job ads.
_STOPWORDS = {
    "en": {"the", "and", "you", "with", "for", "our", "will", "are", "your", "this", "of", "to"},
    "pt": {"de", "e", "para", "com", "uma", "você", "na", "no", "dos", "das", "não", "em", "ao"},
    "es": {
        "y",
        "para",
        "con",
        "una",
        "usted",
        "los",
        "las",
        "del",
        "en",
        "el",
        "tu",
        "experiencia",
    },
    "fr": {"et", "pour", "avec", "une", "vous", "les", "des", "du", "nous", "est", "dans"},
    "de": {"und", "für", "mit", "eine", "sie", "wir", "der", "die", "das", "ist", "bei"},
}


def detect_language(text: str) -> str | None:
    """Best guess among en, pt, es, fr, de; None when the text is too short to tell."""
    words = re.findall(r"[a-zà-ÿ]+", text.lower())
    if len(words) < 20:
        return None
    scores = {lang: sum(w in stop for w in words) for lang, stop in _STOPWORDS.items()}
    best = max(scores, key=lambda lang: scores[lang])
    return best if scores[best] > 0 else None
