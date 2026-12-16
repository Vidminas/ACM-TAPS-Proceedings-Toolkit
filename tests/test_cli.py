"""Regression tests for scripts/easychair_to_acm.py."""

import pytest

from scripts import easychair_to_acm
from make_fixtures import CONFIG_2027, REPO_ROOT as ROOT, write_export, write_fixtures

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


def test_rejected_paper_is_an_error_and_the_output_folder_is_created(tmp_path):
    source = write_export(tmp_path, [{"#": 1, "Track name": "Short", "Title": "T", "Authors": "Ann Lee",
                                      "Decision": "reject"}], fmt="xlsx")
    out = tmp_path / "new" / "folder" / "out.xml"
    assert easychair_to_acm.main(["--config", CONFIG, "--input", str(source), "--format", "xml",
                                  "--proceeding_id", "x", "--paper_id", "1", "--output", str(out)]) == 1
    log = out.with_name("out.xml.log").read_text(encoding="utf-8")
    assert "No accepted submissions. Decisions found: reject (1)" in log
