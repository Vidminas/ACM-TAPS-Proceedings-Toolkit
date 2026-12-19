"""
EasyChair → ACM eRights CSV / ACM XML / lists / heading preview
================================================================

Command-line version of steps 3–7 of the runbook notebook
(proceedings.ipynb). It uses the same per-year settings file as the
notebook (--config config/chiir2027.json), so the same run can be
repeated headlessly. Run it from the root folder of the repository.

Input is the EasyChair export, from Conference → Conference data download, with
the tables Submissions, Authors and Submission files: the Excel workbook, or the
three CSV files in this sequence (submission.csv author.csv submission_file.csv).

Usage:
    # eRights CSV files (one per paper type + combined) for upload
    python -m scripts.easychair_to_acm --config config/chiir2027.json --input export.xlsx \\
        --format csv --event_id 1234567 --output ~/CHIIR2027-proceedings/output/

    # ACM/Sheridan XML
    python -m scripts.easychair_to_acm --config config/chiir2027.json --input export.xlsx \\
        --format xml --proceeding_id 2027-CHIIR --output ~/CHIIR2027-proceedings/output/chiir2027.xml

    # Heading preview to send to authors before eRights
    python -m scripts.easychair_to_acm --config config/chiir2027.json --input export.xlsx \\
        --format preview --output ~/CHIIR2027-proceedings/output/headings.txt

    # Re-issue one paper after it was removed from TAPS/eRights
    python -m scripts.easychair_to_acm --config config/chiir2027.json --input export.xlsx \\
        --format csv --event_id 1234567 --paper_id 42 --output ~/CHIIR2027-proceedings/output/reissue-42/
"""

import argparse
import logging
import sys
from pathlib import Path

