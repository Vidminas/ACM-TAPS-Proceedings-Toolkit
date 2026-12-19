"""
Load an EasyChair export into the models
========================================

Selects the accepted papers, gives each one its paper type (rules.py), puts
the authors in the sequence of Submissions.Authors, selects one contact
author and records the data-quality issues.

Usage:
    from toolkit.easychair.load import load_easychair_data

    export = load_easychair_data(
        "export.xlsx",                           # or ("submission.csv", "author.csv", "submission_file.csv")
        config,                                  # toolkit.easychair.rules.ConferenceConfig
        submission_date_override="22-JAN-2027",  # Optional
        approval_date_override="02-APR-2027",    # Optional
        section_column="Paper type"              # Optional: column for ACM section tag
    )
"""

import logging
from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd
from pydantic import ValidationError

from ..acm_open import AcmOpenMembers, acm_open_status
from ..model import (
    Author, Paper, Track, ProceedingsExport,
    validate_proceedings_export
)
from .read import Source, clean_text, drop_deleted, is_ticked, read_easychair
from .rules import ConferenceConfig


def apply_affiliation_mapping(
    authors_df: pd.DataFrame,
    mapping: Dict[str, str],
    export: ProceedingsExport,
) -> pd.Series:
    """Replace whole affiliation strings found in mapping; record each change."""
    def canonical(row):
        value = row["Affiliation"]
        new = mapping.get(value.strip().lower(), value) if value else value
        if new != value:
            export.add_issue(
                "info",
                "affiliation_canonicalised",
                f"'{value}' → '{new}'",
                paper_id=int(row["Submission #"]),
                author_name=f"{row['First name']} {row['Last name']}",
            )
        return new
    return authors_df.apply(canonical, axis=1)


def parse_acm_date(date_str: str) -> datetime:
    """
    Parse ACM date format (DD-MON-YYYY) to datetime object.

    Args:
        date_str: Date string in ACM format (e.g., "22-JAN-2026")

    Returns:
        datetime object

    Raises:
        ValueError: If date string format is invalid
    """
    try:
        return datetime.strptime(date_str, "%d-%b-%Y")
    except ValueError:
        raise ValueError(
            f"Invalid date format: '{date_str}'. "
            "Expected format: DD-MON-YYYY (e.g., '22-JAN-2026')"
        )


def parse_authors_from_string(authors_str: str) -> List[str]:
    """
    Parse author names from the Submissions.Authors column.

    Args:
        authors_str: Raw author string (e.g., "John Doe, Jane Smith and Bob Lee")

    Returns:
        List of author names in order
    """
    authors_str = clean_text(authors_str)
    authors_str = authors_str.replace(" and ", ", ")
    return [name.strip() for name in authors_str.split(",") if name.strip()]


def accepted_submissions(submissions_df: pd.DataFrame, config: ConferenceConfig) -> pd.DataFrame:
    """Rows whose decision is in config.accepted_decisions (case-insensitive)."""
    return submissions_df[submissions_df["Decision"].map(config.is_accepted)]


def decision_breakdown(submissions_df: pd.DataFrame) -> Dict[str, int]:
    """Count of submissions per EasyChair decision (blank → '(no decision)')."""
    decisions = submissions_df["Decision"].map(lambda d: clean_text(d) or "(no decision)")
    return dict(sorted(decisions.value_counts().items()))


