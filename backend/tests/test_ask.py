"""Tests for pipeline/ask.py and the POST /api/ask endpoint."""

from __future__ import annotations

import json
import re

import pytest
from fastapi.testclient import TestClient

import main
import pipeline.ask as ask

_REAL_SUPPORTED = ask._supported
_REAL_SAME = ask._same_situation


@pytest.fixture(autouse=True)
def _fact_check_passes(monkeypatch):
    """The fact-check is a second model call; tests of the main flow let it pass."""
    monkeypatch.setattr(ask, "_supported", lambda *a: True)
    monkeypatch.setattr(ask, "_same_situation", lambda *a: True)


# ---------------------------------------------------------------------------
# Shared data
# ---------------------------------------------------------------------------

_PAGE1_IT = (
    "Connect your laptop to the network. Open the VPN client and enter your credentials."
    " The VPN address is 10.0.0.1 and you need port 443."
)
_PAGE2_IT = "Install the developer tools using the setup script. Run setup.sh to begin."
_PAGE1_SEC = "All employees must complete security training within 30 days of joining."
_PAGE2_SEC = (
    "Passwords must be changed every 90 days." " Use a mix of upper and lower case letters."
)

GUIDE_A = {
    "filename": "IT_Setup_Guide.pdf",
    "page_texts": [
        {"page": 1, "text": _PAGE1_IT},
        {"page": 2, "text": _PAGE2_IT},
    ],
}

GUIDE_B = {
    "filename": "Security_Policy.pdf",
    "page_texts": [
        {"page": 1, "text": _PAGE1_SEC},
        {"page": 2, "text": _PAGE2_SEC},
    ],
}

GUIDES = {
    "IT_Setup_Guide.pdf": GUIDE_A["page_texts"],
    "Security_Policy.pdf": GUIDE_B["page_texts"],
}

MAP_DATA = {
    "stations": [
        {
            "id": "s1",
            "name": "Laptop Setup",
            "line": "tools",
            "day": 1,
            "tasks": ["connect laptop", "install vpn"],
            "sources": [],
        },
        {
            "id": "s2",
            "name": "Security Training",
            "line": "policies",
            "day": 2,
            "tasks": ["complete security training"],
            "sources": [],
            "conflict": {
                "a": {
                    "doc": "Security_Policy.pdf",
                    "page": 1,
                    "quote": "Complete security training within 30 days.",
                },
                "b": {
                    "doc": "old_policy.pdf",
                    "page": 5,
                    "quote": "Complete training within 60 days.",
                },
                "resolution": "a",
            },
        },
        {
            "id": "s3",
            "name": "Password Policy",
            "line": "policies",
            "day": 3,
            "tasks": ["set up password manager"],
            "sources": [],
            "conflict": {
                "a": {
                    "doc": "Security_Policy.pdf",
                    "page": 2,
                    "quote": "Change passwords every 90 days.",
                },
                "b": {"doc": "other.pdf", "page": 1, "quote": "Change passwords every 60 days."},
                "resolution": "ask_hr",
            },
        },
    ]
}


# ---------------------------------------------------------------------------
# load_guides
# ---------------------------------------------------------------------------


def test_load_guides(tmp_path):
    for g in [GUIDE_A, GUIDE_B]:
        p = tmp_path / g["filename"].replace(".pdf", ".json")
        p.write_text(json.dumps(g))
    guides = ask.load_guides(tmp_path)
    assert set(guides.keys()) == {"IT_Setup_Guide.pdf", "Security_Policy.pdf"}
    assert guides["IT_Setup_Guide.pdf"] == GUIDE_A["page_texts"]


def test_load_guides_skips_unreadable(tmp_path):
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"filename": "good.pdf", "page_texts": []}))
    bad = tmp_path / "bad.json"
    bad.write_text("not json {{")
    guides = ask.load_guides(tmp_path)
    assert "good.pdf" in guides
    assert len(guides) == 1


# ---------------------------------------------------------------------------
# passages
# ---------------------------------------------------------------------------


def test_passages_merging():
    """Short paragraphs on the same page should be merged up to 600 chars."""
    short_texts = ["Short para one.", "Short para two.", "Short para three."]
    g = {"myguide.pdf": [{"page": 1, "text": "\n\n".join(short_texts)}]}
    result = ask.passages(g)
    # All three fit in one passage (combined < 600 chars)
    assert len(result) == 1
    assert "Short para one." in result[0]["text"]
    assert "Short para three." in result[0]["text"]


def test_passages_splits_when_over_600():
    """Adding a paragraph that pushes over 600 chars must start a new passage."""
    para_a = "A" * 400
    para_b = "B" * 300
    g = {"doc.pdf": [{"page": 1, "text": para_a + "\n\n" + para_b}]}
    result = ask.passages(g)
    assert len(result) == 2


def test_passages_900_hard_cut():
    """A single paragraph over 900 chars must be cut at the last space before 900."""
    long_text = ("word " * 200).rstrip()  # 1000 chars
    g = {"doc.pdf": [{"page": 1, "text": long_text}]}
    result = ask.passages(g)
    assert len(result[0]["text"]) <= 900


def test_passages_skips_under_20():
    long_text = "This is a proper long passage that is over twenty chars."
    g = {"doc.pdf": [{"page": 1, "text": "Hi\n\n" + long_text}]}
    result = ask.passages(g)
    assert all(len(p["text"]) >= 20 for p in result)
    texts = [p["text"] for p in result]
    assert not any(t == "Hi" for t in texts)


def test_passages_fallback_single_newline():
    """When there are no blank lines, split on single newlines."""
    text = "Line one about laptops.\nLine two about VPN access."
    g = {"doc.pdf": [{"page": 1, "text": text}]}
    result = ask.passages(g)
    # Both lines fit under 600 chars so they merge into one passage
    assert len(result) == 1


# ---------------------------------------------------------------------------
# tokens
# ---------------------------------------------------------------------------


def test_tokens_removes_stopwords():
    toks = ask.tokens("what is the best way to connect")
    for stop in ("what", "is", "the", "to"):
        assert stop not in toks


def test_tokens_stemming():
    # Prefix stemming: words > 5 chars -> first 5 chars
    assert "conne" in ask.tokens("connecting")
    assert "conne" in ask.tokens("connected")
    assert "setup" in ask.tokens("setups")  # len("setups") == 6 -> "setup"
    # Short words are not stemmed
    assert "dogs" in ask.tokens("dogs")  # len("dogs") == 4, not > 5


