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


# Brazilian states (names and two-letter codes) and the cities job alerts name most,
# for alert jobs that carry only a place: "Campinas", "Brasília, DF", "Ancaster".
_BRAZIL = """
    brasil|brazil|acre|alagoas|amapá|amazonas|bahia|ceará|distrito federal|espírito santo|
    goiás|maranhão|mato grosso|mato grosso do sul|minas gerais|pará|paraíba|paraná|
    pernambuco|piauí|rio de janeiro|rio grande do norte|rio grande do sul|rondônia|roraima|
    santa catarina|são paulo|sergipe|tocantins|
    ac|al|ap|am|ba|ce|df|es|go|ma|mt|ms|mg|pa|pb|pr|pe|pi|rj|rn|rs|ro|rr|sc|sp|se|to|
    rio branco|maceió|macapá|manaus|salvador|fortaleza|brasília|vitória|goiânia|são luís|
    cuiabá|campo grande|belo horizonte|belém|joão pessoa|curitiba|recife|teresina|natal|
    porto alegre|porto velho|boa vista|florianópolis|aracaju|palmas|campinas|guarulhos|
    santos|são bernardo do campo|santo andré|osasco|barueri|sorocaba|ribeirão preto|
    são josé dos campos|jundiaí|piracicaba|bauru|londrina|maringá|joinville|blumenau|
    caxias do sul|pelotas|uberlândia|juiz de fora|contagem|niterói|duque de caxias|
    nova iguaçu|feira de santana|campina grande|caruaru|olinda|jaboatão dos guararapes|
    vila velha|serra|cariacica|anápolis|aparecida de goiânia|itajaí|chapecó|cascavel|
    foz do iguaçu|ponta grossa|são carlos|são josé|taubaté|alphaville|tamboré|
    são josé do rio preto|indaiatuba|valinhos|hortolândia|sumaré|americana|limeira
    """
BRAZIL_PLACES = frozenset(re.split(r"\s*\|\s*", _BRAZIL.strip()))


def place_is_known(location: str, accepted_regions: list[str]) -> bool:
    """True when the location is in Brazil, an accepted region or leaves the country open."""
    places = split_places(location)
    if not places:
        return False
    for place in places:
        if place in BRAZIL_PLACES or any(word in place for word in OPEN_PLACES):
            return True
        if any(names([place], region) for region in ["brasil", "brazil", *accepted_regions]):
            return True
    return False