def load_easychair_data(
    source: Source,
    config: ConferenceConfig,
    track_filter: Optional[str] = None,
    paper_id_filter: Optional[int] = None,
    proceeding_id: Optional[str] = None,
    submission_date_override: Optional[str] = None,
    approval_date_override: Optional[str] = None,
    section_column: Optional[str] = None,
    affiliation_mapping: Optional[Dict[str, str]] = None,
    acm_open_members: Optional[AcmOpenMembers] = None,
    logger: Optional[logging.Logger] = None
) -> ProceedingsExport:
    """
    Load and validate EasyChair export data.

    Args:
        source: Excel workbook path, or the paths of the CSV files (submission.csv,
            author.csv, submission_file.csv); see read_easychair
        config: Conference settings (accepted decisions, categories, paper types)
        track_filter: Optional track name to filter
        paper_id_filter: Optional paper ID to filter (submission number)
        proceeding_id: Optional ACM proceeding ID
        submission_date_override: Optional submission date to use for all papers (e.g., '22-JAN-2026')
        approval_date_override: Optional approval date to use for all papers (e.g., '02-APR-2026')
        section_column: Optional column name to use for ACM section tag (e.g., 'Paper type')
        affiliation_mapping: Optional {lower-cased affiliation: canonical name} map
            (see load_affiliation_mapping); off by default because it changes
            what authors typed, and that is what TAPS prints
        acm_open_members: Optional ACM Open members (see toolkit/acm_open.py).
            If given, they affect the choice of the contact author (see
            Paper.validate_corresponding_author), and the loader adds the ACM
            Open warnings for papers that pay an APC
        logger: Optional logger instance

    Returns:
        Validated ProceedingsExport object

    Raises:
        ValueError: If required data is invalid
        FileNotFoundError: If an input file is not found
        KeyError: If required columns are missing
    """
    if logger is None:
        logger = logging.getLogger(__name__)

    # Parse date overrides if provided
    submission_date_dt = None
    approval_date_dt = None

    if submission_date_override:
        try:
            submission_date_dt = parse_acm_date(submission_date_override)
            logger.info(f"Using submission date override: {submission_date_override}")
        except ValueError as e:
            raise ValueError(f"Invalid submission date: {e}")

    if approval_date_override:
        try:
            approval_date_dt = parse_acm_date(approval_date_override)
            logger.info(f"Using approval date override: {approval_date_override}")
        except ValueError as e:
            raise ValueError(f"Invalid approval date: {e}")

    # Initialize export object
    export = ProceedingsExport(proceeding_id=proceeding_id, conference_name=config.label,
                               acm_open_checked=bool(acm_open_members))

    logger.info(f"Loading EasyChair export: {source}")
    submissions_df, authors_df = read_easychair(source)
    submissions_df, deleted_count = drop_deleted(submissions_df)

    logger.info(
        f"Loaded {len(submissions_df)} submissions and {len(authors_df)} author records"
    )
    if deleted_count:
        logger.info(f"Skipped {deleted_count} deleted submission(s)")
        export.add_issue(
            "info",
            "deleted_submissions_skipped",
            f"Skipped {deleted_count} submission(s) marked as deleted in EasyChair",
        )
    if submissions_df["Submitter #"].isna().all():
        export.add_issue(
            "warning",
            "submitters_unknown",
            "The EasyChair export does not show who submitted the papers, so the contact authors can be different; "
            "download it again, with the table 'Submission files' ticked (for CSV files, give all three files)",
        )

    # Validate section_column if provided
    if section_column:
        if section_column not in submissions_df.columns:
            available_cols = ", ".join(map(str, submissions_df.columns[:10]))
            raise ValueError(
                f"Section column '{section_column}' not found in Submissions sheet. "
                f"Available columns: {available_cols}..."
            )
        logger.info(f"Using column '{section_column}' for ACM section tag")
    else:
        logger.info("No section column specified - section tags will be empty")

    if approval_date_dt is None and "Approval date" not in submissions_df.columns:
        export.add_issue(
            "warning",
            "missing_approval_date",
            "The EasyChair export has no approval date; set the approval date override "
            "(the notification date, DD-MON-YYYY)",
        )

    # Filter by track if specified
    if track_filter:
        submissions_df = submissions_df[submissions_df["Track name"] == track_filter]
        logger.info(f"Filtered to {len(submissions_df)} submissions in track: {track_filter}")

    # Filter by paper ID if specified
    if paper_id_filter is not None:
        submissions_df = submissions_df[submissions_df["#"] == paper_id_filter]
        if len(submissions_df) == 0:
            raise ValueError(f"Paper ID {paper_id_filter} not found in EasyChair export")
        logger.info(f"Filtered to paper ID: {paper_id_filter}")

    # Filter for accepted papers only
    export.decision_counts = decision_breakdown(submissions_df)
    submissions_df = accepted_submissions(submissions_df, config).copy()
    logger.info(f"Found {len(submissions_df)} accepted submissions")

    if len(submissions_df) == 0:
        found = ", ".join(f"{d} ({n})" for d, n in export.decision_counts.items()) or "no submissions"
        message = (f"No accepted submissions. Decisions found: {found}. "
                   f"The config accepts: {', '.join(config.accepted_decisions)}")
        logger.error(message)
        export.add_issue("error", "no_accepted_papers", message)
        return export

    # Clean text fields
    submissions_df["Title"] = submissions_df["Title"].map(clean_text)
    if "Track name" in submissions_df.columns:
        submissions_df["Track name"] = submissions_df["Track name"].map(clean_text)
    if "Keywords" in submissions_df.columns:
        submissions_df["Keywords"] = submissions_df["Keywords"].map(
            lambda x: "; ".join(str(x).split("\n")) if pd.notna(x) and x else ""
        )

    authors_df["First name"] = authors_df["First name"].map(clean_text)
    authors_df["Last name"] = authors_df["Last name"].map(clean_text)
    authors_df["Email"] = authors_df["Email"].map(
        lambda x: str(x).strip() if pd.notna(x) else ""
    )
    authors_df["Affiliation"] = authors_df["Affiliation"].map(clean_text)
    authors_df["Country"] = authors_df["Country"].map(clean_text)
    if affiliation_mapping:
        authors_df["Affiliation"] = apply_affiliation_mapping(authors_df, affiliation_mapping, export)

    # Consolidate duplicate author entries
    logger.info("Consolidating duplicate author entries...")
    authors_df = consolidate_duplicate_authors(authors_df, logger)

    # Group papers by paper type
    papers_by_type: Dict[str, List[Paper]] = defaultdict(list)
    track_names_by_type: Dict[str, List[str]] = defaultdict(list)

    # Process each submission
    for _, submission in submissions_df.iterrows():
        try:
            paper = load_paper_from_submission(
                submission,
                authors_df,
                config,
                export,
                logger,
                submission_date_override=submission_date_dt,
                approval_date_override=approval_date_dt,
                section_column=section_column,
                acm_open_members=acm_open_members,
            )
            if paper:
                papers_by_type[paper.paper_type].append(paper)
                if paper.track_name not in track_names_by_type[paper.paper_type]:
                    track_names_by_type[paper.paper_type].append(paper.track_name)
        except Exception as e:
            logger.error(f"Error loading paper #{submission['#']}: {e}")
            export.add_issue(
                "error",
                "loading_error",
                f"Failed to load paper: {str(e)}",
                paper_id=submission['#']
            )

    # Create Track objects, one per paper type, in proceedings order
    for paper_type in sorted(papers_by_type, key=config.type_order):
        track = Track(
            original_name="; ".join(t for t in track_names_by_type[paper_type] if t),
            section_name=paper_type,
            papers=sorted(papers_by_type[paper_type], key=lambda p: p.submission_id)
        )
        export.tracks.append(track)

    # Run validation
    logger.info("Running validation...")
    export = validate_proceedings_export(export)

    logger.info(f"Loaded {export.total_papers} papers across {len(export.tracks)} paper types")
    logger.info(f"Total authors: {export.total_authors}, Unique: {export.unique_authors}")

    if export.has_errors:
        logger.error(f"Found {export.error_count} error(s)")
    if export.has_warnings:
        logger.warning(f"Found {export.warning_count} warning(s)")

    return export