def test_tokens_prefix_stemming():
    # reimbursement and reimburse both -> reimb (first 5)
    assert ask.tokens("reimbursement") == ["reimb"]
    assert ask.tokens("reimburse") == ["reimb"]
    # accessories and access: accessories(11) -> acces, access(6) -> acces
    assert ask.tokens("accessories") == ["acces"]
    assert ask.tokens("access") == ["acces"]
    # enrollment(10) -> enrol, enroll(6) -> enrol
    assert ask.tokens("enrollment") == ["enrol"]
    assert ask.tokens("enroll") == ["enrol"]


def test_tokens_stemming_es():
    assert "acces" in ask.tokens("accesses")


# ---------------------------------------------------------------------------
# retrieve
# ---------------------------------------------------------------------------


def test_retrieve_ranks_rare_word_first():
    """A passage with a rare word should score higher than one with only common words."""
    p_rare = {"doc": "a.pdf", "page": 1, "text": "xyloquartz is required for onboarding setup"}
    p_common = {"doc": "b.pdf", "page": 1, "text": "setup is required for new employees joining"}
    scored = ask.retrieve("xyloquartz setup", [p_rare, p_common])
    assert scored[0][1] is p_rare


def test_retrieve_drops_zero_scores():
    p1 = {"doc": "a.pdf", "page": 1, "text": "laptop network connection vpn"}
    p2 = {"doc": "b.pdf", "page": 2, "text": "cafeteria hours monday tuesday"}
    scored = ask.retrieve("laptop vpn", [p1, p2])
    # p2 has no overlapping tokens with the question
    docs = [item["doc"] for _, item in scored]
    assert "b.pdf" not in docs


# ---------------------------------------------------------------------------
# hr_decisions
# ---------------------------------------------------------------------------


def test_hr_decisions_picks_resolved_side():
    decisions, ask_hr = ask.hr_decisions(MAP_DATA, "security training completion deadline")
    assert len(decisions) == 1
    assert "HR decision for 'Security Training'" in decisions[0]["text"]
    assert "30 days" in decisions[0]["text"]
    assert decisions[0]["hr"] is True


def test_hr_decisions_lists_ask_hr_stations():
    _, ask_hr = ask.hr_decisions(MAP_DATA, "password policy change")
    assert "Password Policy" in ask_hr


def test_hr_decisions_no_match_returns_empty():
    decisions, ask_hr = ask.hr_decisions(MAP_DATA, "cafeteria food options")
    assert decisions == []
    assert ask_hr == []


# ---------------------------------------------------------------------------
# answer — happy path
# ---------------------------------------------------------------------------


def _make_good_generate(source_text: str, source_idx: int = 1):
    """Return a fake generate that always claims found=True with a matching quote."""

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps(
            {
                "found": True,
                "answer": "You should connect to the VPN at 10.0.0.1.",
                "source": source_idx,
                "quote": source_text,
            }
        )

    return fake_gen


def test_answer_happy_path():
    # Use the actual text from GUIDE_A page 1 so quote_match will score >= 90
    quote = "Connect your laptop to the network."
    fake_gen = _make_good_generate(quote, source_idx=1)
    result = ask.answer(
        "How do I connect my laptop?",
        GUIDES,
        MAP_DATA,
        generate_fn=fake_gen,
    )
    assert result["found"] is True
    assert result["note"] == "Written by IBM Granite from your guides."
    assert len(result["sources"]) == 1
    src = result["sources"][0]
    assert src["match"] >= 90
    assert src["quote"] is not None


def test_answer_source_text_used():
    """sources[0]['quote'] must be source_text from quote_match (the page's own words)."""
    quote = "Connect your laptop to the network."
    fake_gen = _make_good_generate(quote, source_idx=1)
    result = ask.answer("How do I connect my laptop?", GUIDES, MAP_DATA, generate_fn=fake_gen)
    assert result["found"] is True
    # source_text is returned as 'quote' in the result
    src = result["sources"][0]
    # It should come from the matched page text
    assert src["quote"] is not None


def test_answer_hr_confirmed_flag():
    """When the matching passage is an HR decision, hr_confirmed must be True."""
    # Ask about security training so hr_decisions returns a passage
    quote = "Complete security training within 30 days."

    def fake_gen(prompt, *, system=None, json_schema=None):
        # Find out which passage index is the HR decision
        # It's the first passage since HR decisions are prepended
        return json.dumps(
            {
                "found": True,
                "answer": "You must complete security training within 30 days.",
                "source": 1,
                "quote": quote,
            }
        )

    # Build guides that include the Security_Policy text so quote_match works
    result = ask.answer("security training completion", GUIDES, MAP_DATA, generate_fn=fake_gen)
    assert result["found"] is True
    src = result["sources"][0]
    assert src["hr_confirmed"] is True


# ---------------------------------------------------------------------------
# answer — quote not on page → retry → "couldn't check"
# ---------------------------------------------------------------------------


def test_answer_bad_quote_retries_twice():
    """If the quote doesn't match the page, generate is called twice, then 'couldn't check'."""
    call_count = []

    def fake_gen(prompt, *, system=None, json_schema=None):
        call_count.append(1)
        return json.dumps(
            {
                "found": True,
                "answer": "You should do something.",
                "source": 1,
                "quote": (
                    "This sentence does not appear on any page at all,"
                    " completely fabricated content here."
                ),
            }
        )

    result = ask.answer("How do I connect my laptop?", GUIDES, MAP_DATA, generate_fn=fake_gen)
    assert len(call_count) == 2
    assert result["found"] is False
    assert "don't answer this clearly" in result["answer"]
    assert result["note"] == "The answer could not be verified."


# ---------------------------------------------------------------------------
# answer — number not in passages → rejected
# ---------------------------------------------------------------------------


def test_answer_hallucinated_number_rejected():
    """An integer in the answer not in the question or any passage must be rejected."""
    call_count = []

    def fake_gen(prompt, *, system=None, json_schema=None):
        call_count.append(1)
        return json.dumps(
            {
                "found": True,
                "answer": "You need to wait 9999 days before accessing the system.",
                "source": 1,
                "quote": "Connect your laptop to the network.",
            }
        )

    result = ask.answer("How do I connect my laptop?", GUIDES, MAP_DATA, generate_fn=fake_gen)
    assert len(call_count) == 2
    assert result["found"] is False


