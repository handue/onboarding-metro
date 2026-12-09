"""Ask-the-guides: answer a new hire's question from the company's own guide passages."""

from __future__ import annotations

import math
import re
from pathlib import Path

from rapidfuzz import fuzz

from pipeline.insights import _owner_for
from pipeline.llm import ModelUnreachableError
from pipeline.llm import generate as _default_generate
from pipeline.match import quote_match

_STOPWORDS = {
    "a",
    "an",
    "the",
    "and",
    "or",
    "of",
    "to",
    "in",
    "on",
    "for",
    "at",
    "by",
    "with",
    "from",
    "is",
    "are",
    "be",
    "do",
    "does",
    "i",
    "my",
    "me",
    "you",
    "your",
    "we",
    "our",
    "it",
    "this",
    "that",
    "what",
    "when",
    "where",
    "who",
    "how",
    "which",
    "can",
    "should",
    "need",
    "have",
    "has",
    "will",
    "please",
    "about",
    # Fix 1: additional stopwords
    "get",
    "got",
    "set",
    "up",
    "company",
    "many",
    "much",
    "long",
    "did",
    "any",
    "there",
    "if",
    "as",
    "so",
    "just",
    "also",
    "its",
    "im",
    "them",
    "their",
    "they",
    "than",
    "then",
    "into",
    "out",
    "not",
    "no",
    "yes",
    "all",
    "each",
    "per",
    "via",
    "would",
    "could",
    "may",
    "must",
    "know",
    "want",
    "like",
}

# Synonym groups: each key maps to its synonyms. Keys are matched on tokens, not raw text.
# A token is grounded if any member of its synonym group appears in the passages.
_SYNONYMS: dict[str, list[str]] = {
    "time off": ["pto", "vacation"],
    "vacation": ["pto", "time off"],
    "vacations": ["pto", "time off"],
    "pto": ["vacation", "time off"],
    "expense": ["reimbursement", "stipend"],
    "expenses": ["reimbursement", "stipend"],
    "reimburse": ["reimbursement", "stipend"],
    "reimbursed": ["reimbursement", "stipend"],
    "health insurance": ["benefits", "medical", "enrollment"],
    "insurance": ["benefits", "medical", "enrollment"],
    "sign up": ["enrollment", "enroll"],
    "2fa": ["two-factor", "authentication"],
    "two-factor": ["2fa"],
    "wifi": ["network", "wi-fi"],
    "payday": ["payroll", "paycheck"],
    "laptop": ["equipment", "device"],
    "laptops": ["equipment", "device"],
    "quit": ["offboarding"],
    "leave the company": ["offboarding"],
    "keep": ["kept"],
    "kept": ["keep"],
    "glasses": ["lens", "frame", "vision"],
    "mouse": ["accessories"],
    "keyboard": ["accessories"],
}

_NEG_RE = re.compile(
    r"\b(not|no|never|cannot|can't|don't|doesn't|won't|isn't|aren't)\b", re.IGNORECASE
)

# Everyday words that are never checked in the grounded-words test (after tokens()).
# These are so common they add noise without adding signal.
_GROUNDED_SKIP = {
    "first",
    "day",
    "days",
    "week",
    "weeks",
    "year",
    "years",
    "time",
    "keep",
    "kept",
    "bring",
    "leave",
    "cover",
    "take",
    "start",
    "work",
    "use",
    "new",
    "need",
    "get",
    # Question words about timing and rules that the guides phrase differently
    # ("due" vs "by the end of your first week").
    "due",
    "deadl",
    "requi",
    "allow",
    "long",
    "much",
}

# Owner fallback hints: compared against lowercase whole words of the question.
# IT: password/wifi/laptop/vpn/network/email/phishing/helpdesk/account/access/software/
#     okta/github/slack/device/computer/security/badge/printer/print/tailscale/
#     internal/services/monitor
# Buddy: buddy/lunch/social
# Manager: manager/1:1/goals
# else: HR
_OWNER_HINTS: dict[str, set[str]] = {
    "IT": {
        "password", "passwords", "wifi", "wi", "fi", "laptop", "laptops",
        "vpn", "network", "email", "phishing", "helpdesk", "account", "accounts",
        "access", "software", "okta", "github", "slack", "device", "devices",
        "computer", "security", "badge", "printer", "print", "tailscale",
        "internal", "services", "monitor",
    },
    "Buddy": {"buddy", "lunch", "social"},
    "Manager": {"manager", "1", "goals"},
}

_SYSTEM = (
    "You answer a new hire's questions using only the numbered passages from their "
    "company's onboarding guides. Never use outside knowledge."
)

_PROMPT_TEMPLATE = """\
Passages:
{passages}
Question: {question}

Reply with JSON: {{"found": true or false, "answer": "...", "source": <passage number>,
"quote": "..."}}
- Answer only when a passage states the answer directly. Do not guess, and do not \
stretch a rule about something else to fit the question. Otherwise set "found" to false \
and leave the other fields empty.
- "answer": at most three short sentences in plain words, speaking to the new hire as "you". \
Do not mention passages, passage numbers or file names. Answer only what the question asks; \
leave out nearby rules it did not ask about. Keep numbers and their words exactly as written.
- "quote": copy the one sentence from the chosen passage that states the answer, \
exactly, word for word.
- If a passage marked HR decision covers the question, follow it over any other passage."""


