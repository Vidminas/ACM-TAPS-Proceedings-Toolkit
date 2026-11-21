"""Regression tests for toolkit.acm_erights.crosscheck."""

from make_fixtures import CONFIG_2027, author_row, write_export

from toolkit import ConferenceConfig, check_xml_against_source, export_to_xml, load_easychair_data
from toolkit.acm_erights.crosscheck import names_in_order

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

