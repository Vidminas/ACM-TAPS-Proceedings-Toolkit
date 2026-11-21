"""
Make the table of contents from TAPS
====================================

Reads the TAPS file ExportMetadata.xlsx and writes a table of contents with
cumulative page numbers, as <output_name>.txt and <output_name>.csv.

Run the command from the root folder of the repository:

    python -m scripts.taps_to_toc ExportMetadata.xlsx [output_name]

output_name defaults to 'chiir_toc' (chiir_toc.txt and chiir_toc.csv).
For the columns that TAPS must supply, see toolkit/frontmatter/toc.py.
"""

import os
import sys

from toolkit.frontmatter.toc import generate_toc


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 1
    output_stem = argv[1] if len(argv) > 1 else "chiir_toc"
    # Strip a trailing extension if the user passed a full filename
    if "." in os.path.basename(output_stem):
        output_stem = os.path.splitext(output_stem)[0]
    generate_toc(argv[0], output_stem)
    return 0


if __name__ == "__main__":
    sys.exit(main())