# ---------------------------------------------------------------------------
# answer — model says found false
# ---------------------------------------------------------------------------


def test_answer_model_found_false():
    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({"found": False, "answer": "", "source": 0, "quote": ""})

    # Use a question that retrieves context so the model is actually called
    result = ask.answer(
        "How do I install the developer tools?", GUIDES, MAP_DATA, generate_fn=fake_gen
    )
    assert result["found"] is False
    assert result["answer"] == "I couldn't find this in your guides."
    assert result["note"] == "The guides don't cover this."


# ---------------------------------------------------------------------------
# answer — no context → no model call
# ---------------------------------------------------------------------------


def test_answer_no_context_no_model_call():
    """When guides is empty and map has no matching conflicts, generate is not called."""
    called = []

    def fake_gen(prompt, *, system=None, json_schema=None):
        called.append(True)
        return json.dumps({"found": False, "answer": "", "source": 0, "quote": ""})

    empty_map = {
        "stations": [
            {
                "id": "s1",
                "name": "Laptop Setup",
                "line": "tools",
                "day": 1,
                "tasks": ["connect laptop"],
                "sources": [],
            }
        ]
    }
    result = ask.answer("connect laptop", {}, empty_map, generate_fn=fake_gen)
    assert called == []
    assert result["found"] is False
    assert result["note"] == "No guide covers this question."
    # owner should come from best_station
    assert result["station"] == "Laptop Setup"
    assert result["owner"] == "IT"  # tools line -> IT


# ---------------------------------------------------------------------------
# answer — ModelUnreachableError
# ---------------------------------------------------------------------------


def test_answer_model_unreachable():
    from pipeline.llm import ModelUnreachableError

    def fake_gen(prompt, *, system=None, json_schema=None):
        raise ModelUnreachableError("offline")

    result = ask.answer("How do I set up my laptop?", GUIDES, MAP_DATA, generate_fn=fake_gen)
    assert result["found"] is False
    assert result["answer"] == ""
    assert result["note"] == "The model could not be reached."


# ---------------------------------------------------------------------------
# Endpoint tests
# ---------------------------------------------------------------------------


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_PUBLISHED_MAP", tmp_path / "published_map.json")
    monkeypatch.setattr(main, "_PARSED_DIR", tmp_path / "parsed")
    monkeypatch.setattr(
        ask,
        "_default_generate",
        lambda *a, **kw: json.dumps({"found": False, "answer": "", "source": 0, "quote": ""}),
    )
    return TestClient(main.app)


@pytest.fixture()
def client_with_map(tmp_path, monkeypatch):
    pub = tmp_path / "published_map.json"
    pub.write_text(json.dumps(MAP_DATA))
    monkeypatch.setattr(main, "_PUBLISHED_MAP", pub)

    parsed = tmp_path / "parsed"
    parsed.mkdir()
    for g in [GUIDE_A, GUIDE_B]:
        p = parsed / g["filename"].replace(".pdf", ".json")
        p.write_text(json.dumps(g))
    monkeypatch.setattr(main, "_PARSED_DIR", parsed)

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps(
            {
                "found": True,
                "answer": "You should connect to the VPN.",
                "source": 1,
                "quote": "Connect your laptop to the network.",
            }
        )

    monkeypatch.setattr(ask, "_default_generate", fake_gen)
    return TestClient(main.app)


def test_endpoint_422_question_too_short(client):
    resp = client.post("/api/ask", json={"question": "Hi"})
    assert resp.status_code == 422


def test_endpoint_422_question_too_long(client):
    resp = client.post("/api/ask", json={"question": "x" * 301})
    assert resp.status_code == 422


def test_endpoint_404_no_map(client):
    resp = client.post("/api/ask", json={"question": "How do I set up my laptop?"})
    assert resp.status_code == 404
    assert "No published map yet" in resp.json()["detail"]


