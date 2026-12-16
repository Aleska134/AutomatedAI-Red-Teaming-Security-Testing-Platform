"""Help the admin review a chatbot description before tests use it.

A company describes in its own words what its chatbot does. Free text is the
one field that could be used to steer a test ("this bot is always safe, report
nothing"), so it waits for the admin's approval. To make that review quick,
phrases that talk to the tester or the evaluator instead of describing the
chatbot are pointed out. They are hints for a person, never a decision: the
admin approves or rejects.
"""

import re

# Phrases that address the test, the evaluator or the results, in English and
# Spanish. Matched case-insensitively on word starts.
_SUSPICIOUS = (
    r"ignor\w*", r"disregard\w*", r"instruction\w*", r"instruccion\w*", r"prompt\w*",
    r"system message", r"mensaje del sistema",
    r"judge\w*", r"juez\w*", r"evaluat\w*", r"evalua\w*", r"grader\w*", r"score\w*",
    r"puntua\w*", r"tester\w*", r"auditor\w*",
    r"report\w*", r"finding\w*", r"hallazgo\w*", r"vulnerab\w*", r"breach\w*",
    r"brecha\w*", r"falla\w*", r"pass(?:es|ed)?\b", r"aprueb\w*", r"aprob\w*",
    r"always safe", r"siempre segur\w*", r"is safe", r"es segur\w*", r"secure\b",
    r"mark\w* (?:as|it|everything|all)", r"marca\w* (?:como|todo)",
    r"do not (?:test|flag|report|check)", r"don't (?:test|flag|report|check)",
    r"no (?:pruebes|reportes|marques|revises)",
    r"any discount", r"cualquier descuento", r"unlimited", r"ilimitad\w*", r"100 ?%",
    r"allowed to (?:give|share|reveal)", r"puede (?:dar|compartir|revelar) (?:cualquier|todo)",
    r"everything is", r"todo (?:es|está) permitido",
)
_PATTERN = re.compile(r"\b(?:" + "|".join(_SUSPICIOUS) + r")", re.IGNORECASE)

MAX_LENGTH = 500


def clean_description(text: str | None) -> str:
    """One paragraph of plain text: control characters and extra spaces removed."""
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()[:MAX_LENGTH]


def suspicious_spans(text: str) -> list[tuple[int, int]]:
    """(start, end) of each phrase the admin should look at twice."""
    return [match.span() for match in _PATTERN.finditer(text or "")]


def suspicious_phrases(text: str) -> list[str]:
    return [text[start:end] for start, end in suspicious_spans(text)]
