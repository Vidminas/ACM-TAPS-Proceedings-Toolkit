"""Submissions ticked as deleted in EasyChair are not exported."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent / "fixtures"))

from make_fixtures import TICK, issues, papers, write_export  # noqa: E402
from proceedings import ConferenceConfig, check_xml_against_source, export_to_xml, load_easychair_data  # noqa: E402

CONFIG = ConferenceConfig.from_json(Path(__file__).parent / "fixtures" / "chiir2027.json")


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_deleted_accepted_submission_is_skipped(tmp_path, fmt):
    source = write_export(tmp_path, [
        {"#": sid, "Track name": "CHIIR 2027 PC", "Title": f"Paper {sid}", "Authors": "Ann Lee",
         "Form fields": "(Category) Full Paper", "Decision": "accept", "Deleted": deleted}
        for sid, deleted in [(1, ""), (2, TICK)]
    ], fmt=fmt)

    export = load_easychair_data(source, CONFIG)
    assert list(papers(export)) == [1]
    assert export.decision_counts == {"accept": 1}
    assert issues(export, "deleted_submissions_skipped")

    out = tmp_path / "out.xml"
    export_to_xml(export, str(out))
    assert check_xml_against_source(source, CONFIG, out) == []