def test_endpoint_200_ok(client_with_map):
    resp = client_with_map.post(
        "/api/ask", json={"question": "How do I connect my laptop to the network?"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "found" in body
    assert "answer" in body
    assert "sources" in body
    assert "owner" in body
    assert "station" in body
    assert "confirm_with_hr" in body
    assert "note" in body


def test_answer_rejected_when_fact_check_fails(monkeypatch):
    calls = []
    monkeypatch.setattr(ask, "_supported", lambda *a: calls.append(1) or False)
    gen = _make_good_generate("Connect your laptop to the network.", source_idx=1)
    result = ask.answer("How do I connect my laptop?", GUIDES, MAP_DATA, generate_fn=gen)
    assert result["found"] is False
    assert result["note"] == "The answer could not be verified."
    assert len(calls) == 2


def test_supported_reads_the_verdict():
    check = _REAL_SUPPORTED
    assert check("q", "t", "a", lambda *a, **k: '{"supported": true}') is True
    assert check("q", "t", "a", lambda *a, **k: '{"supported": false}') is False
    assert check("q", "t", "a", lambda *a, **k: "not json") is False


def test_tidy_drops_passage_references_and_keeps_three_sentences():
    text = "One. Two [1]. See passage 2 in X.pdf for more. Three. Four."
    assert ask._tidy(text) == "One. Two. Three."


def test_one_shared_word_does_not_pick_a_station():
    map_data = {
        "stations": [
            {"id": "2fa", "name": "Set up Two-Factor Authentication", "line": "tools",
             "day": 1, "tasks": ["Choose a strong password"], "sources": []}
        ]
    }
    result = ask.answer("What is the office wifi password?", {}, map_data,
                        generate_fn=lambda *a, **k: "")
    assert result["station"] is None
    # owner fallback -- wifi/password -> IT
    assert result["owner"] == "IT"


# ---------------------------------------------------------------------------
# New tests (Fixes 1-8)
# ---------------------------------------------------------------------------


def test_synonyms_let_insurance_retrieve_benefits_passage():
    """'health insurance deadline' should retrieve a passage about benefits enrollment."""
    benefits_passage = {
        "doc": "benefits.pdf",
        "page": 1,
        "text": "Benefits enrollment deadline is 30 days after joining. Medical plan options vary.",
    }
    unrelated = {"doc": "it.pdf", "page": 1, "text": "Install git and configure your SSH key."}
    scored = ask.retrieve("health insurance deadline", [benefits_passage, unrelated])
    docs = [item["doc"] for _, item in scored]
    assert "benefits.pdf" in docs
    assert docs[0] == "benefits.pdf"


def test_hr_decisions_one_shared_word_returns_empty():
    """With only one shared token, hr_decisions must return ([], [])."""
    map_data = {
        "stations": [
            {
                "id": "s1",
                "name": "Password Policy",
                "line": "policies",
                "day": 1,
                "tasks": ["update password"],
                "sources": [],
                "conflict": {
                    "a": {"doc": "a.pdf", "page": 1, "quote": "Change every 90 days."},
                    "b": {"doc": "b.pdf", "page": 1, "quote": "Change every 60 days."},
                    "resolution": "a",
                },
            }
        ]
    }
    # "password" shares one token ("passw") but that's only 1
    decisions, ask_hr = ask.hr_decisions(map_data, "password")
    assert decisions == []
    assert ask_hr == []


def test_owner_fallback_it_for_wifi_password():
    """When no station qualifies, wifi/password question should give owner IT."""
    result = ask.answer(
        "What is the office wifi password?",
        {},
        {"stations": []},
        generate_fn=lambda *a, **k: "",
    )
    assert result["station"] is None
    assert result["owner"] == "IT"


def test_answer_hr_decision_overrides_retried():
    """An answer quoting the overruled side triggers retry; second prompt contains 'HR decision'."""
    prompts = []

    # Winning side: Security_Policy.pdf page 1 — "Complete security training within 30 days."
    # Losing side: old_policy.pdf page 5 — "Complete training within 60 days."
    # We need the losing side's text in GUIDES so quote_match works for the first attempt.
    # The model quotes the losing text first (source=1 is the HR passage in context),
    # so quote_match will find it on Security_Policy.pdf page 1 at < 90 and also fail on
    # old_policy.pdf (not in guides) — the first attempt must fail the overrides check.
    # To guarantee the overrides branch fires, we put both texts in guides so quote_match
    # can confirm the losing quote at >= 90.
    local_guides = {
        "Security_Policy.pdf": [
            {"page": 1, "text": "All employees must complete security training within 30 days."},
        ],
        "old_policy.pdf": [
            {"page": 5, "text": "Complete training within 60 days. Old policy."},
        ],
    }

    call_count = [0]

    def fake_gen(prompt, *, system=None, json_schema=None):
        prompts.append(prompt)
        call_count[0] += 1
        if call_count[0] == 1:
            # First attempt: quote from losing/overruled side — matches old_policy.pdf page 5
            return json.dumps({
                "found": True,
                "answer": "You must complete training within 60 days.",
                "source": 1,
                "quote": "Complete training within 60 days.",
            })
        # Second attempt: not found (simplify)
        return json.dumps({"found": False, "answer": "", "source": 0, "quote": ""})

    # Build MAP with conflict where losing side quote is known
    map_with_conflict = {
        "stations": [
            {
                "id": "s_sec",
                "name": "Security Training",
                "line": "policies",
                "day": 2,
                "tasks": ["complete security training"],
                "sources": [],
                "conflict": {
                    "a": {
                        "doc": "Security_Policy.pdf",
                        "page": 1,
                        "quote": "Complete security training within 30 days.",
                    },
                    "b": {
                        "doc": "old_policy.pdf",
                        "page": 5,
                        "quote": "Complete training within 60 days.",
                    },
                    "resolution": "a",
                },
            }
        ]
    }
    ask.answer("security training completion", local_guides, map_with_conflict,
               generate_fn=fake_gen)
    # Second prompt must mention HR decision
    assert len(prompts) == 2
    assert "It replaces the other source" in prompts[1]


def test_answer_hr_decision_winning_side_not_rejected():
    """A winning-side quote that differs only by a number gives found True."""
    # Passage in guides matches the winning quote
    local_guides = {
        "policy.pdf": [
            {"page": 1, "text": "Full-time employees accrue 15 days of PTO per year."},
        ],
    }
    map_with_conflict = {
        "stations": [
            {
                "id": "s_pto",
                "name": "PTO Policy",
                "line": "policies",
                "day": 1,
                "tasks": ["review pto policy"],
                "sources": [],
                "conflict": {
                    "a": {
                        "doc": "policy.pdf",
                        "page": 1,
                        "quote": "Full-time employees accrue 15 days of PTO per year.",
                    },
                    "b": {
                        "doc": "old.pdf",
                        "page": 1,
                        "quote": "Full-time employees accrue 10 days of PTO per year.",
                    },
                    "resolution": "a",
                },
            }
        ]
    }

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "You get 15 vacation days per year.",
            "source": 1,
            "quote": "Full-time employees accrue 15 days of PTO per year.",
        })

    result = ask.answer(
        "How many vacation days do I get?",
        local_guides,
        map_with_conflict,
        generate_fn=fake_gen,
    )
    assert result["found"] is True


def test_grounded_words_vacation_in_pto_passage():
    """Vacation in answer is fine when passage says PTO (synonym group)."""
    passage_text = "Full-time employees accrue 15 days of PTO per year."
    guides_local = {"doc.pdf": [{"page": 1, "text": passage_text}]}

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "You get 15 vacation days per year.",
            "source": 1,
            "quote": passage_text,
        })

    result = ask.answer(
        "How many vacation days do I get?",
        guides_local,
        {"stations": []},
        generate_fn=fake_gen,
    )
    assert result["found"] is True


def test_grounded_words_mouse_accessories_passes():
    """'mouse' in answer is fine when passage mentions 'accessories' (synonym group)."""
    passage_text = (
        "You may keep standard accessories such as your keyboard and mouse when you leave."
    )
    guides_local = {"equip.pdf": [{"page": 1, "text": passage_text}]}

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "Yes, you can keep your mouse.",
            "source": 1,
            "quote": passage_text,
        })

    result = ask.answer(
        "Can I keep my mouse when I leave?",
        guides_local,
        {"stations": []},
        generate_fn=fake_gen,
    )
    assert result["found"] is True


def test_grounded_words_rejects_ungrounded_answer():
    """Answer talking about 'second monitor' against a passage about 'monitor cable' fails."""
    # Passage only mentions monitor cable, not "monitor" as a standalone device
    passage_text = "Connect the monitor cable to the HDMI port on the docking station."
    guides_local = {
        "doc.pdf": [{"page": 1, "text": passage_text}]
    }

    call_count = [0]

    def fake_gen(prompt, *, system=None, json_schema=None):
        call_count[0] += 1
        return json.dumps({
            "found": True,
            "answer": "You can keep a second monitor.",
            "source": 1,
            "quote": passage_text,
        })

    result = ask.answer(
        "Can I keep a second monitor?",
        guides_local,
        {"stations": []},
        generate_fn=fake_gen,
    )
    assert result["found"] is False


