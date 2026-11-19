"""The per-year settings in conferences/ load, and their rules give the
expected paper type for each known EasyChair track."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from proceedings import ConferenceConfig  # noqa: E402

CONFERENCES = ROOT / "conferences"


@pytest.mark.parametrize("path", sorted(CONFERENCES.glob("*.json")), ids=lambda p: p.name)
def test_config_file_loads_and_names_its_year(path):
    config = ConferenceConfig.from_json(path)
    assert path.stem == f"{config.name.lower()}{config.year}"


def test_notebook_loads_this_years_config():
    import nbformat

    notebook = nbformat.read(ROOT / "chiir2027_proceedings.ipynb", as_version=4)
    code = "\n".join(c.source for c in notebook.cells if c.cell_type == "code")
    assert 'REPO_ROOT / "conferences" / "chiir2027.json"' in code


@pytest.mark.parametrize("track, expected", [
    ("Full & Perspective", "Full Paper"),
    ("Short", "Short Paper"),
    ("Industry", "Industry Paper"),
    ("DC", "Doctoral Consortium"),
    ("  short ", "Short Paper"),            # case and extra spaces are ignored
    ("Workshops & Tutorials", None),        # set in paper_type_overrides
    ("Demo, Design & Resource", None),      # set in paper_type_overrides
    ("Short Papers", None),                 # exact names only: no partial matches
    ("CHIIR 2026 DC", None),                # earlier years use their own config
])
def test_2027_track_rules(track, expected):
    config = ConferenceConfig.from_json(CONFERENCES / "chiir2027.json")
    assert config.categorize({"#": 1, "Track name": track}) == expected


@pytest.mark.parametrize("track, form_fields, expected", [
    ("CHIIR 2026 PC", "(Category) Resource Paper", "Full Paper"),
    ("CHIIR 2026 PC", "(Category) Demonstration Paper", "Demonstration Paper"),
    ("CHIIR 2026 PC", "(Category) Short Paper", "Short Paper"),
    ("CHIIR 2026 PC", None, "Full Paper"),
    ("CHIIR 2026 DC", None, "Doctoral Consortium"),
    ("CHIIR 2026 Tutorials", None, "Tutorial"),
    ("CHIIR 2026 Workshops", None, "Workshop"),
])
def test_2026_rules(track, form_fields, expected):
    config = ConferenceConfig.from_json(CONFERENCES / "chiir2026.json")
    assert config.categorize({"#": 1, "Track name": track, "Form fields": form_fields}) == expected
