"""
Merge and clean the committee spreadsheets
==========================================

Reads each .xlsx and .csv file in the input folder (default: committee/).
It cleans the data, compares the files and writes one workbook,
committee.xlsx, with one sheet for each track and role. It does not change
the input files.

Run the commands from the root folder of the repository:

    # Only the general cleanup
    python -m scripts.scan_committee

    # The general cleanup and the affiliation replacements
    python -m scripts.scan_committee --mappings config/affiliations_mapping.json

    # The files of this year (which file holds which track and role)
    python -m scripts.scan_committee --layout layout.json

The layout file has this structure:

    {"file_roles":  {"fp_pc.xlsx": "PC Member (Full Papers)"},
     "file_tracks": {"fp_pc.xlsx": ["Full Papers", "PC"], "Demo PC.xlsx": ["Demos", null]},
     "track_order": ["Full Papers", "Short Papers", "Demos"]}

General rules
-------------

These rules always apply:

- Excel lock files: the script ignores files with names that start with
  "~$". Excel makes these files when a workbook is open.
- Empty rows: the script removes rows that have no first name, last name,
  email or profile.
- Profile column: if the "profile" column contains an email and the
  "email" column is empty, the script copies the profile to the "email"
  column.
- Spaces: the script changes each sequence of spaces, tabs and line breaks
  to one space. It removes spaces at the start and end of each cell. Empty
  cells (NaN or None) become "". Thus, the mapping keys do not need
  versions with line breaks.
- Capital letters of names: the script changes the first name, middle name
  and last name to title case only if the cell is fully in lower case or
  fully in upper case. It does not change names with mixed case, for
  example "de Vries" or "McDonald".
- Track chairs: the script keeps records with the role "track chair" for
  the comparisons. It does not write them to committee.xlsx. The comparison
  of the role ignores upper case and lower case.
- Merged output: in each sheet of committee.xlsx, the rows are in
  alphabetical sequence by last name, then first name, then affiliation.
  The sequence ignores upper case and lower case.

Affiliation replacements
------------------------

The replacements apply ONLY if you give --mappings PATH. Without this
option, the script does not change the affiliations.

The script compares each affiliation with the keys of the mapping file. The
comparison uses the full string, without spaces at the start and end. It
ignores upper case and lower case. If no key agrees, the affiliation does
not change. For the rules of the entries, see config/README.md.
"""

import argparse
import sys

from toolkit.easychair.committee import DEFAULT_INPUT_DIR, DEFAULT_OUTPUT_FILE, scan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", "-i", default=DEFAULT_INPUT_DIR,
                        help=f"Folder with the committee files of each track (default: {DEFAULT_INPUT_DIR})")
    parser.add_argument("--output", "-o", default=DEFAULT_OUTPUT_FILE,
                        help=f"Merged workbook to write (default: {DEFAULT_OUTPUT_FILE})")
    parser.add_argument("--no-merge", action="store_true",
                        help="Only print the report. Do not write the merged workbook.")
    parser.add_argument("--report", help="Also save the colourised report as an HTML file")
    parser.add_argument("--layout", help="JSON with the file_roles, file_tracks and track_order of this year")
    parser.add_argument("--mappings",
                        help="Affiliation map, e.g. config/affiliations_mapping.json. Without it, only the "
                             "general cleanup applies.")
    args = parser.parse_args(argv)
    return scan(args.input, args.output, no_merge=args.no_merge, layout=args.layout,
                mappings=args.mappings, report=args.report)


if __name__ == "__main__":
    sys.exit(main())
