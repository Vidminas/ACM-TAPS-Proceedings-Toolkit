"""
Make the Word list of the committee
===================================

Reads sheets from an Excel workbook, usually committee.xlsx from
scripts/scan_committee.py, and writes the committee for the front matter as
a .docx file. Then it reads the .docx file again and makes sure that the
names and affiliations agree with the workbook, in the same sequence. For
the fonts, see toolkit/frontmatter/committee.py.

Run the command from the root folder of the repository:

    python -m scripts.committee_to_docx --input committee.xlsx \\
        --section "Full Papers - SPC=Senior Program Committee:" \
        --section "Full Papers - PC=Program Committee:" --output committee.docx

Give --section one time for each sheet, in the sequence of the output.
Without --section, the script uses every sheet, with the sheet name as the
heading.
"""

import argparse

from toolkit.frontmatter.committee import load_sections, write_committee_docx


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", default="committee.xlsx",
                        help="Excel workbook with one sheet for each track and role (default: committee.xlsx)")
    parser.add_argument("--section", action="append", metavar="SHEET=HEADING",
                        help='Sheet and heading, e.g. "Full Papers - SPC=Senior Program Committee:". '
                             "Repeat in output order. Default: every sheet.")
    parser.add_argument("--output", default="committee.docx", help="Word file to write")
    args = parser.parse_args(argv)
    write_committee_docx(load_sections(args.input, args.section), args.output)


if __name__ == "__main__":
    main()
