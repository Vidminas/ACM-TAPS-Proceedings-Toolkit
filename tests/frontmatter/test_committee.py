"""Regression tests for toolkit/frontmatter/committee.py."""

import pandas as pd
import pytest
from docx import Document

from toolkit.easychair.committee import _fix_capitalization
from toolkit.frontmatter.committee import write_committee_docx


def committee_text(path):
    return [p.text for p in Document(path).paragraphs if p.text]


def test_affiliation_with_parentheses_round_trips(tmp_path):
    rows = pd.DataFrame([
        {"first name": "Li", "middle name": None, "last name": "Wei",
         "affiliation": "Harbin Institute of Technology (Shenzhen)"},
        {"first name": "Robert (Bob)", "middle name": None, "last name": "Smith",
         "affiliation": "Example University"},
    ])
    out = tmp_path / "committee.docx"
    write_committee_docx([("Program Committee:", rows)], str(out))  # raises SystemExit on mismatch
    assert committee_text(out)[0] == "Program Committee:    Li Wei (Harbin Institute of Technology (Shenzhen))"


def test_missing_affiliation_is_omitted_not_nan(tmp_path):
    source = tmp_path / "committee.xlsx"
    pd.DataFrame([{"first name": "Ana", "last name": "Ruiz", "affiliation": ""}]).to_excel(source, index=False)
    rows = pd.read_excel(source)  # the empty cell comes back as NaN
    out = tmp_path / "committee.docx"
    write_committee_docx([("PC:", rows)], str(out))
    assert committee_text(out) == ["PC:    Ana Ruiz"]


def test_single_name_is_not_nan(tmp_path):
    rows = pd.DataFrame([{"first name": None, "last name": "Suharto", "affiliation": "V"},
                         {"first name": "Madonna", "last name": float("nan"), "affiliation": "U"}])
    out = tmp_path / "committee.docx"
    write_committee_docx([("PC:", rows)], str(out))
    assert committee_text(out) == ["PC:    Suharto (V)", "Madonna (U)"]


@pytest.mark.parametrize("raw, expected", [
    ("SMITH-JONES", "Smith-Jones"), ("O'BRIEN", "O'Brien"), ("J.R.", "J.R."), ("jean-pierre", "Jean-Pierre"),
    ("JOSÉ  ÅSA", "José Åsa"), ("de Vries", "de Vries"), ("McDonald", "McDonald"), ("", ""),
])
def test_capitals_of_names(raw, expected):
    assert _fix_capitalization(raw) == expected