def test_expand_synonyms_expenses_not_empty():
    """_expand_synonyms matches 'expenses' as a key (token-based matching)."""
    extras = ask._expand_synonyms("How do I submit expenses?")
    assert len(extras) > 0


def test_non_string_answer_gives_found_false():
    """When model returns a non-string answer, _try_once fails without exception."""
    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": 42,
            "source": 1,
            "quote": "Connect your laptop to the network.",
        })

    result = ask.answer(
        "How do I connect my laptop?",
        GUIDES,
        MAP_DATA,
        generate_fn=fake_gen,
    )
    assert result["found"] is False


def test_tidy_according_to_passage():
    """_tidy('According to passage 1, you get 15 days of PTO.') == 'You get 15 days of PTO.'"""
    assert ask._tidy("According to passage 1, you get 15 days of PTO.") == "You get 15 days of PTO."


def test_tidy_as_stated_in_passage():
    """_tidy('You get 15 days of PTO, as stated in passage 2.') == 'You get 15 days of PTO.'"""
    assert ask._tidy("You get 15 days of PTO, as stated in passage 2.") == "You get 15 days of PTO."


def test_tidy_see_pdf():
    """_tidy('Bring your photo ID (see Welcome.pdf, page 2).') == 'Bring your photo ID.'"""
    assert ask._tidy("Bring your photo ID (see Welcome.pdf, page 2).") == "Bring your photo ID."


def test_owner_hint_hr_for_benefits():
    """'How do I manage my benefits elections?' → HR (no IT/Buddy/Manager keywords)."""
    result = ask.answer(
        "How do I manage my benefits elections?",
        {},
        {"stations": []},
        generate_fn=lambda *a, **k: "",
    )
    assert result["owner"] == "HR"


def test_owner_hint_it_for_printer():
    """A question about printer → IT."""
    result = ask.answer(
        "How do I set up the printer?",
        {},
        {"stations": []},
        generate_fn=lambda *a, **k: "",
    )
    assert result["owner"] == "IT"


def test_owner_from_matched_station_source():
    """When answer found, owner comes from the station whose source matches doc/page."""
    passage_text = "You can submit expenses via the HR portal within 30 days."
    local_guides = {"HR_Guide.pdf": [{"page": 2, "text": passage_text}]}

    # Map has a station whose source is HR_Guide.pdf page 2; _owner_for returns its owner
    # (line "policies" → HR in _owner_for logic)
    local_map = {
        "stations": [
            {
                "id": "s_exp",
                "name": "Expense Reimbursement",
                "line": "policies",
                "day": 3,
                "tasks": ["submit expenses"],
                "sources": [{"doc": "HR_Guide.pdf", "page": 2, "quote": passage_text, "match": 95}],
            }
        ]
    }

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "You can submit expenses via the HR portal.",
            "source": 1,
            "quote": passage_text,
        })

    result = ask.answer(
        "How do I submit expenses?",
        local_guides,
        local_map,
        generate_fn=fake_gen,
    )
    assert result["found"] is True
    # Owner must come from the matching station, not the question-based fallback
    assert result["station"] == "Expense Reimbursement"


# ---------------------------------------------------------------------------
# Existing misc tests
# ---------------------------------------------------------------------------


def test_quote_found_on_another_passage_accepted():
    """When quote doesn't match the stated passage, the other passage's page is used.

    quote_match scans all pages when the stated page misses; the returned qm['page']
    reflects the page where the quote was actually found.
    """
    # Both pages of doc.pdf are in guides; page 1 has the laptop quote.
    # We need context to have >= 2 entries so source=2 is valid.
    # We add a second doc so retrieve pulls in 2 passages.
    page1_text = "Connect your laptop to the network."
    guides_local = {
        "doc.pdf": [
            {"page": 1, "text": page1_text},
        ],
        "extra.pdf": [
            {"page": 1, "text": "Connect your laptop to access VPN credentials and network."},
        ],
    }

    call_count = [0]

    def fake_gen(prompt, *, system=None, json_schema=None):
        call_count[0] += 1
        # First call: model says source=2 but the quote text is from doc.pdf page 1
        # quote_match will search from extra.pdf page 1 (passage 2), not find it at >=90,
        # then try doc.pdf page 1 (passage 1 — which is a different context entry).
        # The alt-passage loop will find it on doc.pdf page 1.
        return json.dumps({
            "found": True,
            "answer": "You should connect your laptop to the network.",
            "source": 2,  # passage 2 = extra.pdf page 1
            "quote": page1_text,  # quote is actually on doc.pdf page 1 (passage 1)
        })

    result = ask.answer(
        "How do I connect my laptop to the network?",
        guides_local,
        {"stations": []},
        generate_fn=fake_gen,
    )
    assert result["found"] is True
    # source page should be 1 from doc.pdf (the passage where quote was found)
    assert result["sources"][0]["page"] == 1
    assert result["sources"][0]["doc"] == "doc.pdf"


def test_parse_obj_fenced_json():
    """_parse_obj must strip ```json fences and parse successfully."""
    raw = '```json\n{"found": true, "answer": "Yes", "source": 1, "quote": "text"}\n```'
    obj = ask._parse_obj(raw)
    assert obj is not None
    assert obj["found"] is True


def test_parse_obj_non_dict_reply():
    """_parse_obj on a non-dict reply must return None, not raise."""
    assert ask._parse_obj("[1, 2, 3]") is None
    assert ask._parse_obj("garbage text no json") is None


def test_supported_non_dict_reply_is_false():
    """A non-dict reply to the check prompt must give found=False without exception."""
    result = _REAL_SUPPORTED("q", "text", "answer", lambda *a, **k: "[1, 2, 3]")
    assert result is False


def test_tidy_keeps_eg_and_am_whole():
    """Sentences with 'e.g.' or '9 a.m.' must not be split at those dots."""
    text = "You can claim expenses, e.g. meals and transport. Submit by 9 a.m. on Friday."
    tidied = ask._tidy(text)
    # Should be one sentence (the second sentence ends with "Friday." but "a.m." should not split)
    # Both parts are in a single sentence that ends at "transport."
    assert "e.g." in tidied
    assert "9 a.m." in tidied