_CHECK_SYSTEM = "You fact-check a helper's answer against the company's guide. Be strict."

_CHECK_TEMPLATE = """\
Guide text:
"{text}"

Question: {question}
Helper's answer: "{answer}"

Is every claim in the answer stated in the guide text? A claim that applies the guide to \
something it does not mention (for example a "monitor cable" rule used for "a second monitor") \
is not stated. Answering with the guide's own words for what the question asks about (for example \
"frame/lens allowance" for glasses) is fine.
Reply with JSON: {{"supported": true or false}}"""

_CHECK_SCHEMA = {
    "type": "object",
    "properties": {"supported": {"type": "boolean"}},
    "required": ["supported"],
}


def _parse_obj(raw: str) -> dict | None:
    """Strip fences, extract first {...} block, parse JSON; return dict or None."""
    import json  # noqa: PLC0415

    # Strip ```json ... ``` or ``` ... ``` fences
    text = re.sub(r"^```[a-zA-Z]*\n?", "", raw.strip())
    text = re.sub(r"\n?```$", "", text.strip())
    # Find first {...} block
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group())
        return obj if isinstance(obj, dict) else None
    except (ValueError, TypeError):
        return None


_SAME_SYSTEM = "You compare two rules from a company's guides. Be careful and literal."
_SAME_TEMPLATE = """\
Question from a new hire: {question}
Rule A: "{a}"
Rule B: "{b}"

Do Rule A and Rule B set different numbers for the same situation, so a new hire reading both \
would not know which one to follow? If they are about different situations (for example \
parental leave versus a 1-2 day absence), answer false.
Reply with JSON: {{"situation_a": "...", "situation_b": "...", "conflict": true or false}}"""
_SAME_SCHEMA = {
    "type": "object",
    "properties": {
        "situation_a": {"type": "string"},
        "situation_b": {"type": "string"},
        "conflict": {"type": "boolean"},
    },
    "required": ["situation_a", "situation_b", "conflict"],
}


def _same_situation(question: str, a: str, b: str, generate_fn) -> bool:
    """Ask the model whether two differing rules cover the same situation."""
    try:
        raw = generate_fn(
            _SAME_TEMPLATE.format(question=question, a=a, b=b),
            system=_SAME_SYSTEM,
            json_schema=_SAME_SCHEMA,
        )
    except Exception:  # noqa: BLE001 - a failed check must never break the answer
        return False
    obj = _parse_obj(raw)
    return bool(obj) and obj.get("conflict") is True


def _supported(question: str, text: str, answer_text: str, generate_fn) -> bool:
    """Ask the model whether the passage states everything in the answer."""
    raw = generate_fn(
        _CHECK_TEMPLATE.format(text=text, question=question, answer=answer_text),
        system=_CHECK_SYSTEM,
        json_schema=_CHECK_SCHEMA,
    )
    obj = _parse_obj(raw)
    if obj is None:
        return False
    return obj.get("supported") is True


# A source reference target: passage(s) with optional number, a *.pdf file, page N, or the guide(s).
_SOURCE_REF = (
    r"(?:the\s+)?(?:passages?\s*\d*|[\w.\-]+\.pdf(?:\s*,\s*page\s+\d+)?|page\s+\d+|guides?)"
)

# Mid-sentence: strip ", <connector> <source-ref> [rest-of-ref]" (preceded by a comma).
_MID_CONNECTOR_RE = re.compile(
    r",\s*\b(see|according\s+to|as\s+stated\s+in|as\s+noted\s+in|from)\s+"
    + _SOURCE_REF
    + r"[^.!?]*?(?=[,;.!?)]|$)",
    re.IGNORECASE,
)

# Parenthesised source ref: "(see X.pdf, page 2)" or "(from passage 1)".
_PAREN_SOURCE_RE = re.compile(
    r"\(\s*(?:see|from)\s+" + _SOURCE_REF + r"[^)]*\)",
    re.IGNORECASE,
)

# A sentence that IS PURELY a source cross-ref: connector + source + no comma after the source.
# "See passage 2 in X.pdf for more." or "From passage 3, more info." — both dropped.
# We detect: connector + source + optional non-comma content + end-of-sentence.
_PURE_SOURCE_SENTENCE_RE = re.compile(
    r"^\s*(see|according\s+to|as\s+stated\s+in|as\s+noted\s+in|from)\s+"
    + _SOURCE_REF
    + r"(?:[^,]*)[.!?]?\s*$",
    re.IGNORECASE,
)

# Leading connector followed by source-ref + comma: strip the prefix and keep what follows.
# Matches: "According to passage 1," or "As stated in the guide,"
_LEAD_STRIP_RE = re.compile(
    r"^\s*(according\s+to|as\s+stated\s+in|as\s+noted\s+in)\s+"
    + _SOURCE_REF
    + r"[^,]*,\s*",
    re.IGNORECASE,
)


