"""
Examine ACM XML files
=====================

Analyzes ACM XML files. It finds problems in the data, similar affiliation
names and authors with more than one identity, and it calculates statistics.
For the rules, see the docstrings of toolkit/acm_erights/xml_checks.py and
xml_statistics.py.

Run the commands from the root folder of the repository:

    # Examine one XML file
    python -m scripts.check_acm_xml chiir2027.xml

    # Write reports to files (needs the tabulate library)
    python -m scripts.check_acm_xml chiir2027.xml --output chiir2027_report

    # Show the top 10 items in each list, or all items
    python -m scripts.check_acm_xml chiir2027.xml --top_k 10
    python -m scripts.check_acm_xml chiir2027.xml --top_k full

    # Examine more than one file, with combined statistics
    python -m scripts.check_acm_xml full.xml short.xml demo.xml --output combined

    # Look at the statistics interactively
    python -m scripts.check_acm_xml chiir2027.xml --interactive

    # Fill empty author fields and write a new file
    python -m scripts.check_acm_xml chiir2027.xml --complete-fields --complete-output completed.xml

CAUTION: Without --complete-output, --complete-fields changes the input file.
Keep a copy of the file before you use this option.

The --output PREFIX option writes these files:

    PREFIX_validation.txt            the problems in the data and the validation result
    PREFIX_statistics.txt            the statistics, in tables
    PREFIX_similar_affiliations.txt  the groups of similar affiliations
    PREFIX_merged_authors.txt        the authors with more than one identity

The exit status is 0 if all checks pass, and 1 if there is a critical problem.
"""

import argparse
import sys
import traceback

from toolkit.acm_erights.xml_report import (
    TABULATE_AVAILABLE,
    complete_fields_in_file,
    validate_multiple_files,
    validate_xml_file,
)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("xml_files", nargs="+", metavar="xml_file", help="Path(s) to ACM XML file(s) to examine")
    parser.add_argument("--output", "-o", metavar="PREFIX",
                        help="Prefix of the report files (needs the tabulate library)")
    parser.add_argument("--top_k", "-k", metavar="N", default="20",
                        help="Number of items in the top lists (default: 20). Use 'full' for all items.")
    parser.add_argument("--interactive", "-i", action="store_true",
                        help="After the checks, search by affiliation, author or country, and browse papers by track")
    parser.add_argument("--complete-fields", action="store_true",
                        help="Fill empty author fields (affiliations, countries) from the other papers of the same "
                             "author. CHANGES the XML file, unless you give --complete-output.")
    parser.add_argument("--complete-output", metavar="FILE",
                        help="Output file for --complete-fields (default: change the input file)")
    args = parser.parse_args(argv)

    if args.output and not TABULATE_AVAILABLE:
        print("Error: --output requires tabulate library. Install with: pip install tabulate", file=sys.stderr)
        return 1

    if args.complete_fields:
        if len(args.xml_files) != 1:
            print("Error: --complete-fields only works with a single XML file", file=sys.stderr)
            return 1
        return 0 if complete_fields_in_file(args.xml_files[0], args.complete_output) else 1

    try:
        if len(args.xml_files) == 1:
            passed, _, _, _ = validate_xml_file(args.xml_files[0], show_header=True, output_prefix=args.output,
                                                top_k=args.top_k, interactive=args.interactive)
        else:
            passed = validate_multiple_files(args.xml_files, output_prefix=args.output,
                                             top_k=args.top_k, interactive=args.interactive)
    except Exception as e:
        print(f"\n✗ CRITICAL ERROR: {e}", file=sys.stderr)
        traceback.print_exc()
        return 1
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
