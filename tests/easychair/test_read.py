"""Reading the EasyChair export (toolkit/easychair/read.py): workbooks with an
invalid stylesheet load, and submissions ticked as deleted are not exported."""

import re
import zipfile
from pathlib import Path

import openpyxl
import pytest

from make_fixtures import CONFIG_2027, TICK, fixture_config, issues, papers, write_export, write_fixtures
from toolkit import ConferenceConfig, check_xml_against_source, export_to_xml, load_easychair_data


# --- Workbooks with an invalid stylesheet -----------------------------------

CONFIG = fixture_config()

# EasyChair writes colours with 10 hex digits; the standard allows 6 or 8.
EASYCHAIR_FILL = '<fill><patternFill patternType="solid"><fgColor rgb="0000FF0000"/></patternFill></fill>'


def with_easychair_stylesheet(source: Path, target: Path) -> Path:
    """Copy a workbook, adding a fill with an EasyChair-style colour to styles.xml."""
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "xl/styles.xml":
                styles = data.decode("utf-8")
                count = int(re.search(r'<fills count="(\d+)"', styles).group(1))
                styles = re.sub(r'<fills count="\d+">', f'<fills count="{count + 1}">{EASYCHAIR_FILL}', styles)
                data = styles.encode("utf-8")
            dst.writestr(item, data)
    return target


def test_workbook_with_easychair_colours_loads(tmp_path):
    files = write_fixtures(tmp_path / "data")
    broken = with_easychair_stylesheet(files["xlsx"], tmp_path / "easychair.xlsx")

    # The fixture reproduces the problem: openpyxl refuses this workbook
    with pytest.raises(ValueError, match="stylesheet"):
        openpyxl.load_workbook(broken)

    reference = load_easychair_data(files["xlsx"], CONFIG)
    export = load_easychair_data(broken, CONFIG)
    assert export.model_dump() == reference.model_dump()
    assert export.total_papers == 6


# --- Deleted submissions ----------------------------------------------------

CONFIG_2027_RULES = ConferenceConfig.from_json(CONFIG_2027)  # without the fixture overrides


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_deleted_accepted_submission_is_skipped(tmp_path, fmt):
    source = write_export(tmp_path, [
        {"#": sid, "Track name": "Full & Perspective", "Title": f"Paper {sid}", "Authors": "Ann Lee",
         "Decision": "accept", "Deleted": deleted}
        for sid, deleted in [(1, ""), (2, TICK)]
    ], fmt=fmt)

    export = load_easychair_data(source, CONFIG_2027_RULES)
    assert list(papers(export)) == [1]
    assert export.decision_counts == {"accept": 1}
    assert issues(export, "deleted_submissions_skipped")

    out = tmp_path / "out.xml"
    export_to_xml(export, str(out))
    assert check_xml_against_source(source, CONFIG_2027_RULES, out) == []