def _tidy(text: str) -> str:
    """Drop source references and connectors; strip leading punctuation; capitalise."""
    # Remove [n] references
    text = re.sub(r"\s*\[\d+\]", "", text)
    # "HR decision" is our internal label for a settled conflict, not words from the guides
    text = re.sub(
        r",?\s*\b(?:as per|per|according to|following|based on)\s+(?:the\s+)?HR decision\b",
        "",
        text,
        flags=re.IGNORECASE,
    )
    # Remove mid-sentence connector phrases pointing at a source
    text = _MID_CONNECTOR_RE.sub("", text)
    # Remove parenthesised source references
    text = _PAREN_SOURCE_RE.sub("", text)
    # Remove empty / residual parens
    text = re.sub(r"\(\s*[,;.]?\s*\)", "", text)
    text = re.sub(r"\bfrom the passages\b", "", text, flags=re.IGNORECASE)

    text = text.strip()

    # Split sentences only where next char is uppercase (keeps "e.g." and "9 a.m." whole)
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)
    keep = []
    for s in sentences:
        s = s.strip()
        if not s:
            continue
        # Drop a sentence that is entirely a source cross-reference
        if _PURE_SOURCE_SENTENCE_RE.match(s):
            continue
        # Strip a leading "According to <source>," prefix when real content follows
        s = _LEAD_STRIP_RE.sub("", s)
        # Drop any sentence that still mentions "passage"
        if re.search(r"\bpassages?\b", s, re.IGNORECASE):
            continue
        # Strip leading ,;: and spaces left after connector removal
        s = re.sub(r"^[,;:\s]+", "", s)
        # Collapse a space before punctuation
        s = re.sub(r" +([.,!?])", r"\1", s)
        # Remove empty parens
        s = re.sub(r"\(\s*\)", "", s)
        s = s.strip()
        if s:
            # Capitalise the first letter
            s = s[0].upper() + s[1:]
            keep.append(s)
    return " ".join(keep[:3])


_HINT_QUOTE = (
    "Copy one sentence exactly, word for word, from the passage you choose,"
    " and set source to that passage's number."
)
_HINT_NUMBERS = "Use only numbers that appear in the passages."
_HINT_AMOUNT = (
    "Write every amount exactly as the passage does"
    ' (for example "3 days", not "3 business days").'
)
# Words that change what an amount means ("3 days" vs "3 business days").
_AMOUNT_QUALIFIERS = {"business", "working", "calendar", "consecutive", "paid", "unpaid"}
_HINT_GROUNDED = (
    "Your answer talks about something the passages do not mention."
    " If no passage states it, set found to false."
)
_HINT_SUPPORTED = "Say only what the passage states."

_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "found": {"type": "boolean"},
        "answer": {"type": "string"},
        "source": {"type": "integer"},
        "quote": {"type": "string"},
    },
    "required": ["found", "answer", "source", "quote"],
}


def load_guides(parsed_dir: Path) -> dict[str, list[dict]]:
    """Return doc filename -> page_texts for every *.json in parsed_dir (sorted)."""
    guides: dict[str, list[dict]] = {}
    for path in sorted(parsed_dir.glob("*.json")):
        try:
            import json  # noqa: PLC0415

            data = json.loads(path.read_text())
            guides[data["filename"]] = data["page_texts"]
        except Exception:
            pass
    return guides


def passages(guides: dict[str, list[dict]]) -> list[dict]:
    """Split each page into passages of at most 600 chars (hard-cut at 900)."""
    result: list[dict] = []
    for doc, page_texts in guides.items():
        for entry in page_texts:
            page = entry["page"]
            text = entry.get("text", "")

            # Split on blank lines; fall back to single newlines
            if "\n\n" in text:
                parts = re.split(r"\n\n+", text)
            else:
                parts = text.split("\n")

            # Merge consecutive paragraphs until adding the next would exceed 600 chars
            current = ""
            for part in parts:
                part = part.strip()
                if not part:
                    continue
                if current and len(current) + 1 + len(part) > 600:
                    _add_passage(result, doc, page, current)
                    current = part
                else:
                    current = (current + " " + part).strip() if current else part
            if current:
                _add_passage(result, doc, page, current)
    return result


def _add_passage(result: list[dict], doc: str, page: int, text: str) -> None:
    """Split blocks over 900 chars into chunks at the last space before 600."""
    while len(text) > 900:
        # Find last space before 600
        cut = text.rfind(" ", 0, 600)
        if cut == -1:
            cut = 600
        chunk = text[:cut]
        if len(chunk) >= 20:
            result.append({"doc": doc, "page": page, "text": chunk})
        text = text[cut:].lstrip()
    if len(text) >= 20:
        result.append({"doc": doc, "page": page, "text": text})