from toolkit import (
    ConferenceConfig,
    check_csv_against_source,
    check_erights_csv,
    check_xml_against_source,
    export_preview,
    export_to_erights_csv,
    export_to_text,
    export_to_xml,
    load_acm_open_members,
    load_affiliation_mapping,
    load_easychair_data,
    print_summary,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def inside_repository(path) -> bool:
    """True if path is in this repository (where author data must not go)."""
    resolved = Path(path).expanduser().resolve()
    return resolved == REPO_ROOT or REPO_ROOT in resolved.parents


def setup_logging(log_file: str) -> logging.Logger:
    """
    Set up logging to both console and file.

    Console: INFO level and above
    File: All levels including DEBUG

    Args:
        log_file: Path to log file

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger("easychair_to_acm")
    logger.setLevel(logging.DEBUG)

    # Clear existing handlers
    if logger.handlers:
        logger.handlers.clear()

    # Console handler - INFO and above
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter("%(message)s"))

    # File handler - DEBUG and above
    file_handler = logging.FileHandler(log_file, mode="w", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    return logger


def report_crosscheck(problems, logger: logging.Logger) -> bool:
    """Log cross-check results; return True if they passed."""
    logger.info("")
    logger.info("=" * 80)
    logger.info("CROSS-CHECK AGAINST EASYCHAIR EXPORT")
    logger.info("=" * 80)
    if not problems:
        logger.info("✓ Output matches the EasyChair export")
        return True
    for problem in problems:
        logger.error(f"  ✗ {problem}")
    return False


def main(argv=None):
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Convert an EasyChair export to ACM eRights CSV, ACM XML, text/markdown lists or a heading preview",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Usage:")[1],
    )
    parser.add_argument("--config", required=True, metavar="JSON",
                        help="Settings of the year, e.g. config/chiir2027.json")
    parser.add_argument("--input", required=True, nargs="+", metavar="FILE",
                        help="EasyChair Excel workbook, or the CSV files submission.csv author.csv "
                             "submission_file.csv (tables Submissions, Authors and Submission files)")
    parser.add_argument("--format", choices=["csv", "xml", "txt", "md", "preview"], default="csv",
                        help="Output format (default: csv)")
    parser.add_argument("--output", required=True, metavar="PATH",
                        help="Output file (xml/txt/md/preview) or folder (csv), outside this repository")
    parser.add_argument("--event_id", metavar="ID",
                        help="ACM event ID from the eRights confirmation email (required for csv)")
    parser.add_argument("--proceeding_id", metavar="ID",
                        help="ACM proceeding ID, e.g. '2027-CHIIR' (required for xml)")
    parser.add_argument("--source", default="EasyChair",
                        help="Source system name for XML metadata (default: 'EasyChair')")
    parser.add_argument("--track", default=None, metavar="NAME",
                        help="Export ONLY papers from this EasyChair track (exact, case-sensitive)")
    parser.add_argument("--paper_id", type=int, default=None, metavar="ID",
                        help="Export ONLY this submission number (for re-issuing one paper)")
    parser.add_argument("--submission_date", default=None, metavar="DATE",
                        help="Override submission date for all papers, e.g. '22-OCT-2026'")
    parser.add_argument("--approval_date", default=None, metavar="DATE",
                        help="Override approval/notification date for all papers, e.g. '01-DEC-2026'")
    parser.add_argument("--section_column", default=None, metavar="COLUMN",
                        help="Submissions column to use for the ACM section tag (default: empty)")
    parser.add_argument("--affiliation_mapping", default=None, metavar="JSON",
                        help="Canonicalise affiliations with this map (e.g. config/affiliations_mapping.json)")
    parser.add_argument("--acm_open_members", default=str(REPO_ROOT / "config" / "acm_open_members.json"),
                        metavar="JSON",
                        help="ACM Open members, for the choice of the contact author and the ACM Open warnings "
                             "(default: config/acm_open_members.json; '' to turn off)")
    parser.add_argument("--no-validation", action="store_true",
                        help="Skip the cross-check against the EasyChair export")
    args = parser.parse_args(argv)

    source = args.input[0] if len(args.input) == 1 else args.input
    if args.format == "csv" and not args.event_id:
        parser.error("--event_id is required for --format csv")
    if args.format == "xml" and not args.proceeding_id:
        parser.error("--proceeding_id is required for --format xml")

    if inside_repository(args.output):
        parser.error("--output is inside the repository; the files contain author data, "
                     "so write them to a folder outside it (e.g. ~/CHIIR2027-proceedings/output)")
    args.output = str(Path(args.output).expanduser())
    if args.format == "csv":
        Path(args.output).mkdir(parents=True, exist_ok=True)
        log_file = str(Path(args.output) / "export.log")
    else:
        expected_ext = ".txt" if args.format == "preview" else f".{args.format}"
        if not args.output.endswith(expected_ext):
            args.output = f"{args.output}{expected_ext}"
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        log_file = args.output + ".log"

    logger = setup_logging(log_file)
    config = ConferenceConfig.from_json(args.config)
    mapping = load_affiliation_mapping(args.affiliation_mapping) if args.affiliation_mapping else None
    acm_open_members = load_acm_open_members(args.acm_open_members) if args.acm_open_members else None

    logger.info("=" * 80)
    logger.info(f"{config.label}: EASYCHAIR TO {args.format.upper()}")
    logger.info("=" * 80)
    logger.info(f"Output: {args.output}")
    logger.info(f"Log file: {log_file}")
    logger.info("")

    try:
        export = load_easychair_data(
            source,
            config,
            track_filter=args.track,
            paper_id_filter=args.paper_id,
            proceeding_id=args.proceeding_id,
            submission_date_override=args.submission_date,
            approval_date_override=args.approval_date,
            section_column=args.section_column,
            affiliation_mapping=mapping,
            acm_open_members=acm_open_members,
            logger=logger,
        )

        crosscheck_ok = True
        paper_ids = [args.paper_id] if args.paper_id is not None else None
        if args.format == "xml":
            export_to_xml(export, args.output, source=args.source, logger=logger)
            if not args.no_validation:
                crosscheck_ok = report_crosscheck(
                    check_xml_against_source(source, config, args.output, paper_ids, mapping, args.track), logger
                )
        elif args.format == "csv":
            written = export_to_erights_csv(export, args.output, args.event_id, config, logger=logger)
            if not args.no_validation:
                crosscheck_ok = report_crosscheck(
                    [p for path in written.values() for p in check_erights_csv(path)]
                    + check_csv_against_source(source, config, written["All"], paper_ids, mapping, args.track), logger
                )
        elif args.format == "preview":
            export_preview(export, args.output, logger=logger)
        else:
            export_to_text(export, args.output, format_type=args.format, logger=logger)

        print_summary(export, logger)
        logger.info(f"Log file saved to: {log_file}")

        if export.has_errors or not crosscheck_ok:
            logger.error("")
            logger.error("Export completed with errors. Please review the log file.")
            return 1
        if export.has_warnings:
            logger.warning("")
            logger.warning("Export completed with warnings. Please review the log file.")
            return 0
        logger.info("")
        logger.info("Export completed successfully!")
        return 0

    except Exception as e:
        logger.error("")
        logger.error(f"❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
