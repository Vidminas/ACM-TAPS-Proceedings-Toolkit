"""Submissions ticked as deleted in EasyChair are not exported."""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from proceedings import ConferenceConfig, check_xml_against_source, export_to_xml, load_easychair_data  # noqa: E402

CONFIG = ConferenceConfig.from_json(Path(__file__).parent / "fixtures" / "chiir2027.json")


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_deleted_accepted_submission_is_skipped(tmp_path, fmt):
    submissions = pd.DataFrame([
        {"#": sid, "Track name": "CHIIR 2027 PC", "Title": f"Paper {sid}", "Authors": "Ann Lee",
         "Form fields": "(Category) Full Paper", "Decision": "accept", "Deleted": deleted}
        for sid, deleted in [(1, ""), (2, "✔")]
    ])
    authors = pd.DataFrame([
        {"Submission #": sid, "First name": "Ann", "Last name": "Lee", "Email": "ann@x.org",
         "Affiliation": "U", "Country": "UK", "Corresponding?": "✔"}
        for sid in (1, 2)
    ])
    if fmt == "csv":
        source = (tmp_path / "submission.csv", tmp_path / "author.csv")
        submissions.to_csv(source[0], index=False)
        authors.to_csv(source[1], index=False)
    else:
        source = tmp_path / "export.xlsx"
        with pd.ExcelWriter(source) as writer:
            submissions.to_excel(writer, sheet_name="Submissions", index=False)
            authors.to_excel(writer, sheet_name="Authors", index=False)

    export = load_easychair_data(source, CONFIG)
    assert [p.submission_id for t in export.tracks for p in t.papers] == [1]
    assert export.decision_counts == {"accept": 1}
    assert [i.category for i in export.validation_issues if i.category == "deleted_submissions_skipped"]

    out = tmp_path / "out.xml"
    export_to_xml(export, str(out))
    assert check_xml_against_source(source, CONFIG, out) == []