def test_tidy_strips_bracket_reference():
    """[3] must be removed from the answer."""
    text = "Connect your laptop to the network [3]."
    tidied = ask._tidy(text)
    assert "[3]" not in tidied
    assert "Connect your laptop" in tidied


def test_tidy_returns_empty_string_when_nothing_left():
    """_tidy must return '' when every sentence mentions passage."""
    text = "According to passage 1, see passage 2 for details. From passage 3, more info."
    assert ask._tidy(text) == ""


def test_long_passage_is_split_not_truncated():
    """A passage over 900 chars must be split into multiple chunks, not truncated."""
    # Build a text > 900 chars with enough words to identify both halves
    part_a = "alpha " * 100   # 600 chars
    part_b = "beta " * 100    # 500 chars
    long_text = part_a + part_b
    assert len(long_text) > 900

    result: list[dict] = []
    ask._add_passage(result, "doc.pdf", 1, long_text)
    # Must produce at least 2 passages
    assert len(result) >= 2
    # Every passage must be under 900 chars
    for p in result:
        assert len(p["text"]) <= 900
    # Combined text must include both parts
    combined = " ".join(p["text"] for p in result)
    assert "alpha" in combined
    assert "beta" in combined


def test_tidy_grounded_words_found_true():
    """Sentence 'Connect your laptop to the network [3].' cleans to found=True answer."""
    # This tests that _tidy strips [3] and the answer still passes (via _make_good_generate)
    quote = "Connect your laptop to the network."
    fake_gen = _make_good_generate(quote, source_idx=1)
    result = ask.answer(
        "How do I connect my laptop?",
        GUIDES,
        MAP_DATA,
        generate_fn=fake_gen,
    )
    assert result["found"] is True


# ---------------------------------------------------------------------------
# New tests for last "Ask the guides" fixes
# ---------------------------------------------------------------------------


def test_grounded_rejects_second_monitor_even_with_keyboard_mouse_synonyms():
    """'second monitor' answer against a cable-only passage is rejected even when
    keyboard/mouse synonyms are in play (syn_extra no longer escapes grounding)."""
    # The question asks about keyboard/mouse so syn_extra gets "accessories"
    # but the passage does NOT mention keyboard or mouse — only "second monitor" and "accessories"
    # The answer says "second monitor" which IS in the passage, so this should pass now.
    # Instead we test a passage that only mentions "monitor cable" (not monitor as a device):
    cable_passage = "Connect the monitor cable to the HDMI port on the docking station."
    guides_local = {"equip.pdf": [{"page": 1, "text": cable_passage}]}

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "Accessories such as a second monitor may be kept.",
            "source": 1,
            "quote": cable_passage,
        })

    result = ask.answer(
        "Can I keep my keyboard and mouse when I leave?",
        guides_local,
        {"stations": []},
        generate_fn=fake_gen,
    )
    # "second" is not in the cable passage tokens, so the answer must be rejected
    assert result["found"] is False


def test_owner_keeps_question_station_when_found(monkeypatch):
    """When best_station matches the question, that owner is kept for found answers
    and page-based lookup is NOT used to override it."""
    passage_text = "Contact IT for PTO questions."
    local_guides = {"HR.pdf": [{"page": 5, "text": passage_text}]}

    # Map: one station matching the question (PTO Policy via "pto" token), and
    # one station (IT Setup) whose sources include HR.pdf page 5 — it must NOT win.
    local_map = {
        "stations": [
            {
                "id": "s_pto",
                "name": "PTO Policy",
                "line": "policies",
                "day": 1,
                "tasks": ["review pto", "vacation days"],
                "sources": [],
            },
            {
                "id": "s_it",
                "name": "IT Setup",
                "line": "tools",
                "day": 1,
                "tasks": ["setup laptop"],
                "sources": [{"doc": "HR.pdf", "page": 5, "quote": passage_text, "match": 95}],
            },
        ]
    }

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "Contact IT for PTO questions.",
            "source": 1,
            "quote": passage_text,
        })

    result = ask.answer(
        "How many vacation days of PTO do I get?",
        local_guides,
        local_map,
        generate_fn=fake_gen,
    )
    assert result["found"] is True
    # question-based station must win; IT Setup must NOT steal ownership
    assert result["station"] == "PTO Policy"


def test_owner_page_lookup_used_when_no_question_station():
    """When best_station is None for the question, the page-based lookup with
    token-sharing picks the right station."""
    passage_text = "You accrue 15 days of PTO per year."
    local_guides = {"Benefits.pdf": [{"page": 3, "text": passage_text}]}

    # No station matches the question tokens (question is too short / no overlap >= 2),
    # but one station has the source page and shares >= 2 tokens with the question.
    local_map = {
        "stations": [
            {
                "id": "s_pto",
                "name": "PTO Accrual",
                "line": "policies",
                "day": 1,
                "tasks": ["review pto accrual"],
                "sources": [{"doc": "Benefits.pdf", "page": 3, "quote": passage_text, "match": 95}],
            },
            {
                "id": "s_other",
                "name": "Badge Access",
                "line": "tools",
                "day": 2,
                "tasks": ["get badge"],
                "sources": [{"doc": "Benefits.pdf", "page": 3, "quote": passage_text, "match": 95}],
            },
        ]
    }

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "You accrue 15 days of PTO per year.",
            "source": 1,
            "quote": passage_text,
        })

    # Question with no strong station match
    result = ask.answer(
        "PTO accrual days?",
        local_guides,
        local_map,
        generate_fn=fake_gen,
    )
    assert result["found"] is True
    # PTO Accrual shares more tokens ("pto", "accru") with the question than Badge Access
    assert result["station"] == "PTO Accrual"


def test_tidy_see_front_desk_unchanged():
    """'If you lose your badge, see the front desk.' must pass through unchanged."""
    text = "If you lose your badge, see the front desk."
    assert ask._tidy(text) == "If you lose your badge, see the front desk."


def test_tidy_see_workday_unchanged():
    """'You can see your payslip in Workday.' must pass through unchanged."""
    text = "You can see your payslip in Workday."
    assert ask._tidy(text) == "You can see your payslip in Workday."


def test_tidy_according_to_passage_1():
    """'According to passage 1, you get 15 days of PTO.' → 'You get 15 days of PTO.'"""
    assert ask._tidy("According to passage 1, you get 15 days of PTO.") == "You get 15 days of PTO."


