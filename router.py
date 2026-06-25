WEB_KEYWORDS = [
    "link",
    "url",
    "website",
    "github",
    "repository",
    "repo",
    "download",
    "homepage",
    "doi",
]

HYBRID_KEYWORDS = [
    "dataset link",
    "dataset download",
    "github repository",
    "project page",
    "source code",
    "official implementation",
]


def route_question(
    question: str
):

    q = question.lower()

    for keyword in HYBRID_KEYWORDS:

        if keyword in q:
            return "hybrid"

    for keyword in WEB_KEYWORDS:

        if keyword in q:
            return "web"

    return "rag"
