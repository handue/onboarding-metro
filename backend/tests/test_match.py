"""Tests for backend/pipeline/match.py.

Covered cases:
1. Exact quote on the correct page → match 100, page unchanged.
2. Quote with reformatted whitespace → still matches well.
3. Quote on wrong page (stated page has low score, another page has high score)
   → returned page is corrected.
4. Quote not found anywhere → match below 80, page unchanged.
5. Curly quotes and dashes are normalised before matching.
6. Empty page_texts → match 0.
"""

from __future__ import annotations

from pipeline.match import quote_match

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_PAGE_TEXTS = [
    {"page": 1, "text": "Install the VPN client before your first day at the office."},
    {"page": 2, "text": "Complete benefits enrollment within 30 days of your hire date."},
    {"page": 3, "text": "Every new hire is assigned an Onboarding Buddy from their team."},
]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_exact_match_correct_page() -> None:
    """Quote that is an exact substring of the stated page → score ~100, page unchanged."""
    quote = "Complete benefits enrollment within 30 days of your hire date."
    result = quote_match(quote, _PAGE_TEXTS, page=2)
    assert result["match"] >= 90, f"Expected high match, got {result['match']}"
    assert result["page"] == 2


def test_reformatted_whitespace_matches() -> None:
    """Extra spaces and line breaks in the quote → still scores well."""
    quote = "Complete  benefits   enrollment\nwithin 30 days of your  hire date."
    result = quote_match(quote, _PAGE_TEXTS, page=2)
    assert result["match"] >= 85, f"Expected high match after normalisation, got {result['match']}"


def test_wrong_page_corrected() -> None:
    """Quote is on page 3 but stated as page 1 → page corrected to 3, score high."""
    quote = "Every new hire is assigned an Onboarding Buddy from their team."
    result = quote_match(quote, _PAGE_TEXTS, page=1)
    # The stated page (1) has low match, page 3 has the quote
    assert result["page"] == 3, f"Expected page corrected to 3, got {result['page']}"
    assert result["match"] >= 90, f"Expected high match after correction, got {result['match']}"


def test_quote_not_found() -> None:
    """Completely fabricated quote → match below 80."""
    quote = "This sentence does not appear anywhere in the document whatsoever."
    result = quote_match(quote, _PAGE_TEXTS, page=1)
    assert result["match"] < 80, f"Expected low match for missing quote, got {result['match']}"


def test_curly_quotes_normalised() -> None:
    """Curly quotes in the quote are normalised to straight quotes for matching."""
    # Page 1 text has straight quotes; model may return curly quotes
    page_texts = [{"page": 1, "text": 'He said "install the VPN client" on day one.'}]
    quote = "\u201cinstall the VPN client\u201d on day one"  # curly double quotes
    result = quote_match(quote, page_texts, page=1)
    assert result["match"] >= 85, f"Expected high match after quote normalisation, got {result}"


def test_em_dash_normalised() -> None:
    """Em dashes in either string are normalised to hyphens before matching."""
    page_texts = [{"page": 1, "text": "Submit request — confirm with your manager."}]
    quote = "Submit request \u2014 confirm with your manager."  # em dash
    result = quote_match(quote, page_texts, page=1)
    assert result["match"] >= 90, f"Expected high match after dash normalisation, got {result}"


def test_empty_page_texts() -> None:
    """No page_texts provided → match 0, stated page returned."""
    result = quote_match("some quote", [], page=2)
    assert result == {"match": 0, "page": 2, "source_text": None}


def test_empty_quote() -> None:
    """Empty quote → match 0, stated page returned."""
    result = quote_match("", _PAGE_TEXTS, page=1)
    assert result == {"match": 0, "page": 1, "source_text": None}


# ---------------------------------------------------------------------------
# New tests (sentence scoring, list markers, source_text)
# ---------------------------------------------------------------------------


def test_two_sentences_same_page_reversed_order() -> None:
    """Two sentences of one page quoted in reverse order → >= 90, source_text joined by …"""
    page_text = (
        "Two-Factor Authentication is required on all accounts connected to Northwind systems. "
        "New employees are expected to read the handbook carefully. "
        "New employees must complete 2FA enrollment within their first week "
        "of joining Northwind Labs."
    )
    page_texts = [{"page": 1, "text": page_text}]
    # Quote stitches sentence 3 then sentence 1 (reverse order, other text between them)
    quote = (
        "New employees must complete 2FA enrollment within their first week "
        "of joining Northwind Labs. "
        "Two-Factor Authentication is required on all accounts connected to Northwind systems."
    )
    result = quote_match(quote, page_texts, page=1)
    assert result["match"] >= 90, f"Expected >= 90, got {result['match']}"
    assert result["source_text"] is not None
    assert "\u2026" in result["source_text"], "Expected ' … ' joining two segments"


