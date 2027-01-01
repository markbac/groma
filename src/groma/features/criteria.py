"""
groma.features.criteria
=========================
Suggested acceptance criteria built from a requirement's own statement (#439): its subject, condition, response and
any value with a unit. When nothing can be read from it, the suggestion is the Given / When / Then outline to fill in.
"""

from __future__ import annotations

import re
from typing import Any

_MODAL = re.compile(r"\b(?:shall|must|should|will)\b", re.I)
_LEADING = re.compile(r"^\s*(when|while|if|where|after|before|once|during)\b\s+(.+?),\s+(?:then\s+)?(.+)$", re.I | re.S)
_NO_COMMA = re.compile(r"^\s*(when|while|if|where|after|before|once|during)\b\s+(.+)\s((?:the|an?|each|every|all)\s+(?:\S+\s+){1,4}(?:shall|must|should|will)\b.+)$", re.I | re.S)
_TRAILING = re.compile(r"^(.+?)\s+(when|while|if|after|before|once|during|unless)\s+(.+)$", re.I | re.S)
_LIMIT = (r"within|at least|at most|no more than|no less than|not more than|not less than|less than|more than|fewer than|"
          r"up to|under|over|below|above|exactly|at|for|every|to|of|from|in")
_UNIT = (r"%|°\s?[CF]|[µμ]?[a-zA-ZΩ]{1,3}(?:/[a-zA-Z]{1,3})?\b|(?:milli|micro)?seconds?|minutes?|hours?|days?|weeks?|months?|years?|"
         r"met(?:re|er)s?|percent|degrees?|volts?|amps?|watts?|bytes?|bits?|items?|times|users?|requests?|readings?|lumens?")
_VALUE = re.compile(rf"(?:\b(?P<limit>{_LIMIT})\s+)?(?P<value>[±<>≤≥]?\s?\d[\d ,.]*(?:\s?(?:to|-|and)\s?\d[\d,.]*)?\s?(?:{_UNIT})?)", re.I)
_STORY = re.compile(r"^\s*as an?\s+(.+?),\s*I want\s+(?:to\s+)?(.+?)(?:,?\s*so that\s+(.+?))?\.?\s*$", re.I | re.S)
_PLACEHOLDER = re.compile(r"(?:\.\.\.|…)\s*$")
_NOT_UNITS = {"and", "or", "of", "in", "to", "the", "a", "an", "is", "by", "on", "for", "at", "if", "as", "it", "its"}

OUTLINE = ("Given [the starting state]", "When [what happens]", "Then [the result that can be checked]")


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def _lower(text: str) -> str:
    """The first word in lower case, unless it is a name or an abbreviation (USB, FR-001)."""
    first = text.split(" ", 1)[0]
    return text if first[1:] != first[1:].lower() or len(first) == 1 and first != "A" else text[:1].lower() + text[1:]


def _present(response: str, plural: bool) -> str:
    """"report the room" as "reports the room"; "not be lost" as "is not lost"."""
    negative = re.match(r"(?:not|never)\s+(.+)$", response, re.I | re.S)
    if negative:
        rest = negative.group(1)
        if re.match(r"be\b", rest, re.I):
            return f"{'are' if plural else 'is'} not{rest[2:]}"
        return f"{'do' if plural else 'does'} not {rest}"
    words = response.split(" ")
    at = next((i for i, w in enumerate(words) if not w.lower().endswith("ly") and w.lower() not in ("also", "only", "always")), 0)
    verb = words[at]
    if verb.lower() == "be":
        words[at] = "are" if plural else "is"
    elif verb.lower() == "have":
        words[at] = "have" if plural else "has"
    elif not plural:
        if re.search(r"(?:s|x|z|ch|sh|o)$", verb):
            words[at] = verb + "es"
        elif re.search(r"[^aeiou]y$", verb):
            words[at] = verb[:-1] + "ies"
        else:
            words[at] = verb + "s"
    return " ".join(words)