def consolidate_duplicate_authors(
    authors_df: pd.DataFrame,
    logger: logging.Logger
) -> pd.DataFrame:
    """
    Fill missing fields for the same author across different papers.

    This function identifies the same person across multiple papers (by name + email)
    and fills ONLY EMPTY fields. It NEVER overwrites existing values, allowing authors
    to legitimately have different affiliations/emails/countries for different papers.

    Example:
    - Paper 1: John Doe (john@mit.edu), affiliation="MIT", country="USA"
    - Paper 2: John Doe (john@mit.edu), affiliation="", country=""
    → Paper 2 gets filled: affiliation="MIT", country="USA"

    - Paper 3: John Doe (john@mit.edu), affiliation="Stanford", country="USA"
    → Paper 3 is NOT changed (existing affiliation is kept)

    Args:
        authors_df: DataFrame with author data
        logger: Logger instance

    Returns:
        Cleaned DataFrame with missing fields filled
    """
    author_corrections = 0

    def get_author_key(row):
        """
        Create a unique key for identifying the same person across papers.
        Uses name + email to identify individuals.
        """
        email = (
            row["Email"].lower().strip()
            if pd.notna(row["Email"]) and row["Email"] and row["Email"] != "nan"
            else ""
        )
        return (
            row["First name"].lower().strip(),
            row["Last name"].lower().strip(),
            email,
        )

    def is_empty_value(val):
        """Check if a field value is empty/missing."""
        return pd.isna(val) or not str(val).strip() or str(val) == "nan"

    # Group by author identity (across all papers)
    authors_df["_author_key"] = authors_df.apply(get_author_key, axis=1)

    # For each unique author, collect all non-empty values for each field
    # We'll use the first non-empty value found
    consolidated_info = {}

    for author_key, group in authors_df.groupby("_author_key"):
        if len(group) > 1:
            # Author appears in multiple papers
            info = {}
            for field in ["Email", "Country", "Web page", "Affiliation"]:
                # Find first non-empty value for this field
                best_val = ""
                for _, row in group.iterrows():
                    val = row.get(field, "")
                    if not is_empty_value(val):
                        best_val = val
                        break  # Use first non-empty value found
                info[field] = best_val
            consolidated_info[author_key] = info

    # Apply consolidated info ONLY to empty fields (never overwrite)
    for idx, row in authors_df.iterrows():
        key = row["_author_key"]
        if key in consolidated_info:
            for field, value in consolidated_info[key].items():
                old_val = row.get(field, "")
                # Only fill if current value is empty AND we have a value to fill
                if is_empty_value(old_val) and value:
                    logger.debug(
                        f"Filling {field} for {row['First name']} {row['Last name']} "
                        f"(Paper #{row['Submission #']}): '{old_val}' → '{value}'"
                    )
                    authors_df.at[idx, field] = value
                    author_corrections += 1

    authors_df = authors_df.drop(columns=["_author_key"])

    if author_corrections > 0:
        logger.info(f"Made {author_corrections} field correction(s) by filling empty fields across papers")
        logger.info("Note: Existing values were never overwritten (authors can have different affiliations per paper)")
    else:
        logger.info("No empty author fields to fill from other papers")

    return authors_df


