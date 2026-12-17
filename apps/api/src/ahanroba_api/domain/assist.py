import hashlib
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

ASSIST = "assist"
CLASSIFY = "classify"
PRODUCT = "ahanroba"
TASKS = ("summarize", "classify", "suggest", "explain", "draft")
TONES = ("neutral", "good", "warn", "risk")
CONTEXT_BYTES = 16_000
HEADLINE = 160
POINT = 240
POINTS = 5
RATIONALE = 240
ACTIONS = 3
ACTION_LABEL = 60
ACTION_PROMPT = 300
DRAFT = 4000
FACT = 80
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
GROUPED = re.compile(r"\d{1,3}(?:,\d{3})+")
WORDS = re.compile(r"[_.\-\s]+")
TONE_PREFIX = re.compile(r"^(?:good|warn|warning|risk|neutral)\s*[:\-–—]\s+", re.IGNORECASE)
NUMBER_PROBLEM = "a number that is not in what the page shows"
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?:\+98|0098|0)9\d{2}[\s-]?\d{3}[\s-]?\d{4}\b")


@dataclass(slots=True)
class Masker:
    tokens: dict[str, str] = field(default_factory=dict)

    def mask(self, text: str) -> str:
        known = {value: token for token, value in self.tokens.items()}

        def swap(kind: str, match: re.Match[str]) -> str:
            value = match.group(0)
            if value not in known:
                known[value] = f"[{kind}_{len(self.tokens) + 1}]"
                self.tokens[known[value]] = value
            return known[value]

        masked = EMAIL.sub(lambda m: swap("EMAIL", m), text)
        return PHONE.sub(lambda m: swap("PHONE", m), masked)

    def unmask(self, value: Any) -> Any:
        if not self.tokens:
            return value
        if isinstance(value, str):
            for token, original in self.tokens.items():
                value = value.replace(token, original)
            return value
        if isinstance(value, list):
            return [self.unmask(item) for item in value]
        if isinstance(value, dict):
            return {key: self.unmask(item) for key, item in value.items()}
        return value


def one_line(value: Any) -> str:
    return " ".join(str(value or "").split())


def canonical(payload: Any) -> str:
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str
    )


def fingerprint(kind: str, request: dict[str, Any]) -> str:
    kept = {key: value for key, value in request.items() if key != "refresh"}
    return hashlib.sha256(f"{kind}|{canonical(kept)}".encode()).hexdigest()


def context_bytes(context: Any) -> int:
    return len(json.dumps(context or {}, ensure_ascii=False, separators=(",", ":")).encode())


def canon(token: str) -> str:
    plain = token.replace(",", "") if GROUPED.fullmatch(token) else token.replace(",", ".")
    try:
        return format(Decimal(plain).normalize(), "f")
    except InvalidOperation:
        return plain


def numbers_in(text: str) -> set[str]:
    spaced = text.translate(DIGITS).replace("٬", ",").replace("٫", ".")
    return {canon(token) for token in NUMBER.findall(spaced)}


