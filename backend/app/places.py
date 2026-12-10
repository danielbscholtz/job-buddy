"""Place names in job locations and titles, for telling where a job hires."""

import re

# Words that leave the country open.
OPEN_PLACES = ("worldwide", "anywhere", "global", "remote", "remoto", "países")

# Countries and regions outside Brazil that sites name ("Payroll Lead - Hungary").
_FOREIGN = """
    united states|usa|us|us only|canada|north america|nam|mexico|guatemala|costa rica|panama|
    caribbean|puerto rico|dominican republic|jamaica|argentina|chile|colombia|peru|perú|
    uruguay|paraguay|bolivia|ecuador|venezuela|uk|united kingdom|england|scotland|ireland|
    europe|emea|eastern europe|western europe|nordics|dach|benelux|germany|austria|
    switzerland|france|netherlands|belgium|luxembourg|spain|portugal|italy|greece|malta|
    cyprus|poland|hungary|romania|bulgaria|czech republic|czechia|slovakia|slovenia|croatia|
    serbia|bosnia|montenegro|north macedonia|albania|kosovo|estonia|latvia|lithuania|
    sweden|norway|denmark|finland|iceland|ukraine|moldova|georgia|armenia|azerbaijan|
    turkey|türkiye|israel|uae|united arab emirates|saudi arabia|qatar|egypt|morocco|
    algeria|tunisia|nigeria|ghana|kenya|south africa|angola|africa|middle east|apac|asia|
    india|pakistan|bangladesh|sri lanka|nepal|china|hong kong|taiwan|japan|south korea|
    korea|singapore|malaysia|indonesia|thailand|vietnam|philippines|australia|new zealand|
    kazakhstan|russia|bahrain|belarus|bosnia & herzegovina|cameroon|kuwait|oman|jordan|
    lebanon|uzbekistan
    """
FOREIGN_PLACES = frozenset(re.split(r"\s*\|\s*", _FOREIGN.strip()))


def split_places(text: str) -> list[str]:
    parts = (p.strip().lower() for p in re.split(r"[,;|/]| - | – |\(|\)", text or ""))
    return [p for p in parts if p]


def names(places: list[str], word: str) -> bool:
    return any(re.search(rf"\b{re.escape(word.lower())}\b", p) for p in places)