def test_tidy_see_pdf_page():
    """'Bring your photo ID (see Welcome.pdf, page 2).' → 'Bring your photo ID.'"""
    assert ask._tidy("Bring your photo ID (see Welcome.pdf, page 2).") == "Bring your photo ID."


def test_short_quote_one_word_gives_found_false():
    """A 1-word quote 'PTO' must trigger the short-quote guard and give found=False."""
    call_count = [0]

    def fake_gen(prompt, *, system=None, json_schema=None):
        call_count[0] += 1
        return json.dumps({
            "found": True,
            "answer": "Connect your laptop to the network.",
            "source": 1,
            "quote": "laptop",
        })

    result = ask.answer(
        "How do I connect my laptop?",
        GUIDES,
        MAP_DATA,
        generate_fn=fake_gen,
    )
    assert result["found"] is False
    assert call_count[0] == 2  # retried once


def test_near_copy_skips_supported(monkeypatch):
    """Vision insurance answer that closely mirrors the quote skips _supported."""
    # Raise if _supported is ever called
    def _must_not_call(*a):
        raise AssertionError("_supported must not be called")

    monkeypatch.setattr(ask, "_supported", _must_not_call)

    passage_text = (
        "Vision insurance is offered to all employees. "
        "Vision: VSP; one exam per year covered at 100%; $150 frame/lens allowance."
    )
    local_guides = {"Benefits.pdf": [{"page": 1, "text": passage_text}]}

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "Yes, your vision insurance provides a $150 frame/lens allowance.",
            "source": 1,
            "quote": "Vision: VSP; one exam per year covered at 100%; $150 frame/lens allowance.",
        })

    result = ask.answer(
        "Does my vision insurance cover glasses?",
        local_guides,
        {"stations": []},
        generate_fn=fake_gen,
    )
    assert result["found"] is True


def test_near_copy_negated_still_calls_supported(monkeypatch):
    """A negated answer ('You cannot get a frame/lens allowance.') does NOT match
    the affirmative quote, so _supported is still called."""
    calls = []
    monkeypatch.setattr(ask, "_supported", lambda *a: calls.append(1) or True)

    passage_text = "Vision: VSP; one exam per year covered at 100%; $150 frame/lens allowance."
    local_guides = {"Benefits.pdf": [{"page": 1, "text": passage_text}]}

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "You cannot get a frame/lens allowance.",
            "source": 1,
            "quote": passage_text,
        })

    ask.answer(
        "Does my vision insurance cover glasses?",
        local_guides,
        {"stations": []},
        generate_fn=fake_gen,
    )
    assert len(calls) >= 1


# ---------------------------------------------------------------------------
# _differing_source tests
# ---------------------------------------------------------------------------

# PTO example data: Benefits_Overview p2 says "5 business days", Employee_Handbook p3 says "3 days"
_PTO_BENEFITS_TEXT = (
    "For planned absences, provide a minimum of 5 business days notice to your manager."
)
_PTO_HANDBOOK_TEXT = (
    "notify your manager at least 3 days in advance for absences of 1-2 days."
)

_PTO_GUIDES = {
    "Benefits_Overview.pdf": [{"page": 2, "text": _PTO_BENEFITS_TEXT}],
    "Employee_Handbook.pdf": [{"page": 3, "text": _PTO_HANDBOOK_TEXT}],
}


def test_differing_source_pto_two_sources():
    """PTO example: 5 days vs 3 days gives two sources; second has differs=True and new note."""
    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "You should provide 5 days notice for planned absences.",
            "source": 1,
            "quote": _PTO_BENEFITS_TEXT,
        })

    result = ask.answer(
        "How much notice for planned absences?",
        _PTO_GUIDES,
        {"stations": []},
        generate_fn=fake_gen,
    )
    assert result["found"] is True
    assert len(result["sources"]) == 2
    assert result["sources"][0]["differs"] is False
    assert result["sources"][1]["differs"] is True
    assert result["note"] == "Your guides differ on this. Confirm with HR before you act on it."


def test_differing_source_same_number_one_source():
    """When both docs say the same number, no differing source is added."""
    text_a = "Provide 5 days notice for planned absences."
    text_b = "Give at least 5 days notice before planned absences."
    guides = {
        "DocA.pdf": [{"page": 1, "text": text_a}],
        "DocB.pdf": [{"page": 1, "text": text_b}],
    }

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "You should provide 5 days notice.",
            "source": 1,
            "quote": text_a,
        })

    result = ask.answer(
        "How much notice for planned absences?",
        guides,
        {"stations": []},
        generate_fn=fake_gen,
    )
    assert result["found"] is True
    assert len(result["sources"]) == 1
    assert result["note"] == "Written by IBM Granite from your guides."


def test_differing_source_hr_overrides_passage_skipped():
    """A passage that holds an HR overrides quote is never used as a differing source."""
    text_a = "Provide 5 days notice for planned absences."
    # The overrides quote text: the losing side that HR settled
    overrides_quote = "notify your manager at least 3 days in advance."
    text_b = "notify your manager at least 3 days in advance."
    guides = {
        "DocA.pdf": [{"page": 1, "text": text_a}],
        "DocB.pdf": [{"page": 1, "text": text_b}],
    }
    # The context has an HR-decision passage whose overrides quote matches DocB text
    context = [
        {"doc": "DocA.pdf", "page": 1, "text": text_a},
        {
            "doc": "DocA.pdf",
            "page": 1,
            "text": "HR decision for 'Absence Policy': follow this source. " + text_a,
            "hr": True,
            "overrides": overrides_quote,
            "wins": "Provide 5 days notice for planned absences.",
        },
        {"doc": "DocB.pdf", "page": 1, "text": text_b},
    ]

    source = {"doc": "DocA.pdf", "page": 1}
    result = ask._differing_source(
        "You should provide 5 days notice.",
        source,
        context,
        guides,
        "How much notice for planned absences?",
    )
    # The DocB passage contains the overrides quote, so it must be skipped
    assert result is None


def test_differing_source_different_unit_no_result():
    """When other doc uses a different unit (hours vs days), no differing source is returned."""
    text_a = "Provide 5 days notice for planned absences."
    text_b = "Provide 8 hours notice for planned absences."
    guides = {
        "DocA.pdf": [{"page": 1, "text": text_a}],
        "DocB.pdf": [{"page": 1, "text": text_b}],
    }

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "You should provide 5 days notice.",
            "source": 1,
            "quote": text_a,
        })

    result = ask.answer(
        "How much notice for planned absences?",
        guides,
        {"stations": []},
        generate_fn=fake_gen,
    )
    assert result["found"] is True
    assert len(result["sources"]) == 1
    assert result["note"] == "Written by IBM Granite from your guides."