def _optional_int(value) -> Optional[int]:
    value = pd.to_numeric(value, errors="coerce")
    return None if pd.isna(value) else int(value)


def _optional_str(value) -> Optional[str]:
    if value is None or pd.isna(value):
        return None
    value = str(value).strip()
    return value or None


def _parse_date(value) -> Optional[datetime]:
    if value is None or pd.isna(value) or not str(value).strip():
        return None
    try:
        return pd.to_datetime(value).to_pydatetime()
    except (ValueError, TypeError):
        return None


def _record_acm_author_problems(paper: Paper, export: ProceedingsExport) -> None:
    """
    Record what eRights rejects or ACM asks authors to correct: two authors of
    one paper with the same email (an upload error), and a name that is not in
    mixed case (ACM wants 'Ana Silva', not 'ANA SILVA' or 'ana silva').
    """
    for first, author in paper.same_email_pairs():
        export.add_issue(
            "error",
            "duplicate_author_email",
            f"{first.full_name} and {author.full_name} have the same email {author.email}; "
            f"eRights needs a different email for each author of a paper",
            paper_id=paper.submission_id,
            author_name=author.full_name,
        )
    for author in paper.authors:
        if not author.has_mixed_case_name:
            export.add_issue(
                "warning",
                "name_not_mixed_case",
                f"'{author.full_name}' is not in mixed case; ACM wants names such as 'Ana Silva' "
                f"unless the author asks for another form",
                paper_id=paper.submission_id,
                author_name=author.full_name,
            )


