"""EasyChair workbooks with an invalid stylesheet must still load."""

import re
import sys
import zipfile
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent / "fixtures"))

from make_fixtures import write_fixtures  # noqa: E402
from proceedings import ConferenceConfig, load_easychair_data  # noqa: E402

CONFIG = ConferenceConfig.from_json(Path(__file__).parent / "fixtures" / "chiir2027.json")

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
