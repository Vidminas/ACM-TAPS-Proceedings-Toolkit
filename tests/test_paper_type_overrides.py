"""One EasyChair track for two paper types (CHIIR 2027: 'Workshops & Tutorials')."""

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent / "fixtures"))

from make_fixtures import issues, papers, write_export  # noqa: E402

from proceedings import CategoryRule, ConferenceConfig, check_xml_against_source, export_to_xml, load_easychair_data  # noqa: E402

BASE = ConferenceConfig.from_json(Path(__file__).parent / "fixtures" / "chiir2027.json")
RULES = [
    CategoryRule(field="track name", contains=["tutorial"], contains_none=["workshop"], paper_type="Tutorial"),
    CategoryRule(field="track name", contains=["workshop"], contains_none=["tutorial"], paper_type="Workshop"),
]


def config(overrides=None):
    return ConferenceConfig.model_validate({**BASE.model_dump(), "category_rules": [r.model_dump() for r in RULES],
                                            "paper_type_overrides": overrides or {}})


def combined_track_export(tmp_path):
    return write_export(tmp_path, [
        {"#": sid, "Track name": track, "Title": f"Paper {sid}", "Authors": "Ann Lee", "Decision": "accept"}
        for sid, track in [(10, "Workshops & Tutorials"), (11, "Workshops & Tutorials"), (12, "Tutorials")]
    ])


def types(export):
    return {sid: p.paper_type for sid, p in papers(export).items()}


def test_contains_none_keeps_rules_off_the_combined_track(tmp_path):
    export = load_easychair_data(combined_track_export(tmp_path), config())
    assert types(export) == {12: "Tutorial"}
    assert sorted(i.paper_id for i in issues(export, "uncategorised")) == [10, 11]


def test_overrides_assign_papers_in_the_combined_track(tmp_path):
    source = combined_track_export(tmp_path)
    cfg = config({10: "Workshop", 11: "Tutorial"})
    export = load_easychair_data(source, cfg)
    assert types(export) == {10: "Workshop", 11: "Tutorial", 12: "Tutorial"}
    assert [p.event_tracking_number for t in export.tracks for p in t.papers] == ["tp11", "tp12", "wk10"]
    assert not issues(export, "uncategorised")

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
