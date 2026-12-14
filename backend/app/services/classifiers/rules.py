"""Reply categories by phrases, in Portuguese, English, Spanish and French.

Phrases, not loose words: a confirmation that links to "how we conduct
interviews" is not an invitation. Rules miss irony and odd wording ("unfortunately
Monday doesn't work, how about Tuesday?"), which is why the app only suggests.
"""

import re
import unicodedata

from app.domain import EmailCategory
from app.services.classifiers import Classification

# A scheduling link is an invitation, whatever else the text says.
_SCHEDULING = [
    r"calendly\.com/",
    r"cal\.com/",
    r"goodtime\.io/",
    r"meetings\.hubspot\.com/",
    r"calendar\.app\.google/",
]

_REJECTION = [
    # en
    r"unfortunately",
    r"we regret",
    r"regret to inform",
    r"regret that we",
    r"not (?:be )?moving forward",
    r"unable to (?:move forward|proceed)",
    r"(?:not|won't) be (?:proceeding|progressing|advancing)",
    r"will not be (?:proceeding|progressing|advancing)",
    r"decided (?:not to|to move forward with other|to pursue other)",
    r"(?:pursue|move forward with) other candidates",
    r"has been declined",
    r"no longer (?:under consideration|being considered)",
    # "If you are not selected..." is in many confirmations: only the statement counts.
    r"(?:you|have|has|were|was) not been selected",
    r"you were not selected",
    # pt
    r"infelizmente",
    r"n[aã]o seguiremos",
    r"n[aã]o (?:vamos|iremos) (?:seguir|avan[cç]ar|prosseguir)",
    r"n[aã]o foi selecionad",
    r"(?:optamos|decidimos) (?:por )?(?:seguir|prosseguir|avan[cç]ar) com outr",
    r"outros? candidat\w+ (?:cujo|com perfil|mais alinhad)",
    r"agradecemos (?:a )?sua disponibilidade e comprometimento",
    r"considerado em (?:futuras|pr[oó]ximas) oportunidades",
    r"encerramos (?:a sua|sua) participa[cç][aã]o",
    # es
    r"lamentablemente",
    r"no (?:continuaremos|seguiremos|avanzaremos)",
    r"otros candidatos",
    r"decidimos (?:avanzar|continuar|seguir) con (?:otros? )?candidat",
    # fr
    r"malheureusement",
    r"pas donner suite",
    r"ne donnerons pas suite",
    r"(?:pas|non) (?:été )?retenue?",
]

_INTERVIEW = [
    # en
    r"invite you (?:to|for) (?:an? )?(?:interview|call|chat|conversation)",
    r"(?:schedule|book|set up) (?:an? |the )?(?:interview|call|time|meeting|chat)",
    r"(?:your|share your|send (?:me|us) your) availability",
    r"phone screen",
    r"interview (?:invitation|invite|request)",
    r"next step (?:is|will be) an? (?:interview|call)",
    # pt
    r"convid\w+ (?:para|a) (?:uma )?(?:entrevista|conversa|bate-papo)",
    r"convite para (?:a )?entrevista",
    r"agendar (?:uma |a |sua )?(?:entrevista|conversa|call|reuni[aã]o)",
    r"(?:sua|qual a sua|informe sua) disponibilidade",
    r"entrevista (?:agendada|marcada|com o time|com a equipe)",
    # es
    r"(?:programar|agendar|coordinar) una entrevista",
    r"tu disponibilidad",
    # fr
    r"(?:planifier|fixer|organiser) un entretien",
    r"vos disponibilit[ée]s",
]

_ASSESSMENT = [
    r"assessment",
    r"take[- ]home",
    r"coding (?:challenge|exercise|test)",
    r"technical (?:challenge|exercise|test)",
    r"case study",
    r"hackerrank|codility|testgorilla|coderbyte|codesignal",
    r"desafio t[eé]cnico",
    r"teste (?:t[eé]cnico|online|de (?:perfil|l[oó]gica|conhecimento))",
    r"case t[eé]cnico",
    r"prueba t[eé]cnica",
    r"desaf[ií]o t[eé]cnico",
    r"test technique",
]

_RECEIVED = [
    # en
    r"received your application",
    r"application (?:has been |was )?received",
    r"thanks? (?:you )?for (?:applying|your application)",
    r"thanks? (?:you )?for your [\w-]+ application",
    r"your application (?:is in|was sent|has been submitted)",
    r"application (?:submitted|confirmation)",
    # pt
    r"recebemos (?:a |o )?(?:sua |seu )?(?:candidatura|curr[ií]culo|inscri[cç][aã]o)",
    r"candidatura (?:efetuada|enviada|confirmada|est[aá] confirmada|realizada)",
    r"inscri[cç][aã]o .{0,60}(?:recebida|confirmada)",
    r"obrigad[oa] por se candidatar",
    # es
    r"hemos recibido (?:tu|su) (?:postulaci[oó]n|candidatura|solicitud)",
    r"gracias por (?:postularte|tu postulaci[oó]n|aplicar)",
    # fr
    r"nous avons bien re[cç]u (?:votre|ta) candidature",
    r"merci (?:pour votre candidature|d'avoir postul[ée])",
]


def _compile(patterns: list[str]) -> list[re.Pattern[str]]:
    return [re.compile(p) for p in patterns]


# Checked in this order: the first group with a match decides.
_ORDER = [
    (EmailCategory.INTERVIEW, _compile(_SCHEDULING)),
    (EmailCategory.REJECTION, _compile(_REJECTION)),
    (EmailCategory.INTERVIEW, _compile(_INTERVIEW)),
    (EmailCategory.ASSESSMENT, _compile(_ASSESSMENT)),
    (EmailCategory.RECEIVED, _compile(_RECEIVED)),
]


def normalize(text: str) -> str:
    """Lower case, typographic quotes made plain, whitespace collapsed."""
    text = unicodedata.normalize("NFC", text).lower()
    text = text.replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", text)


class RulesClassifier:
    def classify(self, subject: str, text: str) -> Classification:
        haystack = normalize(f"{subject}\n{text}")
        for category, patterns in _ORDER:
            for pattern in patterns:
                found = pattern.search(haystack)
                if found:
                    return Classification(category, found.group(0))
        return Classification(EmailCategory.OTHER, None)