def _value(text: str) -> str:
    """The first value in ``text`` with its limit word, such as "within 2 seconds"; empty when there is none."""
    for m in _VALUE.finditer(text):
        before = text[:m.start("value")]
        if re.search(r"[\w-]$", before):      # a number inside a name: FR-001, USB3, ADR 4 is left to the reader
            continue
        value = m["value"].strip(" ,.")
        last = value.split()[-1].lower()
        if last in _NOT_UNITS:
            value = value[: -len(last)].strip(" ,.")
        return " ".join(p for p in ((m["limit"] or "").lower(), value) if p)
    return ""


def _statement(title: str, description: str) -> str:
    """The sentence that states the requirement, or "" when the text is still the one a new item starts with."""
    text = re.sub(r"```.*?```", " ", description or "", flags=re.S)
    text = re.sub(r"\s+", " ", text).strip()
    if not text or _PLACEHOLDER.search(text) and len(text) < 40:
        return ""
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text):
        if _MODAL.search(sentence):
            return sentence.strip().rstrip(".")
    return ""


def suggest(title: str, description: str, req_type: str = "functional") -> list[dict[str, Any]]:
    """Scenarios to accept one by one: ``id``, ``scenario_title``, ``given``, ``when``, ``then`` and the full ``text``."""
    out: list[dict[str, Any]] = []

    def add(name: str, given: str, when: str, then: str) -> None:
        out.append({"id": f"AC-{len(out) + 1:03d}", "scenario_title": name, "given": given, "when": when, "then": then,
                    "text": f"Given {given}\nWhen {when}\nThen {then}"})

    story = _STORY.match(re.sub(r"\s+", " ", description or ""))
    if story:
        who, want, why = (g.strip() if g else "" for g in story.groups())
        add("The story is met", f"I am {'an' if re.match(r'[aeiou](?!ser|ni|se)', who, re.I) else 'a'} {who}", f"I {want}" if not want.startswith("the ") else want,
            why or "[the result I can see]")
        return out

    sentence = _statement(title, description)
    if not sentence:
        value = _value(title or "")
        if value:
            add("The value is met", "[the conditions of the test]", f"\"{title.strip()}\" is tested", f"the result is {value}")
            return out
        given, when, then = (part.split(" ", 1)[1] for part in OUTLINE)
        add("Outline", given, when, then)
        return out

    condition, word = "", ""
    lead = _LEADING.match(sentence)
    if not (lead and _MODAL.search(lead.group(3))):
        lead = _NO_COMMA.match(sentence)
    main = sentence
    if lead and _MODAL.search(lead.group(3)):
        word, condition, main = lead.group(1).lower(), lead.group(2).strip(), lead.group(3).strip()
    subject, response = (part.strip(" ,") for part in _MODAL.split(main, maxsplit=1))
    if not condition:
        trail = _TRAILING.match(response)
        if trail:
            response, word, condition = trail.group(1).strip(" ,"), trail.group(2).lower(), trail.group(3).strip()
    subject = _lower(subject) or "the system"
    plural = bool(re.search(r"(?<!s)s$", subject)) and not re.match(r"an?\b|each\b|every\b", subject)
    then = f"{subject} {_present(response, plural)}"
    be = "are" if plural else "is"
    value = _value(response)
    response = re.sub(r"\s+only$", "", response)

    state = word in ("while", "where", "during")
    given = (f"it is during {condition}" if word == "during" else condition) if state else f"{subject} {be} in normal use"
    if condition and not state:
        when = f"it is {word} {condition}" if word in ("before", "unless") else condition
    elif req_type in ("constraint", "physical"):
        given, when = f"a finished example of {subject}", "it is inspected"
    else:
        when = "[what starts it]"
    add("The stated behaviour", given, when, then)

    if value:
        add("At the limit", given, f"{when} and the result is measured" if condition and not state else "the result is measured",
            f"it is {value}")
    if condition and word != "unless" and not value and not re.match(r"(?:not|never)\b", response, re.I):
        add("The condition is not met", f"{subject} {be} in normal use", f"this is not the case: {condition}",
            f"{subject} {'do' if plural else 'does'} not {response}")
    if req_type in ("safety", "security") and len(out) < 3:
        add("Something goes wrong", f"a fault or misuse that affects {subject}", "it happens", f"{then}, or the failure is reported")
    return out