def _lengths(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for inner in value.values():
            found |= _lengths(inner)
    elif isinstance(value, list):
        found.add(str(len(value)))
        for inner in value:
            found |= _lengths(inner)
    return found


def _shares(numbers: set[str]) -> set[str]:
    found: set[str] = set()
    for number in numbers:
        try:
            value = Decimal(number)
        except InvalidOperation:
            continue
        if 0 < value < 1:
            found.add(format((value * 100).normalize(), "f"))
            found.add(format((value * 100).quantize(Decimal(1)).normalize(), "f"))
    return found


def grounds(*parts: Any) -> set[str]:
    numbers: set[str] = set()
    for part in parts:
        if part is None:
            continue
        text = part if isinstance(part, str) else json.dumps(part, ensure_ascii=False, default=str)
        numbers |= numbers_in(text)
        numbers |= _lengths(part)
    return numbers | _shares(numbers)


def supported(text: str, allowed: set[str]) -> bool:
    return numbers_in(text) <= allowed


def is_number_problem(problems: list[str]) -> bool:
    return any(NUMBER_PROBLEM in problem for problem in problems)


def label_lines(labels: list[dict[str, Any]]) -> str:
    return "\n".join(
        f"- {label['value']}: {one_line(label.get('description')) or 'no description'}"
        for label in labels
    )


def surface_words(surface: Any) -> str:
    return WORDS.sub(" ", str(surface or "")).strip()


def assist_variables(request: dict[str, Any], masker: Masker, repair: str) -> dict[str, Any]:
    labels = list(request.get("labels") or [])
    context = json.dumps(request.get("context") or {}, ensure_ascii=False, default=str)
    return {
        "surface": surface_words(request.get("surface")),
        "task": str(request.get("task")),
        "title": masker.mask(one_line(request.get("title"))),
        "instruction": masker.mask(one_line(request.get("instruction"))),
        "labels": label_lines(labels) if request.get("task") == "classify" else "",
        "context": masker.mask(context),
        "repair": repair,
    }


def classify_variables(request: dict[str, Any], masker: Masker, repair: str) -> dict[str, Any]:
    items = "\n".join(
        f"{n}. {masker.mask(one_line(item.get('text')))}"
        for n, item in enumerate(request.get("items") or [], start=1)
    )
    return {
        "surface": surface_words(request.get("surface")),
        "instruction": masker.mask(one_line(request.get("instruction"))),
        "labels": label_lines(list(request.get("labels") or [])),
        "items": items,
        "repair": repair,
    }


def _confidence(value: Any) -> float:
    try:
        number = float(value)
    except TypeError, ValueError:
        return 0.0
    if number != number:
        return 0.0
    return round(min(max(number, 0.0), 1.0), 3)


def shape_assist(request: dict[str, Any], raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    task = str(request.get("task"))
    labels = list(request.get("labels") or [])
    allowed = grounds(
        request.get("context"), request.get("title"), request.get("instruction"), labels
    )
    problems: list[str] = []
    headline = one_line(raw.get("headline"))[:HEADLINE]
    if not headline:
        problems.append("the headline is empty")
    elif not supported(headline, allowed):
        problems.append(f"the headline cites {NUMBER_PROBLEM}")
    offered = [p for p in raw.get("points") or [] if isinstance(p, dict)]
    points = []
    for point in offered:
        text = TONE_PREFIX.sub("", one_line(point.get("text")))[:POINT]
        if not text or not supported(text, allowed):
            continue
        tone = point.get("tone") if point.get("tone") in TONES else "neutral"
        points.append({"text": text, "tone": tone})
    if offered and not points:
        problems.append(f"every point cited {NUMBER_PROBLEM}")
    label = None
    if task == "classify":
        value = one_line(raw.get("label"))
        if value in {str(item["value"]) for item in labels}:
            rationale = one_line(raw.get("rationale"))[:RATIONALE]
            label = {
                "value": value,
                "confidence": _confidence(raw.get("confidence")),
                "rationale": rationale if supported(rationale, allowed) else "",
            }
    actions = []
    for action in raw.get("actions") or []:
        if not isinstance(action, dict):
            continue
        name = one_line(action.get("label"))[:ACTION_LABEL]
        prompt = one_line(action.get("prompt"))[:ACTION_PROMPT]
        if name and prompt and supported(f"{name} {prompt}", allowed):
            actions.append({"label": name, "prompt": prompt})
    draft = None
    if task == "draft":
        draft = str(raw.get("draft") or "").strip()[:DRAFT] or None
        if draft is None:
            problems.append("the draft is empty")
        elif not supported(draft, allowed):
            problems.append(f"the draft cites {NUMBER_PROBLEM}")
    body = {
        "task": task,
        "headline": headline,
        "points": points[:POINTS],
        "label": label,
        "actions": actions[:ACTIONS],
        "draft": draft,
    }
    return body, problems


def shape_classify(
    request: dict[str, Any], raw: dict[str, Any]
) -> tuple[dict[str, Any], list[str], bool]:
    items = list(request.get("items") or [])
    labels = list(request.get("labels") or [])
    values = {str(label["value"]) for label in labels}
    answers: dict[int, dict[str, Any]] = {}
    given = raw.get("items")
    for answer in given if isinstance(given, list) else []:
        if isinstance(answer, dict) and isinstance(answer.get("n"), int):
            answers.setdefault(int(answer["n"]), answer)
    shaped = []
    missing = 0
    for n, item in enumerate(items, start=1):
        answer = answers.get(n)
        if answer is None:
            missing += 1
            shaped.append({"id": item["id"], "label": None, "confidence": 0.0, "rationale": ""})
            continue
        value = one_line(answer.get("label"))
        chosen = value if value in values else None
        rationale = one_line(answer.get("rationale"))[:RATIONALE]
        allowed = grounds(item.get("text"), labels, request.get("instruction"))
        shaped.append(
            {
                "id": item["id"],
                "label": chosen,
                "confidence": _confidence(answer.get("confidence")) if chosen else 0.0,
                "rationale": rationale if supported(rationale, allowed) else "",
            }
        )
    problems = (
        [f"{missing} of the {len(items)} items are missing; return every n exactly once"]
        if missing
        else []
    )
    return {"items": shaped}, problems, missing < len(items)


def _humanized(key: str) -> str:
    words = WORDS.sub(" ", key).strip()
    return words[:1].upper() + words[1:]


def rules_assist(request: dict[str, Any]) -> dict[str, Any]:
    persian = request.get("locale") == "fa"
    headline = one_line(request.get("title")) or _humanized(str(request.get("surface") or ""))
    points = []
    context = request.get("context")
    for key, value in context.items() if isinstance(context, dict) else []:
        if isinstance(value, bool):
            shown = ("بله" if value else "خیر") if persian else ("yes" if value else "no")
        elif isinstance(value, (int, float)):
            shown = format(value, "g") if isinstance(value, float) else str(value)
        elif isinstance(value, str) and 0 < len(value.strip()) <= FACT:
            shown = one_line(value)
        else:
            continue
        points.append({"text": f"{_humanized(str(key))}: {shown}"[:POINT], "tone": "neutral"})
        if len(points) == POINTS:
            break
    return {
        "task": str(request.get("task")),
        "headline": headline[:HEADLINE],
        "points": points,
        "label": None,
        "actions": [],
        "draft": None,
    }


def rules_classify(request: dict[str, Any]) -> dict[str, Any]:
    return {
        "items": [
            {"id": item["id"], "label": None, "confidence": 0.0, "rationale": ""}
            for item in request.get("items") or []
        ]
    }
