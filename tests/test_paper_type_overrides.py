"""One EasyChair track for two paper types (CHIIR 2027: 'Workshops & Tutorials')."""

import sys
from pathlib import Path

import pandas as pd
import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).parent.parent))

from proceedings import CategoryRule, ConferenceConfig, check_xml_against_source, export_to_xml, load_easychair_data  # noqa: E402

BASE = ConferenceConfig.from_json(Path(__file__).parent / "fixtures" / "chiir2027.json")
RULES = [
    CategoryRule(field="track name", contains=["tutorial"], contains_none=["workshop"], paper_type="Tutorial"),
    CategoryRule(field="track name", contains=["workshop"], contains_none=["tutorial"], paper_type="Workshop"),
]


def config(overrides=None):
    return ConferenceConfig.model_validate({**BASE.model_dump(), "category_rules": [r.model_dump() for r in RULES],
                                            "paper_type_overrides": overrides or {}})


def write_export(tmp_path):
    submissions = pd.DataFrame([
        {"#": sid, "Track name": track, "Title": f"Paper {sid}", "Authors": "Ann Lee", "Decision": "accept"}
        for sid, track in [(10, "Workshops & Tutorials"), (11, "Workshops & Tutorials"), (12, "Tutorials")]
    ])
    authors = pd.DataFrame([
        {"Submission #": sid, "First name": "Ann", "Last name": "Lee", "Email": "ann@x.org",
         "Affiliation": "U", "Country": "UK", "Corresponding?": "✔"} for sid in (10, 11, 12)
    ])
    source = (tmp_path / "submission.csv", tmp_path / "author.csv")
    submissions.to_csv(source[0], index=False)
    authors.to_csv(source[1], index=False)
    return source


def types(export):
    return {p.submission_id: p.paper_type for t in export.tracks for p in t.papers}


def test_contains_none_keeps_rules_off_the_combined_track(tmp_path):
    export = load_easychair_data(write_export(tmp_path), config())
    assert types(export) == {12: "Tutorial"}
    assert sorted(i.paper_id for i in export.validation_issues if i.category == "uncategorised") == [10, 11]


def test_overrides_assign_papers_in_the_combined_track(tmp_path):
    source = write_export(tmp_path)
    cfg = config({10: "Workshop", 11: "Tutorial"})
    export = load_easychair_data(source, cfg)
    assert types(export) == {10: "Workshop", 11: "Tutorial", 12: "Tutorial"}
    assert [p.event_tracking_number for t in export.tracks for p in t.papers] == ["tp11", "tp12", "wk10"]
    assert not [i for i in export.validation_issues if i.category == "uncategorised"]

    out = tmp_path / "out.xml"
    export_to_xml(export, str(out))
    assert check_xml_against_source(source, cfg, out) == []


def test_overrides_must_use_known_paper_types():
    with pytest.raises(ValidationError, match="paper_type_overrides"):
        config({10: "Panel"})


def test_overrides_survive_the_json_round_trip(tmp_path):
    cfg = config({10: "Workshop"})
    cfg.to_json(tmp_path / "config.json")
    assert ConferenceConfig.from_json(tmp_path / "config.json").paper_type_overrides == {10: "Workshop"}