def tokens(text: str) -> list[str]:
    """Tokenise, remove stopwords, and stem with prefix (first 5 chars)."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    result = []
    for w in words:
        if w in _STOPWORDS:
            continue
        # Prefix stemming: words longer than 5 chars → first 5 chars
        if len(w) > 5:
            w = w[:5]
        result.append(w)
    return result


def _expand_synonyms(question: str) -> list[str]:
    """Return extra tokens from synonym expansion of the question.

    A synonym key matches when tokens(key) appears as a contiguous run inside tokens(question).
    """
    q_toks = tokens(question)
    extra: list[str] = []
    for phrase, syns in _SYNONYMS.items():
        phrase_toks = tokens(phrase)
        if not phrase_toks:
            continue
        # Check if phrase_toks appears as a contiguous subsequence in q_toks
        plen = len(phrase_toks)
        for i in range(len(q_toks) - plen + 1):
            if q_toks[i : i + plen] == phrase_toks:
                for syn in syns:
                    extra.extend(tokens(syn))
                break
    return extra


def _synonym_groups(question: str) -> list[frozenset[str]]:
    """Return synonym groups triggered by the question.

    Each group is a frozenset of stemmed tokens: the key's tokens plus all synonym tokens.
    A token is grounded if any member of its group appears in the passages.
    """
    q_toks = tokens(question)
    groups: list[frozenset[str]] = []
    for phrase, syns in _SYNONYMS.items():
        phrase_toks = tokens(phrase)
        if not phrase_toks:
            continue
        plen = len(phrase_toks)
        for i in range(len(q_toks) - plen + 1):
            if q_toks[i : i + plen] == phrase_toks:
                # Build the group: all tokens of the key + all synonym tokens
                group_toks: set[str] = set(phrase_toks)
                for syn in syns:
                    group_toks.update(tokens(syn))
                groups.append(frozenset(group_toks))
                break
    return groups


def retrieve(question: str, items: list[dict], k: int = 4) -> list[tuple[float, dict]]:
    """Score passages by TF-IDF against the question (with synonyms); return top-k."""
    n = len(items)
    if n == 0:
        return []

    # Build df table
    df: dict[str, int] = {}
    item_tokens: list[list[str]] = []
    for item in items:
        toks = tokens(item["text"])
        item_tokens.append(toks)
        for t in set(toks):
            df[t] = df.get(t, 0) + 1

    # Base question tokens
    base_q_tokens = list(dict.fromkeys(tokens(question)))
    # Synonym expansion: add synonym tokens (deduplicated, a passage token counted once)
    syn_tokens = _expand_synonyms(question)
    q_tokens = list(dict.fromkeys(base_q_tokens + syn_tokens))

    scored: list[tuple[float, int, dict]] = []
    for idx, item in enumerate(items):
        toks = item_tokens[idx]
        tf: dict[str, int] = {}
        for t in toks:
            tf[t] = tf.get(t, 0) + 1
        score = 0.0
        seen_q = set()
        for t in q_tokens:
            if t in seen_q:
                continue
            seen_q.add(t)
            if t in df:
                idf = math.log(1 + n / df[t])
                score += idf * min(tf.get(t, 0), 3)
        if score > 0:
            scored.append((score, idx, item))

    scored.sort(key=lambda x: (-x[0], x[1]))
    return [(s, item) for s, _, item in scored[:k]]


def _shared(station: dict, q_tokens: set[str]) -> set[str]:
    """Return tokens of station name + tasks that overlap with q_tokens."""
    name_and_tasks = station.get("name", "") + " " + " ".join(station.get("tasks", []))
    st_tokens = set(tokens(name_and_tasks))
    return st_tokens & q_tokens


def _owner_fallback(question: str) -> str:
    """Pick owner from question whole words using _OWNER_HINTS."""
    words = set(re.findall(r"[a-z0-9]+", question.lower()))
    for owner, hints in _OWNER_HINTS.items():
        if words & hints:
            return owner
    return "HR"


def hr_decisions(map_data: dict, question: str) -> tuple[list[dict], list[str]]:
    """Return HR-decision passages and ask_hr station names.

    Requires at least 2 shared tokens. Adds 'overrides' (losing quote) and 'wins' (winning quote).
    """
    q_tokens = set(tokens(question))
    decisions: list[dict] = []
    ask_hr_names: list[str] = []

    for station in map_data.get("stations", []):
        conflict = station.get("conflict")
        if not conflict:
            continue

        # Require at least 2 shared tokens
        if len(_shared(station, q_tokens)) < 2:
            continue

        resolution = conflict.get("resolution")
        if resolution in ("a", "b"):
            # winning side
            side = conflict.get(resolution, {})
            # losing side
            losing_key = "b" if resolution == "a" else "a"
            losing_side = conflict.get(losing_key, {})
            overrides_quote = losing_side.get("quote", "")
            wins_quote = side.get("quote", "")
            decisions.append(
                {
                    "doc": side.get("doc", ""),
                    "page": side.get("page", 0),
                    "text": (
                        f"HR decision for '{station['name']}': follow this source. "
                        f"{side.get('quote', '')}"
                    ),
                    "hr": True,
                    "overrides": overrides_quote,
                    "wins": wins_quote,
                    "overrides_doc": losing_side.get("doc", ""),
                    "overrides_page": losing_side.get("page", 0),
                }
            )
        elif resolution == "ask_hr" or resolution is None:
            ask_hr_names.append(station.get("name", ""))

    return decisions, ask_hr_names


def best_station(map_data: dict, question: str) -> dict | None:
    """Return station with most shared tokens (>= 2); ties broken by IDF sum."""
    q_tokens = set(tokens(question))

    # Build IDF table over all stations' name+tasks tokens
    all_station_token_sets: list[set[str]] = []
    for station in map_data.get("stations", []):
        name_and_tasks = station.get("name", "") + " " + " ".join(station.get("tasks", []))
        all_station_token_sets.append(set(tokens(name_and_tasks)))

    n_stations = len(all_station_token_sets)
    station_df: dict[str, int] = {}
    for st_set in all_station_token_sets:
        for t in st_set:
            station_df[t] = station_df.get(t, 0) + 1

    def idf_sum(shared: set[str]) -> float:
        total = 0.0
        for t in shared:
            df_val = station_df.get(t, 1)
            total += math.log(1 + n_stations / df_val)
        return total

    best: dict | None = None
    best_count = 0
    best_idf = 0.0

    for station in map_data.get("stations", []):
        shared = _shared(station, q_tokens)
        count = len(shared)
        if count < 2:
            continue
        idf = idf_sum(shared)
        if count > best_count or (count == best_count and idf > best_idf):
            best_count = count
            best_idf = idf
            best = station

    return best


def _collapse(text: str) -> str:
    """Lowercase and collapse whitespace for fuzzy comparison."""
    return re.sub(r"\s+", " ", text.lower()).strip()


# Regex to find numeric amounts with a time/percentage unit.
# Captures (number, unit); "business days" maps to unit "days".
_AMOUNT_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:[a-z-]+\s+){0,2}?(days?|weeks?|months?|hours?|years?|%|percent)",
    re.IGNORECASE,
)


def _extract_amounts(text: str) -> list[tuple[str, str]]:
    """Return list of (number, unit) pairs found in text (unit normalised to lowercase)."""
    pairs = []
    for m in _AMOUNT_RE.finditer(text.lower()):
        pairs.append((m.group(1), m.group(2)))
    return pairs


def _differing_source(
    answer_text: str,
    source: dict,
    context: list[dict],
    guides: dict[str, list[dict]],
    question: str,
    generate_fn=None,
) -> dict | None:
    """Return a source dict for a passage from a different doc that disagrees on amounts.

    With generate_fn, the model also has to agree that both rules cover the same situation.

    Returns None when no such passage is found, amounts are absent, or no sentence differs.
    """
    # Step 1: collect amounts in the answer grouped by unit
    answer_amounts = _extract_amounts(answer_text)
    if not answer_amounts:
        return None

    # Build a dict of unit -> set of numbers found in the answer
    answer_by_unit: dict[str, set[str]] = {}
    for num, unit in answer_amounts:
        answer_by_unit.setdefault(unit, set()).add(num)

    answer_doc = source["doc"]
    q_tokens = set(tokens(question))

    # Collect the HR overrides quotes so we can skip passages containing them
    hr_override_quotes = {
        _collapse(p["overrides"])
        for p in context
        if p.get("overrides")
    }

    # Step 2: candidate passages – different doc, shares token with question,
    # not an HR-decision passage, and not containing an HR overrides quote
    candidates = []
    for p in context:
        if p["doc"] == answer_doc:
            continue
        if p.get("hr"):
            continue
        # Skip passages whose text contains a known overrides quote
        p_collapsed = _collapse(p["text"])
        if any(ov and ov in p_collapsed for ov in hr_override_quotes):
            continue
        # Must share at least one token with the question or the answer (the model's
        # same-situation check filters out passages that only look related)
        if not (set(tokens(p["text"])) & (q_tokens | set(tokens(answer_text)))):
            continue
        candidates.append(p)

    if not candidates:
        return None

    # Build a map: answer sentence → amounts it contains
    # Only sentences that have an amount with a unit tracked in answer_by_unit
    answer_sentences = re.split(r"(?<=[.!?])\s+", answer_text.strip())

    # For each answer sentence, record (unit -> numbers)
    ans_sent_amounts: list[dict[str, set[str]]] = []
    for s in answer_sentences:
        amts = _extract_amounts(s)
        d: dict[str, set[str]] = {}
        for num, unit in amts:
            d.setdefault(unit, set()).add(num)
        ans_sent_amounts.append(d)

    # Tokens of answer sentences (without numbers) for overlap check
    _num_re = re.compile(r"\b\d+(?:\.\d+)?\b")

    def _content_tokens(text: str) -> set[str]:
        return set(tokens(_num_re.sub("", text)))

    ans_sent_tokens = [_content_tokens(s) for s in answer_sentences]

    # Step 3: check each candidate's sentences for a differing amount
    for cand in candidates:
        cand_sentences = re.split(r"(?<=[.!?])\s+", cand["text"].strip())
        for cand_sent in cand_sentences:
            cand_amts = _extract_amounts(cand_sent)
            if not cand_amts:
                continue
            cand_sent_tokens = _content_tokens(cand_sent)
            for cand_num, cand_unit in cand_amts:
                if cand_unit not in answer_by_unit:
                    continue
                # The number must differ from every answer number for this unit
                if cand_num in answer_by_unit[cand_unit]:
                    continue
                # Must share >= 2 content tokens with the answer sentence that
                # holds an amount with the same unit
                for i, ans_sent_amt in enumerate(ans_sent_amounts):
                    if cand_unit not in ans_sent_amt:
                        continue
                    shared = cand_sent_tokens & ans_sent_tokens[i]
                    if len(shared) < 2:
                        continue
                    # Found a differing sentence — try quote_match
                    cand_doc = cand["doc"]
                    cand_page = cand["page"]
                    page_texts = guides.get(cand_doc, [])
                    qm = quote_match(cand_sent, page_texts, cand_page)
                    if qm["match"] < 90:
                        continue
                    if generate_fn is not None and not _same_situation(
                        question, answer_sentences[i], cand_sent, generate_fn
                    ):
                        continue
                    return {
                        "doc": cand_doc,
                        "page": qm["page"],
                        "quote": qm["source_text"],
                        "match": qm["match"],
                        "hr_confirmed": False,
                        "differs": True,
                    }
    return None


def _unsettled_other_side(
    used: dict, map_data: dict, confirm_with_hr: list[str], guides: dict[str, list[dict]]
) -> dict | None:
    """If the answer came from one side of a conflict HR has not settled, return the other side."""
    if not confirm_with_hr:
        return None
    used_place = (used.get("doc"), used.get("page"))
    for station in map_data.get("stations", []):
        conflict = station.get("conflict")
        if not conflict or station.get("name") not in confirm_with_hr:
            continue
        for mine, other in (("a", "b"), ("b", "a")):
            side, other_side = conflict.get(mine) or {}, conflict.get(other) or {}
            if (side.get("doc"), side.get("page")) != used_place or not other_side.get("doc"):
                continue
            qm = quote_match(
                other_side.get("quote", ""),
                guides.get(other_side["doc"], []),
                other_side.get("page", 0),
            )
            if qm["match"] >= 90:
                return {
                    "doc": other_side["doc"],
                    "page": qm["page"],
                    "quote": qm["source_text"],
                    "match": qm["match"],
                    "hr_confirmed": False,
                    "differs": True,
                }
    return None


def answer(
    question: str,
    guides: dict[str, list[dict]],
    map_data: dict,
    generate_fn=None,
) -> dict:
    """Answer a new hire's question from the company's guides."""
    _generate = generate_fn if generate_fn is not None else _default_generate

    station = best_station(map_data, question)
    # When no station qualifies, use owner fallback from question whole words
    if station is not None:
        owner = _owner_for(station)
    else:
        owner = _owner_fallback(question)
    station_name = station.get("name") if station else None

    hr_passages, confirm_with_hr = hr_decisions(map_data, question)
    all_passages = list(passages(guides))
    retrieved = [item for _, item in retrieve(question, all_passages)]

    # Combine: HR decisions first, then retrieved, max 5
    context: list[dict] = []
    for p in hr_passages:
        if len(context) < 5:
            context.append(p)
    for p in retrieved:
        if len(context) < 5:
            context.append(p)

    _no_answer = {
        "found": False,
        "answer": "I couldn't find this in your guides.",
        "sources": [],
        "owner": owner,
        "station": station_name,
        "confirm_with_hr": confirm_with_hr,
        "note": "No guide covers this question.",
    }

    if not context:
        return _no_answer

    # Build prompt passages block
    passage_lines = []
    for i, p in enumerate(context, 1):
        label = f"{p['doc']}, page {p['page']}"
        if p.get("hr"):
            label += ", HR decision"
        passage_lines.append(f"[{i}] ({label}) {p['text']}")
    passages_text = "\n".join(passage_lines)
    prompt = _PROMPT_TEMPLATE.format(passages=passages_text, question=question)

    # Build synonym-expanded question tokens for grounded-words check
    base_q_tokens = set(tokens(question))
    syn_extra = set(_expand_synonyms(question))
    q_tokens_expanded = base_q_tokens | syn_extra

    # Build synonym groups from the question for grouped grounding check
    syn_groups = _synonym_groups(question)

    def _try_once(hint: str = "") -> tuple[dict | None, str]:
        """Return (result_dict_or_None, hint_for_retry). Appends hint to prompt if set."""
        nonlocal prompt
        effective_prompt = prompt
        if hint:
            effective_prompt = prompt + f"\n\nYour last reply could not be used: {hint}"

        try:
            raw = _generate(effective_prompt, system=_SYSTEM, json_schema=_JSON_SCHEMA)
        except ModelUnreachableError:
            raise

        # Use _parse_obj for robust JSON
        parsed = _parse_obj(raw)
        if parsed is None:
            return None, _HINT_QUOTE

        if not parsed.get("found"):
            return {"found": False}, ""

        src_idx = parsed.get("source")
        # Fix 4: fail when source is a bool or not an int
        if isinstance(src_idx, bool) or not isinstance(src_idx, int):
            return None, _HINT_QUOTE
        if not (1 <= src_idx <= len(context)):
            return None, _HINT_QUOTE

        ans = parsed.get("answer", "")
        # Fix 4: fail when answer is not a string
        if not isinstance(ans, str) or not ans:
            return None, _HINT_QUOTE

        quote = parsed.get("quote", "")
        # Fix 4: fail when quote is not a string
        if not isinstance(quote, str):
            return None, _HINT_QUOTE

        # Short-quote guard: fewer than 4 words or under 20 characters → fail
        stripped_quote = quote.strip()
        if len(stripped_quote.split()) < 4 or len(stripped_quote) < 20:
            return None, _HINT_QUOTE

        # Compute tidied early; empty → fail
        tidied = _tidy(ans)
        if not tidied:
            return None, _HINT_QUOTE

        passage = context[src_idx - 1]

        # Try quote on stated passage; if < 90, try other passages
        doc = passage["doc"]
        page = passage["page"]
        page_texts = guides.get(doc, [])
        qm = quote_match(quote, page_texts, page)

        if qm["match"] < 90:
            # Try other context passages in order
            found_alt = False
            for alt_i, alt_p in enumerate(context):
                if alt_i == src_idx - 1:
                    continue
                alt_doc = alt_p["doc"]
                alt_page = alt_p["page"]
                alt_page_texts = guides.get(alt_doc, [])
                alt_qm = quote_match(quote, alt_page_texts, alt_page)
                if alt_qm["match"] >= 90:
                    # Use this alternative passage as the source
                    passage = alt_p
                    doc = alt_doc
                    page = alt_page
                    page_texts = alt_page_texts
                    qm = alt_qm
                    found_alt = True
                    break
            if not found_alt:
                return None, _HINT_QUOTE

        # Fix 1: overrides check — only fail when the source is NOT the HR passage
        # AND the quote looks more like the losing side than the winning side.
        all_passage_text = " ".join(p["text"] for p in context)
        for ctx_p in context:
            if ctx_p.get("overrides"):
                # Only check when the actual source used is NOT this HR passage
                if passage is ctx_p:
                    continue
                norm_quote = _collapse(quote)
                norm_overrides = _collapse(ctx_p["overrides"])
                norm_wins = _collapse(ctx_p.get("wins", ""))
                ratio_overrides = fuzz.ratio(norm_quote, norm_overrides)
                ratio_wins = fuzz.ratio(norm_quote, norm_wins)
                if (
                    ratio_overrides > ratio_wins
                    and fuzz.partial_ratio(norm_quote, norm_overrides) >= 85
                ):
                    p_num = context.index(ctx_p) + 1
                    hint_msg = (
                        f"Passage {p_num} is an HR decision."
                        " It replaces the other source; answer from it."
                    )
                    return None, hint_msg
                # The stored quote may not hold the exact sentence the model used
                # (e.g. "by the end of Day 1" sits further down the overruled page),
                # so an answer from the overruled page is not allowed either.
                losing_place = (ctx_p.get("overrides_doc"), ctx_p.get("overrides_page"))
                if (
                    losing_place != (ctx_p["doc"], ctx_p["page"])
                    and losing_place == (doc, qm["page"])
                ):
                    p_num = context.index(ctx_p) + 1
                    return None, (
                        f"Passage {p_num} is an HR decision."
                        " It replaces the other source; answer from it."
                    )

        # Check all integers in the answer appear in the question or one of the passages
        answer_nums = set(re.findall(r"\b\d+\b", tidied))
        question_nums = set(re.findall(r"\b\d+\b", question))
        passage_nums = set(re.findall(r"\b\d+\b", all_passage_text))
        allowed_nums = question_nums | passage_nums
        if not answer_nums.issubset(allowed_nums):
            return None, _HINT_NUMBERS
        # An amount must keep the guide's own words: "3 days" must not become "3 business days".
        passages_lower = re.sub(r"\s+", " ", all_passage_text.lower())
        for m in reversed(list(_AMOUNT_RE.finditer(tidied))):
            phrase = re.sub(r"\s+", " ", m.group(0).lower())
            if not (set(phrase.split()) & _AMOUNT_QUALIFIERS) or phrase in passages_lower:
                continue
            bare = f"{m.group(1)} {m.group(2)}"
            if bare.lower() not in passages_lower:
                return None, _HINT_AMOUNT
            # The guide says "3 days": drop the added qualifier instead of refusing.
            tidied = tidied[: m.start()] + bare + tidied[m.end() :]

        # Fix 2: grounded-words check with synonym groups and everyday-word skip
        answer_toks = set(tokens(tidied))
        answer_question_overlap = answer_toks & q_tokens_expanded
        # Remove everyday words from the overlap — they are not checked
        answer_question_overlap -= _GROUNDED_SKIP
        # Also skip pure-number tokens
        answer_question_overlap = {t for t in answer_question_overlap if not t.isdigit()}

        if answer_question_overlap:
            # Ground against the cited page only: a word found in some other passage
            # (e.g. "second" in "second week") must not excuse "a second monitor".
            cited_page = next(
                (pt["text"] for pt in page_texts if pt.get("page") == qm["page"]), passage["text"]
            )
            passage_toks = set(tokens(passage["text"] + " " + cited_page))
            ungrounded: set[str] = set()
            for tok in answer_question_overlap:
                # Build the group this token belongs to (if any synonym group covers it)
                group: frozenset[str] | None = None
                for g in syn_groups:
                    if tok in g:
                        group = g
                        break
                if group is not None:
                    # Grounded if any member of the group is in the passage tokens only
                    if not (group & passage_toks):
                        ungrounded.add(tok)
                else:
                    # No group: grounded only if the token itself is in passage tokens
                    if tok not in passage_toks:
                        ungrounded.add(tok)
            if ungrounded:
                return None, _HINT_GROUNDED

        # Near-copy check: skip _supported when answer closely mirrors the matched quote sentence
        quote_source_toks = set(tokens(qm.get("source_text") or ""))
        tidied_toks_full = set(tokens(tidied))
        answer_extra = tidied_toks_full - {"yes", "no"} - set(tokens(question))
        tidied_neg = bool(_NEG_RE.search(tidied))
        quote_neg = bool(_NEG_RE.search(qm.get("source_text") or ""))
        if (
            answer_extra
            and quote_source_toks
            and len(answer_extra & quote_source_toks) / len(answer_extra) >= 0.7
            and tidied_neg == quote_neg
        ):
            # Near-copy: skip the model fact-check
            pass
        elif not _supported(question, passage["text"], tidied, _generate):
            return None, _HINT_SUPPORTED

        return {
            "found": True,
            "answer": tidied,
            "sources": [
                {
                    "doc": doc,
                    "page": qm["page"],
                    "quote": qm["source_text"],
                    "match": qm["match"],
                    "hr_confirmed": passage.get("hr", False),
                }
            ],
        }, ""

    try:
        result, fail_hint = _try_once()
        if result is None:
            result, _ = _try_once(hint=fail_hint)
    except ModelUnreachableError:
        return {
            "found": False,
            "answer": "",
            "sources": [],
            "owner": owner,
            "station": station_name,
            "confirm_with_hr": confirm_with_hr,
            "note": "The model could not be reached.",
        }

    if result is None:
        return {
            "found": False,
            "answer": (
                "Your guides don't answer this clearly, so I won't guess."
            ),
            "sources": [],
            "owner": owner,
            "station": station_name,
            "confirm_with_hr": confirm_with_hr,
            "note": "The answer could not be verified.",
        }

    if not result["found"]:
        return {
            "found": False,
            "answer": "I couldn't find this in your guides.",
            "sources": [],
            "owner": owner,
            "station": station_name,
            "confirm_with_hr": confirm_with_hr,
            "note": "The guides don't cover this.",
        }

    # Fix 2: for found answers, keep the question-based best_station when it exists.
    # Only when no station matched the question (station is None), look at stations
    # whose sources contain the answer's doc+page and pick the one sharing the most
    # tokens with the question (at least 2 via _shared).
    if station is None:
        found_doc = result["sources"][0]["doc"]
        found_page = result["sources"][0]["page"]
        q_toks = set(tokens(question))
        best_page_st: dict | None = None
        best_page_shared = 0
        for st in map_data.get("stations", []):
            for src in st.get("sources", []):
                if src.get("doc") == found_doc and src.get("page") == found_page:
                    shared_count = len(_shared(st, q_toks))
                    if shared_count >= 2 and shared_count > best_page_shared:
                        best_page_shared = shared_count
                        best_page_st = st
                    break
        if best_page_st is not None:
            owner = _owner_for(best_page_st)
            station_name = best_page_st.get("name", station_name)

    # Mark existing sources as differs=False
    for src in result["sources"]:
        src["differs"] = False

    # Look for a passage from a different doc that disagrees on amounts
    # The question's own retrieval can miss the other guide's rule, so also search with the
    # answer's words (e.g. "notice" and "absences" when the question only said "time off").
    seen = {(p["doc"], p["page"], p["text"]) for p in context}
    extra = [
        p
        for _, p in retrieve(result["answer"], all_passages, k=4)
        if (p["doc"], p["page"], p["text"]) not in seen
    ]
    diff_src = _differing_source(
        result["answer"],
        result["sources"][0],
        context + extra,
        guides,
        question,
        generate_fn=_generate,
    )

    # HR has not settled a conflict on this step yet: show the other side next to the answer.
    unsettled_src = _unsettled_other_side(result["sources"][0], map_data, confirm_with_hr, guides)
    if unsettled_src is not None:
        diff_src = unsettled_src

    if diff_src is not None:
        result["sources"].append(diff_src)
        note = "Your guides differ on this. Confirm with HR before you act on it."
    else:
        note = "Written by IBM Granite from your guides."

    return {
        "found": True,
        "answer": result["answer"],
        "sources": result["sources"],
        "owner": owner,
        "station": station_name,
        "confirm_with_hr": confirm_with_hr,
        "note": note,
    }
