"""Regression tests for toolkit.acm_erights.crosscheck."""

import xml.etree.ElementTree as ET

from make_fixtures import CONFIG_2027, author_row, write_export

from toolkit import (ConferenceConfig, check_csv_against_source, check_xml_against_source, export_to_erights_csv,
                     export_to_xml, load_easychair_data)
from toolkit.acm_erights.crosscheck import names_in_order
from toolkit.acm_erights.xml_checks import contact_author_problems

CONFIG = ConferenceConfig.from_json(CONFIG_2027)


def test_names_in_order():
    assert names_in_order(["ann lee", "martin king, jr.", "bo chen"], "Ann Lee, Martin King, Jr. and Bo Chen")
    assert not names_in_order(["bo chen", "ann lee"], "Ann Lee and Bo Chen")
    assert not names_in_order(["ann lee", "eve stone"], "Ann Lee and Bo Chen")


def test_name_with_comma_passes_crosscheck(tmp_path):
    source = write_export(
        tmp_path,
        [{"#": 1, "Track name": "Full & Perspective", "Title": "T",
          "Authors": "Ann Lee, Martin King, Jr. and Bo Chen", "Decision": "accept"}],
        [author_row(1), author_row(1, "Bo", "Chen", "bo@x.org", corresponding=False),
         author_row(1, "Martin", "King, Jr.", "mk@x.org", corresponding=False)],
    )

    export = load_easychair_data(source, CONFIG)
    out = tmp_path / "out.xml"
    export_to_xml(export, str(out))
    assert check_xml_against_source(source, CONFIG, out) == []


def test_contact_author_problems_needs_exactly_one_contact_per_paper():
    def paper(tracking, *flags):
        authors = "".join(f"<author><contact_author>{f}</contact_author></author>" for f in flags)
        return f"<paper><event_tracking_number>{tracking}</event_tracking_number><authors>{authors}</authors></paper>"

    root = ET.fromstring(f"<erights_record>{paper('fp1', 'Y', 'N')}{paper('fp2', 'N', 'N')}"
                         f"{paper('fp3', 'Y', 'Y')}</erights_record>")
    problems = contact_author_problems(root)
    assert [p.split()[1] for p in problems] == ["fp2", "fp3"]
    assert "0 contact authors" in problems[0] and "2 contact authors" in problems[1]


def exported(tmp_path, submissions, authors=None, **options):
    """(source, XML file, combined CSV file) for a small export."""
    source = write_export(tmp_path, submissions, authors)
    export = load_easychair_data(source, CONFIG, **options)
    export_to_xml(export, str(tmp_path / "out.xml"))
    written = export_to_erights_csv(export, tmp_path / "csv", "1234567", CONFIG)
    return source, tmp_path / "out.xml", written["All"]


def submission(number, track="Short", authors="Ann Lee"):
    return {"#": number, "Track name": track, "Title": "T", "Authors": authors, "Decision": "accept"}


def test_same_name_coauthors_and_single_names_pass(tmp_path):
    authors = [author_row(1, "Wei", "Li", "a@x.org"),
               {**author_row(1, "Wei", "Li", "B@y.org", False), "Affiliation": "V"},
               author_row(1, "", "Suharto", "s@x.org", False)]
    source, xml_file, csv_file = exported(tmp_path, [submission(1, authors="Wei Li, Wei Li and Suharto")], authors)
    assert check_xml_against_source(source, CONFIG, xml_file) == []
    assert check_csv_against_source(source, CONFIG, csv_file) == []
    assert "Suharto" in csv_file.read_text(encoding="utf-8")


def test_track_filter_limits_the_expected_papers(tmp_path):
    source, xml_file, csv_file = exported(tmp_path, [submission(1), submission(2, "Industry")], track_filter="Short")
    for check, path in ((check_xml_against_source, xml_file), (check_csv_against_source, csv_file)):
        assert check(source, CONFIG, path, track_filter="Short") == []
        assert "missing from the output" in check(source, CONFIG, path)[0]


def test_csv_with_a_wrong_institution_or_missing_paper_is_found(tmp_path):
    source, _, csv_file = exported(tmp_path, [submission(1), submission(2)])
    rows = csv_file.read_text(encoding="utf-8").splitlines()
    csv_file.write_text(rows[0].replace(",U,", ",Other,") + "\n", encoding="utf-8")
    problems = check_csv_against_source(source, CONFIG, csv_file)
    assert len(problems) == 2 and "'Other'" in problems[0] and "Paper #2" in problems[1]
