"""Regression tests for scripts/easychair_to_acm.py."""

import pytest

from scripts import easychair_to_acm
from make_fixtures import CONFIG_2027, REPO_ROOT as ROOT, write_fixtures

CONFIG = str(CONFIG_2027)


@pytest.mark.parametrize("output", [str(ROOT), str(ROOT / "out"), "."])
def test_output_inside_repository_is_refused(output, tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    files = write_fixtures(tmp_path)
    with pytest.raises(SystemExit) as exit_info:
        easychair_to_acm.main(["--config", CONFIG, "--input", str(files["xlsx"]), "--format", "csv",
                               "--event_id", "1234567", "--output", output])
    assert exit_info.value.code == 2
    assert not (ROOT / "out").exists() and not list(ROOT.glob("CHIIR-*.csv"))


def test_output_is_required(tmp_path):
    files = write_fixtures(tmp_path)
    with pytest.raises(SystemExit):
        easychair_to_acm.main(["--config", CONFIG, "--input", str(files["xlsx"]), "--format", "csv",
                               "--event_id", "1234567"])


def test_output_outside_repository_is_written(tmp_path):
    files = write_fixtures(tmp_path / "data")
    out = tmp_path / "output"
    easychair_to_acm.main(["--config", CONFIG, "--input", str(files["xlsx"]), "--format", "csv",
                           "--event_id", "1234567", "--output", str(out)])
    assert (out / "CHIIR-2027-All-Papers.csv").exists()