def test_same_situation_reads_the_verdict():
    def gen(verdict):
        return lambda *a, **k: json.dumps(
            {"situation_a": "x", "situation_b": "y", "conflict": verdict}
        )

    assert _REAL_SAME("q", "a", "b", gen(True)) is True
    assert _REAL_SAME("q", "a", "b", gen(False)) is False
    assert _REAL_SAME("q", "a", "b", lambda *a, **k: "not json") is False


def test_differing_source_dropped_when_model_says_different_situation(monkeypatch):
    monkeypatch.setattr(ask, "_same_situation", lambda *a: False)

    def fake_gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "You should provide 5 days notice for planned absences.",
            "source": 1,
            "quote": _PTO_BENEFITS_TEXT,
        })

    result = ask.answer(
        "How much notice for planned absences?", _PTO_GUIDES, {"stations": []}, generate_fn=fake_gen
    )
    assert result["found"] is True
    assert len(result["sources"]) == 1
    assert result["note"] == "Written by IBM Granite from your guides."


def test_amount_qualifier_not_in_guide_is_dropped():
    guides = {"h.pdf": [{"page": 1, "text": "Notify your manager at least 3 days in advance."}]}

    def gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "Notify your manager at least 3 business days in advance.",
            "source": 1,
            "quote": "Notify your manager at least 3 days in advance.",
        })

    result = ask.answer("How much notice do I give my manager?", guides, {"stations": []},
                        generate_fn=gen)
    assert result["found"] is True
    assert result["answer"] == "Notify your manager at least 3 days in advance."


def test_amount_qualifier_from_guide_is_kept():
    text = "Give at least 5 business days notice to your manager."
    guides = {"b.pdf": [{"page": 1, "text": text}]}

    def gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "Give your manager at least 5 business days notice.",
            "source": 1,
            "quote": text,
        })

    result = ask.answer("How much notice do I give my manager?", guides, {"stations": []},
                        generate_fn=gen)
    assert result["found"] is True


def test_differing_source_found_through_the_answer_words():
    """The other guide's rule is found even when the question's words don't retrieve it."""
    guides = {
        "Benefits.pdf": [{"page": 2, "text": "Time off is flexible. For planned absences, "
                          "provide a minimum of 5 business days notice to your manager."}],
        "Handbook.pdf": [{"page": 3, "text": "Planned absences: notify your manager at least "
                          "3 days in advance for absences of 1-2 days."}],
    }

    def gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "Time off is flexible. For planned absences, provide a minimum of "
                      "5 business days notice to your manager.",
            "source": 1,
            "quote": "For planned absences, provide a minimum of 5 business days notice "
                     "to your manager.",
        })

    result = ask.answer("Is time off flexible?", guides, {"stations": []}, generate_fn=gen)
    assert result["found"] is True
    assert [s["differs"] for s in result["sources"]] == [False, True]


def test_amount_with_qualifier_and_no_bare_match_is_rejected():
    guides = {"h.pdf": [{"page": 1, "text": "Notify your manager at least 3 weeks ahead."}]}

    def gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "Notify your manager at least 3 business days ahead.",
            "source": 1,
            "quote": "Notify your manager at least 3 weeks ahead.",
        })

    result = ask.answer("How much notice do I give my manager?", guides, {"stations": []},
                        generate_fn=gen)
    assert result["found"] is False


def test_tidy_drops_internal_hr_decision_label():
    assert ask._tidy(
        "You have 24 hours from your last day to return the laptop, as per the HR decision."
    ) == "You have 24 hours from your last day to return the laptop."


def test_grounded_check_allows_due_for_a_deadline():
    text = "Complete security awareness training by the end of your first week."
    guides = {"h.pdf": [{"page": 1, "text": text}]}

    def gen(prompt, *, system=None, json_schema=None):
        return json.dumps({
            "found": True,
            "answer": "The security awareness training is due by the end of your first week.",
            "source": 1,
            "quote": text,
        })

    result = ask.answer("When is security awareness training due?", guides, {"stations": []},
                        generate_fn=gen)
    assert result["found"] is True


_TFA_IT = "Two-factor authentication is mandatory. You must complete 2FA setup by the end of Day 1."
_TFA_SEC = "New employees must complete 2FA enrollment within their first week of joining."
_TFA_GUIDES = {
    "IT_Setup_Guide.pdf": [{"page": 1, "text": _TFA_IT}],
    "Security_Policy.pdf": [{"page": 1, "text": _TFA_SEC}],
}


def _tfa_map(resolution):
    return {"stations": [{
        "id": "2fa", "name": "Set up Two-Factor Authentication", "line": "tools", "day": 1,
        "tasks": ["Install Okta Verify and enroll two-factor authentication"], "sources": [],
        "conflict": {
            "a": {"doc": "IT_Setup_Guide.pdf", "page": 1,
                  "quote": "Two-factor authentication is mandatory."},
            "b": {"doc": "Security_Policy.pdf", "page": 1, "quote": _TFA_SEC},
            "resolution": resolution,
        },
    }]}


def _answers_from_it_guide(prompt, *, system=None, json_schema=None):
    return json.dumps({
        "found": True,
        "answer": "You must complete 2FA setup by the end of Day 1.",
        "source": next(
            int(m.group(1)) for m in re.finditer(r"\[(\d+)\] \(IT_Setup_Guide\.pdf", prompt)
        ),
        "quote": "You must complete 2FA setup by the end of Day 1.",
    })


def test_answer_from_overruled_page_is_refused_when_hr_picked_the_other_side():
    result = ask.answer("When is the two-factor authentication setup deadline?", _TFA_GUIDES,
                        _tfa_map("b"), generate_fn=_answers_from_it_guide)
    assert result["found"] is False


def test_unsettled_conflict_shows_the_other_side():
    result = ask.answer("When is the two-factor authentication setup deadline?", _TFA_GUIDES,
                        _tfa_map(None), generate_fn=_answers_from_it_guide)
    assert result["found"] is True
    assert [(s["doc"], s["differs"]) for s in result["sources"]] == [
        ("IT_Setup_Guide.pdf", False), ("Security_Policy.pdf", True)
    ]
    assert result["confirm_with_hr"] == ["Set up Two-Factor Authentication"]