def _record_acm_open_problems(paper: Paper, export: ProceedingsExport) -> None:
    """
    Warn if the contact author of an APC-eligible paper (Paper.apc_eligible)
    is not at an ACM Open institution, or is at one with a personal email (see
    acm_open_status). If a co-author is at one, the paper can still be open
    access without a charge: ACM asks for that co-author's institutional email.
    If no author is, the authors may have to pay an article processing charge
    (APC).
    """
    contact = paper.contact_author
    status = acm_open_status(paper)
    if status.kind == "personal_email":
        export.add_issue(
            "warning",
            "contact_personal_email",
            f"Contact author {contact.full_name} is at an ACM Open institution ({contact.acm_open_member}), but "
            f"{contact.email} is not an institutional email; ACM needs the institutional email to waive the APC",
            paper_id=paper.submission_id,
            author_name=contact.full_name,
        )
    elif status.kind == "co_author":
        that_author = "that author" if len(status.members) == 1 else "one of them"
        export.add_issue(
            "warning",
            "contact_not_acm_open",
            f"Contact author {contact.full_name} is not at an ACM Open institution, but "
            f"{status.members_are()}; give ACM the institutional email of {that_author} for open access without a charge",
            paper_id=paper.submission_id,
            author_name=contact.full_name,
        )
    elif status.kind == "none":
        export.add_issue(
            "warning",
            "no_acm_open_author",
            f"No author is at an ACM Open institution (contact author: {contact.full_name}, "
            f"{contact.affiliation or 'no affiliation'}); the authors may have to pay an APC. "
            f"If an institution is on ACM's list under another name, add an alias to "
            f"config/acm_open_members.json",
            paper_id=paper.submission_id,
            author_name=contact.full_name,
        )


def build_author(
    author_row: pd.Series,
    submission_id: int,
    export: ProceedingsExport,
) -> Author:
    """
    Create an Author from an Authors row. An invalid email never drops the
    author: the email is left blank and a warning is recorded instead.
    """
    fields = dict(
        first_name=str(author_row.get("First name", "")),
        last_name=str(author_row.get("Last name", "")),
        email=_optional_str(author_row.get("Email")),
        affiliation=_optional_str(author_row.get("Affiliation")),
        country=_optional_str(author_row.get("Country")),
        web_page=_optional_str(author_row.get("Web page")),
        is_corresponding=is_ticked(author_row.get("Corresponding?")),
        person_id=_optional_int(author_row.get("Person #")),
    )
    try:
        return Author(**fields)
    except ValidationError as e:
        if fields["email"] and any(err["loc"] == ("email",) for err in e.errors()):
            export.add_issue(
                "warning",
                "invalid_email",
                f"Invalid email '{fields['email']}' left blank",
                paper_id=submission_id,
                author_name=f"{fields['first_name']} {fields['last_name']}",
            )
            fields["email"] = None
            return Author(**fields)
        raise