def test_list_markers_stripped_from_page_and_quote() -> None:
    """Page with numbered list markers; quote without them → match >= 90."""
    page_texts = [{"page": 1, "text": "Steps: 1. Install Tailscale. 2. Log in with Okta."}]
    quote = "Install Tailscale. Log in with Okta."
    result = quote_match(quote, page_texts, page=1)
    assert result["match"] >= 90, f"Expected >= 90, got {result['match']}"


def test_source_text_keeps_original_case() -> None:
    """source_text uses the page's own capitalisation, not lower-case."""
    page_texts = [{"page": 1, "text": "Install Tailscale on your MacBook before Day 1."}]
    quote = "Install Tailscale on your MacBook before Day 1."
    result = quote_match(quote, page_texts, page=1)
    assert result["match"] >= 90
    assert result["source_text"] is not None
    # Capital letters from the page must be preserved
    assert result["source_text"][0].isupper(), "source_text should start with capital letter"
    assert "MacBook" in result["source_text"], "source_text should keep 'MacBook' capitalisation"


def test_second_sentence_not_on_page_stays_low() -> None:
    """Quote whose second sentence is not on the page → match < 90, source_text None."""
    page_texts = [
        {"page": 1, "text": "Install the VPN client before your first day at the office."}
    ]
    # Second sentence is fabricated
    quote = (
        "Install the VPN client before your first day at the office. "
        "Within 30 days of your hire date you must also complete benefits enrollment."
    )
    result = quote_match(quote, page_texts, page=1)
    assert (
        result["match"] < 90
    ), f"Expected < 90 for stitched+fabricated quote, got {result['match']}"
    assert result["source_text"] is None


def test_hyphenated_phrase_not_stripped() -> None:
    """A dash inside a phrase like '1-2 day' must not be treated as a list marker."""
    page_texts = [{"page": 1, "text": "Book a 1-2 day trip before the end of the month."}]
    quote = "Book a 1-2 day trip before the end of the month."
    result = quote_match(quote, page_texts, page=1)
    assert result["match"] >= 90, f"Expected >= 90, got {result['match']}"


def test_source_text_drops_end_of_previous_sentence() -> None:
    """A fuzzy start one word early must not pull in the previous sentence's last word."""
    page_texts = [
        {
            "page": 1,
            "text": "Complete the design system walkthrough. Within 10 Business Days "
            "Complete the first pipeline review meeting if you are on the Sales team.",
        }
    ]
    quote = (
        "Within 10 Business Days, complete the first pipeline review meeting "
        "if you are on the Sales team."
    )
    result = quote_match(quote, page_texts, page=1)
    assert result["match"] >= 90
    assert result["source_text"] is not None
    assert not result["source_text"].startswith("walkthrough")


# ---------------------------------------------------------------------------
# Lead-in comma splitting tests
# ---------------------------------------------------------------------------


def test_heading_comma_lead_in_matches() -> None:
    """Heading + comma + sentence: 'Within 10 Business Days, complete...' → match >= 90."""
    page_texts = [
        {
            "page": 1,
            "text": (
                "Within 10 Business Days\n"
                "Complete the design system walkthrough if you are a Designer."
            ),
        }
    ]
    quote = (
        "Within 10 Business Days, complete the design system walkthrough " "if you are a Designer."
    )
    result = quote_match(quote, page_texts, page=1)
    assert result["match"] >= 90, f"Expected >= 90, got {result['match']}"
    assert result["source_text"] is not None
    assert "Within 10 Business Days" in result["source_text"]
    assert "Complete the design system walkthrough" in result["source_text"]


def test_heading_comma_wrong_lead_in_stays_low() -> None:
    """Wrong lead-in before comma that is not on the page → match < 90.

    Uses 'Before Starting Your Role' — clearly absent from the page so both
    the lead-in segment and the whole-quote score fall below 90.
    """
    page_texts = [
        {
            "page": 1,
            "text": (
                "Within 10 Business Days\n"
                "Complete the design system walkthrough if you are a Designer."
            ),
        }
    ]
    quote = (
        "Before Starting Your Role, complete the design system walkthrough "
        "if you are a Designer."
    )
    result = quote_match(quote, page_texts, page=1)
    assert result["match"] < 90, f"Expected < 90 for wrong lead-in, got {result['match']}"


def test_long_first_clause_not_split_at_comma() -> None:
    """A sentence with a long first clause (> 5 words before comma) is not split."""
    page_texts = [
        {
            "page": 1,
            "text": (
                "Employees who join the engineering team in their first month "
                "must complete the onboarding checklist."
            ),
        }
    ]
    quote = (
        "Employees who join the engineering team in their first month, "
        "must complete the onboarding checklist."
    )
    result = quote_match(quote, page_texts, page=1)
    # The whole quote should still match well (it is on the page minus the comma)
    assert result["match"] >= 85, f"Expected >= 85, got {result['match']}"
