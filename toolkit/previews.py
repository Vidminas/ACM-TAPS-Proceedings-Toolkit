"""
Previews and lists before the upload
====================================

- heading_previews / export_preview: one block for each paper, with the data
  that TAPS will print in the heading and the contact author. Send each block
  to the contact author.
- export_to_text: a list of papers and authors (txt or md).
- print_summary: counts, paper types and data-quality issues, to the log.
"""

import logging
from pathlib import Path
from typing import Dict, List, Literal, Optional

from .affiliations import clean_affiliation_string
from .model import ProceedingsExport


def export_to_text(
    export: ProceedingsExport,
    output_file: str,
    format_type: Literal["txt", "md"] = "txt",
    logger: Optional[logging.Logger] = None
) -> None:
    """
    Export proceedings to text or markdown format.

    Args:
        export: Validated ProceedingsExport object
        output_file: Output file path
        format_type: Output format ("txt" or "md")
        logger: Optional logger instance
    """
    if logger is None:
        logger = logging.getLogger(__name__)

    logger.info(f"Generating {format_type.upper()} output...")

    with open(output_file, "w", encoding="utf-8") as f:
        for track_idx, track in enumerate(export.tracks):
            # Track header
            if format_type == "md":
                f.write(f"# {track.section_name}\n")
            else:
                f.write(f"{track.section_name}\n")

            # Papers
            for paper in track.papers:
                if format_type == "md":
                    f.write(f"## {paper.title}\n")
                else:
                    f.write(f"{paper.title}\n")

                for author in paper.authors:
                    if author.affiliation:
                        f.write(f"{author.full_name}, {author.affiliation}\n")
                    else:
                        f.write(f"{author.full_name}\n")

                f.write("\n")

            # Extra blank line between tracks (but not after the last track)
            if track_idx < len(export.tracks) - 1:
                f.write("\n")

    logger.info(f"✓ {format_type.upper()} file generated: {output_file}")


def heading_previews(export: ProceedingsExport) -> List[Dict[str, str]]:
    """
    One block per paper showing what will be uploaded to eRights, i.e. what
    TAPS will print in the paper heading, and who receives ACM's emails.

    Returns:
        List of dicts with paper_id, tracking_number, contact_name, contact_email, text
    """
    previews = []
    for track in export.tracks:
        for paper in track.papers:
            contact = paper.corresponding_authors[0] if paper.corresponding_authors else None
            lines = [
                f"Paper #{paper.submission_id} ({paper.event_tracking_number}) — {paper.paper_type}",
                paper.title,
                "",
            ]
            for seq, author in enumerate(paper.authors, start=1):
                institution = clean_affiliation_string(author.affiliation) or "(no affiliation)"
                country = author.country or "(no country)"
                marker = "   ← contact author (receives ACM emails)" if author is contact else ""
                lines.append(f"  {seq}. {author.full_name}{marker}")
                lines.append(f"     {institution}, {country}")
                lines.append(f"     {author.email or '(no email)'}")
            previews.append({
                "paper_id": str(paper.submission_id),
                "tracking_number": paper.event_tracking_number or "",
                "contact_name": contact.full_name if contact else "",
                "contact_email": (contact.email or "") if contact else "",
                "text": "\n".join(lines),
            })
    return previews


def export_preview(
    export: ProceedingsExport,
    output_file: str,
    logger: Optional[logging.Logger] = None
) -> None:
    """Write all heading previews to a text file."""
    if logger is None:
        logger = logging.getLogger(__name__)
    blocks = [p["text"] for p in heading_previews(export)]
    Path(output_file).write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    logger.info(f"✓ Heading preview generated: {output_file}")


def print_summary(
    export: ProceedingsExport,
    logger: logging.Logger
) -> None:
    """
    Print a summary of the export.

    Args:
        export: ProceedingsExport to summarize
        logger: Logger instance
    """
    logger.info("")
    logger.info("=" * 80)
    logger.info("EXPORT SUMMARY")
    logger.info("=" * 80)
    logger.info("")
    if export.decision_counts:
        logger.info("EasyChair decisions:")
        for decision, count in export.decision_counts.items():
            logger.info(f"  {decision:<30} {count:>4}")
        logger.info("")
    logger.info(f"✓ Total papers exported: {export.total_papers}")
    logger.info(f"✓ Total author entries: {export.total_authors}")
    logger.info(f"✓ Unique authors: {export.unique_authors}")
    if export.total_papers > 0:
        logger.info(f"✓ Average authors per paper: {export.total_authors / export.total_papers:.1f}")
    if export.unique_authors > 0:
        logger.info(f"✓ Average papers per author: {export.total_authors / export.unique_authors:.2f}")

    logger.info("")
    logger.info("-" * 80)
    logger.info("TRACK NAME MAPPING")
    logger.info("-" * 80)
    for track in export.tracks:
        logger.info(f"  {track.original_name}")
        logger.info(f"    → {track.section_name} ({track.paper_count} paper{'s' if track.paper_count != 1 else ''})")

    logger.info("")
    logger.info("-" * 80)
    logger.info("PAPERS BY SECTION")
    logger.info("-" * 80)
    for section, count in sorted(
        export.papers_by_track.items(), key=lambda x: x[1], reverse=True
    ):
        logger.info(f"  {section}: {count}")

    # Print validation issues
    logger.info("")
    logger.info("-" * 80)
    logger.info("DATA QUALITY")
    logger.info("-" * 80)

    # Count issues by severity
    info_count = sum(1 for i in export.validation_issues if i.severity == "info")

    if export.has_errors:
        logger.error(f"  ✗ {export.error_count} error(s) found")
    if export.has_warnings:
        logger.warning(f"  ⚠ {export.warning_count} warning(s) found")
    if info_count > 0:
        logger.info(f"  ℹ {info_count} informational notice(s)")

    if not export.has_errors and not export.has_warnings:
        logger.info("  ✓ No critical data quality issues detected")
        if info_count > 0:
            logger.info("  → Some informational notices present (see log for details)")
    else:
        # Group issues by category
        issues_by_category = {}
        for issue in export.validation_issues:
            if issue.category not in issues_by_category:
                issues_by_category[issue.category] = []
            issues_by_category[issue.category].append(issue)

        for category, issues in sorted(issues_by_category.items()):
            severity_counts = {}
            for issue in issues:
                severity_counts[issue.severity] = severity_counts.get(issue.severity, 0) + 1

            severity_str = ", ".join(f"{count} {sev}" for sev, count in severity_counts.items())
            logger.info(f"  • {category}: {len(issues)} ({severity_str})")

        logger.info(f"  → Check log file for complete details")

        # Print first few issues at DEBUG level
        logger.debug("")
        logger.debug("=" * 80)
        logger.debug("VALIDATION ISSUES DETAILS")
        logger.debug("=" * 80)
        logger.debug("")
        logger.debug("Note: 'info' level issues are informational and often legitimate")
        logger.debug("      'warning' level issues may need review")
        logger.debug("      'error' level issues must be fixed")
        logger.debug("")
        for issue in export.validation_issues[:20]:
            logger.debug(str(issue))
            if issue.details:
                for key, value in issue.details.items():
                    logger.debug(f"  {key}: {value}")
            logger.debug("")
        if len(export.validation_issues) > 20:
            logger.debug(f"... and {len(export.validation_issues) - 20} more issues")

    logger.info("")
    logger.info("=" * 80)