def load_paper_from_submission(
    submission: pd.Series,
    authors_df: pd.DataFrame,
    config: ConferenceConfig,
    export: ProceedingsExport,
    logger: logging.Logger,
    submission_date_override: Optional[datetime] = None,
    approval_date_override: Optional[datetime] = None,
    section_column: Optional[str] = None,
    acm_open_members: Optional[AcmOpenMembers] = None,
) -> Optional[Paper]:
    """
    Load a single paper from submission data.

    Args:
        submission: Submission row from DataFrame
        authors_df: Authors DataFrame
        config: Conference settings (categorisation rules, paper types)
        export: Export object to add issues to
        logger: Logger instance
        submission_date_override: Optional override for submission date (all papers)
        approval_date_override: Optional override for approval date (all papers)
        section_column: Optional column name to use for ACM section tag
        acm_open_members: Optional ACM Open members, see load_easychair_data

    Returns:
        Paper object or None if loading fails
    """
    submission_id = int(submission["#"])
    track_name = clean_text(submission.get("Track name", ""))

    # Paper type from the configured categorisation rules
    paper_type = config.categorize(submission)
    if paper_type is None:
        form_fields = clean_text(submission.get("Form fields", ""))
        logger.error(
            f"Paper #{submission_id} accepted but not categorised "
            f"(track: '{track_name}', form fields: '{form_fields}')"
        )
        export.add_issue(
            "error",
            "uncategorised",
            "Accepted but no category rule matched; add a rule, set its type in paper_type_overrides, "
            "or fix the paper in EasyChair",
            paper_id=submission_id,
            track=track_name,
            form_fields=form_fields,
        )
        return None

    # Section in the ACM Digital Library: the given column if there is one,
    # else the heading of the paper type in the config (e.g. "Full Papers")
    section_name = clean_text(submission.get(section_column, "")) if section_column else ""
    section_name = section_name or config.heading_for(paper_type)

    # Get all authors for this paper from Authors sheet
    paper_authors_df = authors_df[authors_df["Submission #"] == submission_id]

    if len(paper_authors_df) == 0:
        logger.error(f"No authors found for submission #{submission_id}")
        export.add_issue(
            "error",
            "no_authors",
            "Paper has no authors",
            paper_id=submission_id
        )
        return None

    # Get expected author order from Submissions.Authors column
    authors_str = submission.get("Authors", "")
    expected_order = parse_authors_from_string(authors_str) if pd.notna(authors_str) else []
    if not expected_order:
        export.add_issue(
            "info",
            "author_order_from_rows",
            "No 'Authors' column; author order taken from the author rows",
            paper_id=submission_id
        )

    # Create name-to-position mapping
    name_to_position = {}
    for idx, name in enumerate(expected_order):
        name_to_position[name.lower()] = idx

    # Build Author objects in correct order
    authors_with_sequence = []
    for row_index, (_, author_row) in enumerate(paper_authors_df.iterrows()):
        try:
            author = build_author(author_row, submission_id, export)

            # Determine sequence
            full_name = author.full_name.lower()
            if not expected_order:
                sequence = row_index
            elif full_name in name_to_position:
                sequence = name_to_position[full_name]
            else:
                # Try partial match
                sequence = None
                for correct_name, pos in name_to_position.items():
                    if full_name in correct_name or correct_name in full_name:
                        sequence = pos
                        break

                if sequence is None:
                    # Name mismatch
                    logger.warning(
                        f"Author name mismatch in Paper #{submission_id}: "
                        f"'{author.full_name}' from Authors sheet not found in Submissions.Authors"
                    )
                    export.add_issue(
                        "warning",
                        "author_order_mismatch",
                        f"Author '{author.full_name}' not found in expected order",
                        paper_id=submission_id,
                        author_name=author.full_name
                    )
                    sequence = 1000 + row_index  # Put at end

            authors_with_sequence.append((sequence, author))

        except Exception as e:
            logger.error(f"Error creating author for paper #{submission_id}: {e}")
            export.add_issue(
                "error",
                "author_validation_error",
                f"Failed to validate author: {str(e)}",
                paper_id=submission_id
            )
            continue

    # Sort by sequence
    authors_with_sequence.sort(key=lambda x: x[0])
    authors = [author for _, author in authors_with_sequence]

    if not authors:
        logger.error(f"No valid authors for submission #{submission_id}")
        return None

    if acm_open_members:
        for author in authors:
            author.acm_open_member = acm_open_members.match(author.affiliation, author.country)

    # Parse dates - use overrides if provided, otherwise read from the export
    if submission_date_override is not None:
        submitted_date = submission_date_override
    else:
        submitted_date = _parse_date(submission.get("Submitted"))

    if approval_date_override is not None:
        approval_date = approval_date_override
    else:
        approval_date = _parse_date(submission.get("Approval date"))

    # Create Paper object (will validate and set contact author)
    try:
        paper = Paper(
            submission_id=submission_id,
            title=str(submission.get("Title", "")),
            authors=authors,
            track_name=track_name,
            section_name=section_name,
            paper_type=paper_type,
            acm_type=config.acm_type_for(paper_type),
            event_tracking_number=f"{config.prefix_for(paper_type)}{submission_id}",
            keywords=_optional_str(submission.get("Keywords")),
            abstract=clean_text(submission.get("Abstract", "")) or None,
            submitted_date=submitted_date,
            approval_date=approval_date,
            submitter_person_id=_optional_int(submission.get("Submitter #")),
        )

        _record_acm_author_problems(paper, export)
        if acm_open_members and paper.apc_eligible:  # other types pay no APC
            _record_acm_open_problems(paper, export)

        # Paper.validate_corresponding_author chose the contact author; report
        # how. Several people marked corresponding: only one gets the ACM
        # emails, so record who that is.
        contact = paper.contact_author
        marked = paper.marked_corresponding
        if len(marked) > 1:
            names = ", ".join(a.full_name for a in marked)
            export.add_issue(
                "warning",
                "multiple_corresponding",
                f"{len(marked)} authors marked corresponding ({names}); "
                f"contact author will be {contact.full_name} <{contact.email or 'no email'}>"
                + (" (the submitter)" if paper.contact_is_submitter else "")
                + (f" (ACM Open: {contact.acm_open_member})" if contact.acm_open_member else ""),
                paper_id=submission_id,
                author_name=contact.full_name,
            )

        if paper.contact_priority == 0 and not paper.contact_is_submitter:
            export.add_issue(
                "warning",
                "submitter_not_acm_open",
                f"{paper.submitter.full_name} submitted the paper but is not at an ACM Open institution; "
                f"contact author will be {contact.full_name} (ACM Open: {contact.acm_open_member})",
                paper_id=submission_id,
                author_name=contact.full_name,
            )
        if paper.contact_is_submitter and not paper.contact_was_marked:
            export.add_issue(
                "warning",
                "submitter_not_corresponding",
                f"Contact author {contact.full_name} submitted the paper but is not marked corresponding"
                + (f" (marked, with no email: {', '.join(a.full_name for a in marked)})" if marked else ""),
                paper_id=submission_id,
                author_name=contact.full_name,
            )

        if paper.contact_priority == 2:
            logger.warning(
                f"⚠ Paper #{submission_id} ('{paper.title[:60]}...'): "
                f"No corresponding author marked or no valid email. Using first author with valid email as contact author."
            )
            export.add_issue(
                "warning",
                "contact_author_priority_2",
                "Using first author with valid email as contact author (no corresponding author marked with valid email)",
                paper_id=submission_id
            )
        elif paper.contact_priority == 3:
            logger.error(
                f"✗ Paper #{submission_id} ('{paper.title[:60]}...'): "
                f"No valid emails found. Using first author '{contact.full_name}' "
                f"as contact author despite invalid/missing email."
            )
            export.add_issue(
                "error",
                "contact_author_priority_3",
                f"Using first author '{contact.full_name}' as contact author despite invalid/missing email",
                paper_id=submission_id
            )

        return paper
    except Exception as e:
        logger.error(f"Error creating paper #{submission_id}: {e}")
        export.add_issue(
            "error",
            "paper_validation_error",
            f"Failed to validate paper: {str(e)}",
            paper_id=submission_id
        )
        return None
