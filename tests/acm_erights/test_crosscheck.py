"""Regression tests for toolkit.acm_erights.crosscheck."""

import xml.etree.ElementTree as ET

from make_fixtures import CONFIG_2027, author_row, write_export

from toolkit import ConferenceConfig, check_xml_against_source, export_to_xml, load_easychair_data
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
