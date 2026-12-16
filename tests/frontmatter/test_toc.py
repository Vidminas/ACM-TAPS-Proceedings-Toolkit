"""Regression tests for toolkit/frontmatter/toc.py."""

import pandas as pd
import pytest

from toolkit.frontmatter.toc import generate_toc, parse_other_authors


def taps_export(tmp_path, rows):
    path = tmp_path / "ExportMetadata.xlsx"
    pd.DataFrame(rows).to_excel(path, index=False)
    return str(path)


def row(order, first_author, pages, other="A Author!~!X"):
    return {"ORDER ID": order, "PAPER TYPE": "Full Paper", "TITLE": f"Paper {order}",
            "FIRST AUTHOR": first_author, "OTHER AUTHORS": other, "PDFPAGES": pages}


def test_blank_first_author_is_not_nan(tmp_path):
    _, toc = generate_toc(taps_export(tmp_path, [row(1, None, 10)]), str(tmp_path / "toc"))
    assert list(toc["Authors"]) == ["A Author"]


def test_blank_page_count_names_the_paper(tmp_path):
    path = taps_export(tmp_path, [row(1, "B", 10), row(2, "C", None)])
    with pytest.raises(ValueError, match="Paper 2"):
        generate_toc(path, str(tmp_path / "toc"))


def test_html_entities_in_coauthor_names_are_decoded():
    assert parse_other_authors("Andr&#x00E9; B!~!Uni!;!J&#x00F6;rg A!~!Uni") == ["André B", "Jörg A"]
