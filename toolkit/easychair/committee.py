"""Committee spreadsheets (PC, SPC, track chairs): read, clean, compare and merge.

Loads every .xlsx and .csv file in the input folder (every non-empty sheet),
cleans the data, prints member counts per role per file, and reports
cross-file inconsistencies (EasyChair ID, email, or name collisions with
diverging affiliation, country, or partial name matches). Each file is
assumed to be already deduplicated, so all checks fire only when a match
spans 2+ files. Then it writes one merged workbook (committee.xlsx).

The EasyChair-style files carry a "#" column with the member's
EasyChair user id — a strong identity signal. Files without it (e.g.
exported from OpenReview) fall back to email/name matching.

Which file holds which track/role is set per year with configure() or
--layout (see FILE_TRACK_INFO below).

Output is colorized for human review: each finding shows the exact
file/sheet/row coordinates so an editor can jump straight to the cell
that needs fixing. Conflicting fields are highlighted in red, missing
fields in yellow. Disable colors with NO_COLOR=1 or by piping output.

The input files are not modified. The cleanup rules and the commands are
in the docstring of scripts/scan_committee.py.
"""

from __future__ import annotations

import io
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable

import pandas as pd

from toolkit.workbook import open_workbook
from toolkit.affiliations import load_affiliation_mapping

DEFAULT_INPUT_DIR = "committee"
DEFAULT_OUTPUT_FILE = "committee.xlsx"

COLUMN_ALIASES = {
    "first name": "first_name",
    "first": "first_name",
    "middle name": "middle_name",
    "middle": "middle_name",
    "last name": "last_name",
    "last": "last_name",
    "email": "email",
    "e-mail": "email",
    "country": "country",
    "affiliation": "affiliation",
    "institution": "affiliation",
    "role": "role",
    "profile": "profile",
    "openreview id": "profile",
    "#": "easychair_id",
}

# Per-year layout of the committee files. Empty by default; set them with
# configure() (the runbook notebook does this) or --layout layout.json:
#   {"file_roles":  {"fp_pc.xlsx": "PC Member (Full Papers)"},
#    "file_tracks": {"fp_pc.xlsx": ["Full Papers", "PC"], "Demo PC.xlsx": ["Demos", null]},
#    "track_order": ["Full Papers", "Short Papers", "Demos"]}

# Files where the column implying role is missing — derive role from file name.
FILE_IMPLIED_ROLE: dict[str, str] = {}

# Per-source-file track label, plus optional role override applied when the
# whole file represents one role (used for the merged output). Files not
# listed use their file name (without extension) as the track label.
FILE_TRACK_INFO: dict[str, tuple[str, str | None]] = {}

# Free-text role string → short canonical code for sheet naming.
ROLE_CODE = {
    "pc member": "PC",
    "senior pc member": "SPC",
    "track chair": "Chair",
}

# Output worksheet ordering: tracks in this list come first (in this order),
# anything else is appended after, sorted alphabetically. Within each track
# roles follow ROLE_ORDER (AC → SPC → PC), then alphabetical.
TRACK_ORDER: list[str] = []
ROLE_ORDER = ["AC", "SPC", "PC"]


def configure(
    file_roles: dict[str, str] | None = None,
    file_tracks: dict[str, tuple[str, str | None]] | None = None,
    track_order: list[str] | None = None,
) -> None:
    """Set this year's committee-file layout (see the comment above)."""
    FILE_IMPLIED_ROLE.clear()
    FILE_IMPLIED_ROLE.update(file_roles or {})
    FILE_TRACK_INFO.clear()
    FILE_TRACK_INFO.update({k: tuple(v) for k, v in (file_tracks or {}).items()})
    TRACK_ORDER[:] = list(track_order or [])


def load_layout(path: str) -> None:
    """configure() from a JSON file with file_roles / file_tracks / track_order."""
    with open(path, encoding="utf-8") as fh:
        configure(**json.load(fh))


def _sheet_sort_key(item: tuple[str, str]) -> tuple:
    track, role = item
    track_idx = TRACK_ORDER.index(track) if track in TRACK_ORDER else len(TRACK_ORDER)
    role_idx = ROLE_ORDER.index(role) if role in ROLE_ORDER else len(ROLE_ORDER)
    return (track_idx, role_idx, track, role)


# Fields displayed for each member record, in canonical order.
DISPLAY_FIELDS = (
    "first_name",
    "middle_name",
    "last_name",
    "email",
    "affiliation",
    "country",
    "role",
)
FIELD_LABELS = {
    "first_name": "first",
    "middle_name": "middle",
    "last_name": "last",
    "email": "email",
    "affiliation": "aff",
    "country": "country",
    "role": "role",
    "easychair_id": "ec_id",
}


# ---------------------------------------------------------------------------
# Color helpers (auto-disabled if stdout is not a TTY or NO_COLOR is set)
# ---------------------------------------------------------------------------


def _color_enabled() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if not sys.stdout.isatty():
        return False
    return True


_COLOR = _color_enabled()


class C:
    # Bright palette tuned for dark terminals: hi-intensity foregrounds (90–97)
    # for the eye-catching bits, plain grey (90) for muted labels.
    RESET = "\033[0m" if _COLOR else ""
    BOLD = "\033[1m" if _COLOR else ""
    DIM = "\033[38;5;250m" if _COLOR else ""  # light grey — readable on dark bg
    RED = "\033[91m" if _COLOR else ""  # bright red
    GREEN = "\033[92m" if _COLOR else ""  # bright green
    YEL = "\033[93m" if _COLOR else ""  # bright yellow
    BLUE = "\033[94m" if _COLOR else ""  # bright blue
    MAG = "\033[95m" if _COLOR else ""  # bright magenta
    CYAN = "\033[96m" if _COLOR else ""  # bright cyan
    GREY = "\033[38;5;253m" if _COLOR else ""  # near-white grey for file/sheet
    WHITE = "\033[97m" if _COLOR else ""  # bright white for row numbers


# ---------------------------------------------------------------------------
# Member record
# ---------------------------------------------------------------------------


@dataclass
class Member:
    source_file: str
    sheet: str
    row_number: int  # 1-based Excel row including the header (row 1 = header)
    first_name: str = ""
    middle_name: str = ""
    last_name: str = ""
    email: str = ""
    country: str = ""
    affiliation: str = ""
    role: str = ""
    profile: str = ""
    easychair_id: str = ""

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(p for p in parts if p).strip()

    @property
    def name_key(self) -> tuple[str, str]:
        return (self.first_name.lower().strip(), self.last_name.lower().strip())

    @property
    def email_key(self) -> str:
        return self.email.lower().strip()

    @property
    def easychair_id_key(self) -> str:
        return self.easychair_id.strip()


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def _clean(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    # pandas reads integer cells as floats when the column has any NaN — strip
    # the trailing ".0" so EasyChair ids stay as plain integer strings.
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    # Collapse all whitespace runs (line breaks, tabs, multi-space) into a
    # single space so downstream lookups don't need to know about variants.
    return " ".join(str(value).split())


def load_mappings(path: str) -> dict[str, str]:
    """Load affiliation canonicalization mappings from a JSON file.

    Expected shape: {"affiliations": {...}}. Keys are matched
    case-insensitively against the whole stripped affiliation value. Uses the
    same parser as the paper export, so both read the file identically.
    """
    return load_affiliation_mapping(path)


def _fix_capitalization(name: str) -> str:
    """Title-case a name only if it is entirely lower-case or upper-case.
    Mixed-case strings (e.g., 'de Vries', 'McDonald') are left untouched.
    """
    if not name:
        return name
    if name.islower() or name.isupper():
        # capwords-style: title-case each whitespace-separated token
        return " ".join(p[:1].upper() + p[1:].lower() for p in name.split())
    return name


def normalize(
    members: list[Member],
    affiliation_replacements: dict[str, str] | None = None,
) -> dict[str, list[tuple[str, Member]]]:
    """Apply known fixups in place: capitalization and affiliation substitutions.

    Whitespace cleanup happens earlier in `_clean`, and name capitalization
    always runs. The affiliation substitutions only apply when the caller
    passes a mapping — callers without a mappings file get no replacements.

    Returns a mapping {lower-cased original affiliation → [(original
    affiliation as it appeared in the source, member), ...]} so callers
    can report what was changed using the value from the original file.
    """
    affiliation_replacements = affiliation_replacements or {}
    matches: dict[str, list[tuple[str, Member]]] = defaultdict(list)
    for r in members:
        r.first_name = _fix_capitalization(r.first_name)
        r.middle_name = _fix_capitalization(r.middle_name)
        r.last_name = _fix_capitalization(r.last_name)

        original_aff = r.affiliation
        aff_key = original_aff.strip().lower()
        aff_repl = affiliation_replacements.get(aff_key)
        if aff_repl:
            matches[aff_key].append((original_aff, r))
            r.affiliation = aff_repl
    return matches


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    new_cols = {}
    for col in df.columns:
        key = str(col).strip().lower()
        if key in COLUMN_ALIASES:
            new_cols[col] = COLUMN_ALIASES[key]
    return df.rename(columns=new_cols)


def _df_to_members(df: pd.DataFrame, source_file: str, sheet: str) -> list[Member]:
    members: list[Member] = []
    # Sources with a single "Name" column (e.g., OpenReview CSV exports) — split
    # into first/middle/last when no separate name columns are present.
    has_split_names = any(c in df.columns for c in ("first_name", "last_name"))
    name_col = next(
        (c for c in df.columns if str(c).strip().lower() == "name"),
        None,
    )
    # df.index from read_excel is 0-based; Excel row = index + 2 (header is row 1).
    for idx, row in df.iterrows():
        excel_row = int(idx) + 2
        rec = {
            f: ""
            for f in (
                "first_name",
                "middle_name",
                "last_name",
                "email",
                "country",
                "affiliation",
                "role",
                "profile",
                "easychair_id",
            )
        }
        for col in df.columns:
            if col in rec:
                rec[col] = _clean(row[col])
        if not has_split_names and name_col is not None:
            full = _clean(row[name_col])
            tokens = full.split()
            if len(tokens) == 1:
                rec["first_name"] = tokens[0]
            elif len(tokens) >= 2:
                rec["first_name"] = tokens[0]
                rec["last_name"] = tokens[-1]
                if len(tokens) > 2:
                    rec["middle_name"] = " ".join(tokens[1:-1])
        # Skip rows that are entirely empty for identity fields.
        if not any([rec["first_name"], rec["last_name"], rec["email"], rec["profile"]]):
            continue
        # If profile field looks like an email, populate email from it.
        if not rec["email"] and rec["profile"] and "@" in rec["profile"]:
            rec["email"] = rec["profile"]
        members.append(
            Member(
                source_file=source_file,
                sheet=sheet,
                row_number=excel_row,
                **rec,
            )
        )
    return members


def load_all(directory: str) -> list[Member]:
    all_members: list[Member] = []
    for fname in sorted(os.listdir(directory)):
        lower = fname.lower()
        if fname.startswith("~$"):  # Excel lock files for open workbooks
            continue
        if not (lower.endswith(".xlsx") or lower.endswith(".csv")):
            continue
        path = os.path.join(directory, fname)

        if lower.endswith(".csv"):
            try:
                df = pd.read_csv(path)
            except Exception as exc:
                print(f"[WARN] Cannot read {fname}: {exc}", file=sys.stderr)
                continue
            if df.empty:
                continue
            df = _normalize_columns(df)
            recs = _df_to_members(df, fname, sheet="")
            implied = FILE_IMPLIED_ROLE.get(fname, "")
            for r in recs:
                if not r.role and implied:
                    r.role = implied
            all_members.extend(recs)
            continue

        try:
            xl = open_workbook(path)
        except Exception as exc:
            print(f"[WARN] Cannot open {fname}: {exc}", file=sys.stderr)
            continue

        for sheet in xl.sheet_names:
            try:
                df = pd.read_excel(xl, sheet_name=sheet)
            except Exception as exc:
                print(f"[WARN] Cannot read {fname}::{sheet}: {exc}", file=sys.stderr)
                continue
            if df.empty:
                continue

            # Some sheets leave the first-name header blank
            if "Unnamed: 0" in df.columns and not any(
                COLUMN_ALIASES.get(str(c).strip().lower()) == "first_name" for c in df.columns
            ):
                df = df.rename(columns={"Unnamed: 0": "First name"})

            df = _normalize_columns(df)
            recs = _df_to_members(df, fname, sheet)
            implied = FILE_IMPLIED_ROLE.get(fname, "")
            for r in recs:
                if not r.role and implied:
                    r.role = implied
            all_members.extend(recs)
    return all_members


# ---------------------------------------------------------------------------
# Affiliation-mapping report
# ---------------------------------------------------------------------------


def report_affiliation_replacements(
    matches: dict[str, list[tuple[str, Member]]],
    replacements: dict[str, str],
) -> None:
    """Print, per mapping key, every member whose affiliation was replaced,
    grouped by source file. Shows the original affiliation as it appeared in
    the source file (before normalization)."""
    _banner("AFFILIATION REPLACEMENTS APPLIED", C.CYAN)
    if not matches:
        print(f"  {C.GREEN}✓ no affiliation replacements applied{C.RESET}")
        return

    total = sum(len(v) for v in matches.values())
    print(
        f"  {C.DIM}{total} member record(s) across "
        f"{len(matches)} mapping key(s){C.RESET}"
    )
    for key in sorted(matches):
        replacement = replacements.get(key, "")
        entries = matches[key]
        print(
            f"\n  {C.BOLD}{C.YEL}● {key!r}{C.RESET} "
            f"{C.DIM}→{C.RESET} {C.BOLD}{replacement!r}{C.RESET} "
            f"{C.DIM}({len(entries)} record(s)){C.RESET}"
        )
        by_file: dict[str, list[tuple[str, Member]]] = defaultdict(list)
        for original_aff, r in entries:
            by_file[r.source_file].append((original_aff, r))
        for fname in sorted(by_file):
            print(f"    {C.BOLD}{C.GREY}{fname}{C.RESET}")
            for original_aff, r in by_file[fname]:
                print(
                    f"      {C.DIM}▸ {r.sheet} ▸ row{C.RESET} "
                    f"{C.BOLD}{C.WHITE}{r.row_number}{C.RESET}  "
                    f"{C.DIM}name={C.RESET}{r.full_name!r}  "
                    f"{C.DIM}original aff={C.RESET}{original_aff!r}"
                )


# ---------------------------------------------------------------------------
# Per-file role counts
# ---------------------------------------------------------------------------


def report_per_file_role_counts(members: list[Member]) -> None:
    by_file: dict[str, list[Member]] = defaultdict(list)
    for r in members:
        by_file[r.source_file].append(r)

    _banner("MEMBERS PER ROLE PER FILE", C.CYAN)
    for fname in sorted(by_file):
        recs = by_file[fname]
        print(f"\n  {C.BOLD}{fname}{C.RESET}  {C.DIM}(rows: {len(recs)}){C.RESET}")
        per_role: dict[str, int] = defaultdict(int)
        for r in recs:
            role = r.role or "(unspecified)"
            per_role[role] += 1
        for role in sorted(per_role):
            print(f"    {role:40s} {C.GREEN}{per_role[role]:>5d}{C.RESET}")
        print(f"    {C.DIM}{'-- TOTAL --':40s} {len(recs):>5d}{C.RESET}")

    chairs = sum(1 for r in members if _is_track_chair(r))
    non_chairs = len(members) - chairs
    print(f"\n  {C.BOLD}OVERALL{C.RESET}")
    print(f"    {'members (non-chairs)':40s} {C.GREEN}{non_chairs:>5d}{C.RESET}")
    print(f"    {'track chairs':40s} {C.GREEN}{chairs:>5d}{C.RESET}")
    print(f"    {C.DIM}{'-- TOTAL ROWS --':40s} {len(members):>5d}{C.RESET}")


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------


def _diff_field(values: Iterable[str]) -> list[str]:
    seen = []
    for v in values:
        v = (v or "").strip()
        if v and v not in seen:
            seen.append(v)
    return seen


def _spans_multiple_files(group: Iterable[Member]) -> bool:
    return len({r.source_file for r in group}) > 1


def _has_distinct_easychair_ids(group: Iterable[Member]) -> bool:
    """True if the group contains 2+ distinct non-empty EasyChair ids.

    A name match between records with different EC ids is a coincidence
    (homonyms), not the same person — name-based reports skip these so
    they don't drown out real inconsistencies.
    """
    ids = {r.easychair_id_key for r in group if r.easychair_id_key}
    return len(ids) >= 2


def _levenshtein(a: str, b: str) -> int:
    """Standard iterative Levenshtein edit distance."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr[j] = min(
                curr[j - 1] + 1,  # insertion
                prev[j] + 1,  # deletion
                prev[j - 1] + cost,  # substitution
            )
        prev = curr
    return prev[-1]


def _first_names_similar(a: str, b: str) -> bool:
    """True if strings differ only in capitalization, or case-insensitive
    Levenshtein distance < 3."""
    al, bl = a.lower(), b.lower()
    if al == bl:
        return True
    return _levenshtein(al, bl) < 3


def _banner(text: str, color: str = C.MAG) -> None:
    bar = "═" * 78
    print(f"\n{color}{bar}{C.RESET}")
    print(f"{color}{C.BOLD} {text}{C.RESET}")
    print(f"{color}{bar}{C.RESET}")


def _section(text: str) -> None:
    print(f"\n{C.BOLD}{C.BLUE}── {text}{C.RESET}")


def _issue_header(
    label: str, key: str, note: str = "", diff_fields: Iterable[str] = ()
) -> None:
    extra = f"  {C.DIM}({note}){C.RESET}" if note else ""
    print(f"\n  {C.BOLD}{C.YEL}● {label}:{C.RESET} {C.BOLD}{key}{C.RESET}{extra}")
    diffs = list(diff_fields)
    if diffs:
        labels = ", ".join(FIELD_LABELS.get(f, f) for f in diffs)
        print(f"    {C.DIM}disagrees on:{C.RESET} {C.RED}{labels}{C.RESET}")


def _location(r: Member) -> str:
    return (
        f"{C.BOLD}{C.GREY}{r.source_file}{C.RESET} "
        f"{C.DIM}▸{C.RESET} {C.GREY}{r.sheet}{C.RESET} "
        f"{C.DIM}▸ row{C.RESET} {C.BOLD}{C.WHITE}{r.row_number}{C.RESET}"
    )


def _format_value(field_name: str, value: str, is_diff: bool) -> str:
    label = FIELD_LABELS[field_name]
    if not value:
        return f"{C.DIM}{label}={C.YEL}(missing){C.RESET}"
    if is_diff:
        return f"{C.DIM}{label}={C.RESET}{C.RED}{C.BOLD}{value!r}{C.RESET}"
    return f"{C.DIM}{label}={C.RESET}{value!r}"


def _print_records(
    group: list[Member], diff_fields: set[str], fields: tuple[str, ...]
) -> None:
    """Print each record on two lines: location, then field values.

    Fields named in `diff_fields` are highlighted; fields listed in `fields`
    are the ones shown for this issue type.
    """
    for r in group:
        print(f"      {_location(r)}")
        parts = [_format_value(f, getattr(r, f), f in diff_fields) for f in fields]
        print(f"        {'  '.join(parts)}")


def _diff_fields_in(group: list[Member], fields: Iterable[str]) -> set[str]:
    """Return the set of fields where non-empty values disagree across the group."""
    diffs: set[str] = set()
    for f in fields:
        vals = _diff_field((getattr(r, f) for r in group))
        if len(vals) > 1:
            diffs.add(f)
    return diffs


def _diff_or_missing_fields_in(
    group: list[Member], fields: Iterable[str]
) -> set[str]:
    """Like _diff_fields_in, but also flags fields where some records have a
    value and others don't. Use only when group identity is established
    (e.g., shared email) so 'missing' is a real gap, not legitimate variation.
    """
    diffs: set[str] = set()
    for f in fields:
        raw = [getattr(r, f).strip() for r in group]
        non_empty = {v for v in raw if v}
        if len(non_empty) > 1:
            diffs.add(f)
        elif non_empty and any(not v for v in raw):
            diffs.add(f)
    return diffs


# ---------------------------------------------------------------------------
# Within-file duplicate check
# ---------------------------------------------------------------------------


def report_within_file_duplicates(members: list[Member]) -> int:
    """Flag potential duplicates inside a single file.

    Two tiers, in this order per file:
      1. Full match — same first+last name and every displayed field agrees
         (no missing values either).
      2. Name match — same first+last name but other fields differ or are
         partially filled.
    """
    by_file: dict[str, list[Member]] = defaultdict(list)
    for r in members:
        by_file[r.source_file].append(r)

    _banner("WITHIN-FILE DUPLICATES — same member repeated in one file", C.MAG)
    fields = (
        "first_name",
        "middle_name",
        "last_name",
        "email",
        "affiliation",
        "country",
        "role",
    )
    issues = 0

    for fname in sorted(by_file):
        recs = by_file[fname]
        by_name: dict[tuple[str, str], list[Member]] = defaultdict(list)
        for r in recs:
            if r.first_name or r.last_name:
                by_name[r.name_key].append(r)

        full_matches: list[tuple[tuple[str, str], list[Member]]] = []
        name_matches: list[tuple[tuple[str, str], list[Member]]] = []
        for key, group in by_name.items():
            if len(group) < 2:
                continue
            diffs = _diff_or_missing_fields_in(group, fields)
            if not diffs:
                full_matches.append((key, group))
            else:
                name_matches.append((key, group))

        if not full_matches and not name_matches:
            continue

        print(f"\n  {C.BOLD}{fname}{C.RESET}")

        for key, group in sorted(full_matches):
            issues += 1
            _issue_header("full duplicate", f"{key[0]} {key[1]}".strip())
            _print_records(group, set(), fields)

        for key, group in sorted(name_matches):
            issues += 1
            diffs = _diff_or_missing_fields_in(group, fields)
            _issue_header(
                "name duplicate",
                f"{key[0]} {key[1]}".strip(),
                diff_fields=sorted(diffs, key=fields.index),
            )
            _print_records(group, diffs, fields)

    if issues == 0:
        print(f"  {C.GREEN}✓ no duplicates{C.RESET}")
    else:
        print(f"\n  {C.DIM}{issues} duplicate group(s) found{C.RESET}")
    return issues


# ---------------------------------------------------------------------------
# Cross-file checks
# ---------------------------------------------------------------------------


def report_easychair_id_collisions(members: list[Member]) -> int:
    """Same EasyChair user id across files = same person → flag any drift.

    Only the EasyChair-source files carry a "#" column; sp_/fp_ files come
    from OpenReview and have no id, so they're naturally excluded.
    """
    by_id: dict[str, list[Member]] = defaultdict(list)
    for r in members:
        if r.easychair_id_key:
            by_id[r.easychair_id_key].append(r)

    _banner(
        "EASYCHAIR ID COLLISIONS — same '#', diverging name / email / affiliation / country",
        C.MAG,
    )
    issues = 0
    fields = (
        "first_name",
        "middle_name",
        "last_name",
        "email",
        "affiliation",
        "country",
    )
    for ec_id, group in sorted(by_id.items()):
        if not _spans_multiple_files(group):
            continue
        diffs = _diff_or_missing_fields_in(group, fields)
        if not diffs:
            continue
        issues += 1
        _issue_header("ec_id", ec_id, diff_fields=sorted(diffs, key=fields.index))
        _print_records(group, diffs, fields)
    if issues == 0:
        print(f"  {C.GREEN}✓ no inconsistencies{C.RESET}")
    else:
        print(f"\n  {C.DIM}{issues} EasyChair id(s) with diverging fields{C.RESET}")
    return issues


def report_email_collisions(members: list[Member]) -> int:
    by_email: dict[str, list[Member]] = defaultdict(list)
    for r in members:
        if r.email_key:
            by_email[r.email_key].append(r)

    _banner(
        "EMAIL COLLISIONS — same email, diverging name / affiliation / country", C.MAG
    )
    issues = 0
    # Same email = same person → flag missing fields and any name drift.
    # Role is omitted: legitimate per-track variation, not an inconsistency.
    fields = ("first_name", "middle_name", "last_name", "affiliation", "country")
    for email, group in sorted(by_email.items()):
        if not _spans_multiple_files(group):
            continue
        diffs = _diff_or_missing_fields_in(group, fields)
        if not diffs:
            continue
        issues += 1
        _issue_header("email", email, diff_fields=sorted(diffs, key=fields.index))
        _print_records(group, diffs, fields)
    if issues == 0:
        print(f"  {C.GREEN}✓ no inconsistencies{C.RESET}")
    else:
        print(f"\n  {C.DIM}{issues} email(s) with diverging fields{C.RESET}")
    return issues


def report_same_name_diff_email(by_name: dict[tuple[str, str], list[Member]]) -> int:
    _section("Same full name, different non-empty email")
    issues = 0
    fields = ("email", "affiliation", "country")
    for key, group in sorted(by_name.items()):
        if not _spans_multiple_files(group):
            continue
        if _has_distinct_easychair_ids(group):
            continue
        emails = _diff_field((r.email for r in group))
        if len(emails) <= 1:
            continue
        # Filter to records that have an email (only those tell the story)
        shown = [r for r in group if r.email]
        diffs = _diff_fields_in(shown, fields)
        # Name-only match with ≥2 other fields disagreeing → almost certainly
        # different people who share a common name.
        if len(diffs) >= 2:
            continue
        issues += 1
        _issue_header(
            "name",
            f"{key[0]} {key[1]}".strip(),
            diff_fields=sorted(diffs, key=fields.index),
        )
        _print_records(shown, diffs, fields)
    if issues == 0:
        print(f"  {C.GREEN}✓ no inconsistencies{C.RESET}")
    return issues


def report_same_name_diff_aff(by_name: dict[tuple[str, str], list[Member]]) -> int:
    _section("Same full name, different non-empty affiliation or country")
    issues = 0
    fields = ("email", "affiliation", "country")
    for key, group in sorted(by_name.items()):
        if not _spans_multiple_files(group):
            continue
        if _has_distinct_easychair_ids(group):
            continue
        affs = _diff_field((r.affiliation for r in group))
        countries = _diff_field((r.country for r in group))
        if len(affs) <= 1 and len(countries) <= 1:
            continue
        diffs = _diff_fields_in(group, fields)
        # Name-only match with ≥2 other fields disagreeing → likely namesakes,
        # not the same person.
        if len(diffs) >= 2:
            continue
        issues += 1
        _issue_header(
            "name",
            f"{key[0]} {key[1]}".strip(),
            diff_fields=sorted(diffs, key=fields.index),
        )
        _print_records(group, diffs, fields)
    if issues == 0:
        print(f"  {C.GREEN}✓ no inconsistencies{C.RESET}")
    return issues


def report_same_last_initial_diff_first(members: list[Member]) -> int:
    _section(
        "Same last name + first initial, different first name "
        "(matching affiliation or email domain)"
    )
    by_last_initial: dict[tuple[str, str], list[Member]] = defaultdict(list)
    for r in members:
        first, last = r.name_key
        if first and last:
            by_last_initial[(first[0], last)].append(r)

    issues = 0
    fields = ("first_name", "middle_name", "last_name", "email", "affiliation")
    for key, group in sorted(by_last_initial.items()):
        firsts = {r.first_name.lower() for r in group if r.first_name}
        if len(firsts) < 2:
            continue
        buckets: dict[str, list[Member]] = defaultdict(list)
        for r in group:
            buckets[r.first_name.lower()].append(r)
        names = sorted(buckets)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                if not _first_names_similar(names[i], names[j]):
                    continue
                a_recs = buckets[names[i]]
                b_recs = buckets[names[j]]
                combined = a_recs + b_recs
                if not _spans_multiple_files(combined):
                    continue
                if _has_distinct_easychair_ids(combined):
                    continue
                a_affs = {r.affiliation.lower() for r in a_recs if r.affiliation}
                b_affs = {r.affiliation.lower() for r in b_recs if r.affiliation}
                a_dom = {
                    r.email.split("@")[-1].lower() for r in a_recs if "@" in r.email
                }
                b_dom = {
                    r.email.split("@")[-1].lower() for r in b_recs if "@" in r.email
                }
                shared_aff = a_affs & b_affs
                shared_dom = a_dom & b_dom
                if not (shared_aff or shared_dom):
                    continue
                issues += 1
                hint = []
                if shared_aff:
                    hint.append(f"shared affiliation: {sorted(shared_aff)[0]}")
                if shared_dom:
                    hint.append(f"shared domain: {sorted(shared_dom)[0]}")
                # Highlight first_name as diff (always differs by definition)
                # plus any other field that disagrees.
                diffs = _diff_fields_in(combined, fields) | {"first_name"}
                _issue_header(
                    "last name",
                    key[1],
                    note=f"first initial '{key[0]}' — " + "; ".join(hint),
                    diff_fields=sorted(diffs, key=fields.index),
                )
                _print_records(combined, diffs, fields)
    if issues == 0:
        print(f"  {C.GREEN}✓ no inconsistencies{C.RESET}")
    return issues


def report_missing_affiliations(members: list[Member]) -> int:
    """Flag members without an affiliation, plus any matching records from
    other files so an editor can copy an affiliation from a sibling row.

    Records are linked by EasyChair id, email, or (first+last) name. The
    name-based link can over-link homonyms, but for this report that's a
    feature: the editor sees every plausibly-related row and decides.
    """
    _banner("MISSING AFFILIATIONS — members with no affiliation set", C.MAG)

    n = len(members)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    by_ec: dict[str, list[int]] = defaultdict(list)
    by_email: dict[str, list[int]] = defaultdict(list)
    by_name: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, r in enumerate(members):
        if r.easychair_id_key:
            by_ec[r.easychair_id_key].append(i)
        if r.email_key:
            by_email[r.email_key].append(i)
        if r.first_name or r.last_name:
            by_name[r.name_key].append(i)

    for buckets in (by_ec.values(), by_email.values(), by_name.values()):
        for idxs in buckets:
            first = idxs[0]
            for j in idxs[1:]:
                union(first, j)

    clusters: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        clusters[find(i)].append(i)

    fields = (
        "first_name",
        "middle_name",
        "last_name",
        "email",
        "affiliation",
        "country",
        "role",
    )
    issues = 0
    missing_records = 0
    for root, idxs in sorted(
        clusters.items(),
        key=lambda kv: (
            members[kv[1][0]].last_name.lower(),
            members[kv[1][0]].first_name.lower(),
        ),
    ):
        group = [members[i] for i in idxs]
        missing = [r for r in group if not r.affiliation.strip()]
        if not missing:
            continue
        issues += 1
        missing_records += len(missing)
        # Order: missing-affiliation rows first (to draw the eye), then siblings.
        ordered = missing + [r for r in group if r.affiliation.strip()]
        sample = missing[0]
        label_name = sample.full_name or sample.email_key or "(unnamed)"
        note_bits = []
        if len(missing) < len(group):
            note_bits.append(
                f"{len(missing)} missing of {len(group)} record(s) — "
                "check siblings for an affiliation to copy"
            )
        else:
            note_bits.append(f"{len(missing)} record(s), none have an affiliation")
        _issue_header(
            "member",
            label_name,
            note="; ".join(note_bits),
            diff_fields=("affiliation",),
        )
        _print_records(ordered, {"affiliation"}, fields)

    if issues == 0:
        print(f"  {C.GREEN}✓ no missing affiliations{C.RESET}")
        return 0

    print(
        f"\n  {C.DIM}{missing_records} member record(s) missing an affiliation "
        f"across {issues} member cluster(s){C.RESET}"
    )
    return issues


def report_first_or_last_only(members: list[Member]) -> int:
    _banner(
        "FIRST-OR-LAST-NAME ONLY MATCHES — same email, partial name agreement",
        C.MAG,
    )
    by_email: dict[str, list[Member]] = defaultdict(list)
    for r in members:
        if r.email_key:
            by_email[r.email_key].append(r)

    issues = 0
    fields = ("first_name", "middle_name", "last_name", "affiliation", "country")
    for email, group in sorted(by_email.items()):
        if not _spans_multiple_files(group):
            continue
        firsts = {r.first_name.lower() for r in group if r.first_name}
        lasts = {r.last_name.lower() for r in group if r.last_name}
        only_first_agrees = len(firsts) == 1 and len(lasts) > 1
        only_last_agrees = len(lasts) == 1 and len(firsts) > 1
        if not (only_first_agrees or only_last_agrees):
            continue
        which = (
            "first matches, last differs"
            if only_first_agrees
            else "last matches, first differs"
        )
        issues += 1
        diffs = _diff_or_missing_fields_in(group, fields)
        _issue_header(
            "email", email, note=which, diff_fields=sorted(diffs, key=fields.index)
        )
        _print_records(group, diffs, fields)
    if issues == 0:
        print(f"  {C.GREEN}✓ no inconsistencies{C.RESET}")
    return issues


# ---------------------------------------------------------------------------
# Unique member estimate
# ---------------------------------------------------------------------------


def estimate_unique_members(members: list[Member]) -> int:
    """Cluster rows that *could* refer to the same person and count clusters.

    Two rows are unioned when they agree on a strong identity signal:
      • same non-empty EasyChair id, or
      • same non-empty email (case-insensitive), or
      • same non-empty full name and same non-empty affiliation
        (case-insensitive).

    Missing fields don't contradict; non-empty differing fields are simply
    never unioned, so two rows with the same name but different emails stay
    in separate clusters. Track chairs are excluded.
    """
    pool = [r for r in members if not _is_track_chair(r)]
    n = len(pool)

    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    by_ec: dict[str, list[int]] = defaultdict(list)
    by_email: dict[str, list[int]] = defaultdict(list)
    by_name_aff: dict[tuple[str, str], list[int]] = defaultdict(list)

    for i, r in enumerate(pool):
        if r.easychair_id_key:
            by_ec[r.easychair_id_key].append(i)
        if r.email_key:
            by_email[r.email_key].append(i)
        name = r.full_name.lower().strip()
        aff = r.affiliation.lower().strip()
        if name and aff:
            by_name_aff[(name, aff)].append(i)

    for buckets in (by_ec.values(), by_email.values(), by_name_aff.values()):
        for idxs in buckets:
            first = idxs[0]
            for j in idxs[1:]:
                union(first, j)

    roots = {find(i) for i in range(n)}
    unique = len(roots)

    _banner(f"ESTIMATED UNIQUE MEMBERS — {unique} (from {n} non-chair rows)", C.CYAN)
    print(
        f"  {C.DIM}clustered by EasyChair id, email, or "
        f"(full name + affiliation){C.RESET}"
    )
    print(f"  {C.DIM}rows merged: {n - unique}{C.RESET}")
    return unique


# ---------------------------------------------------------------------------
# Merge to single workbook
# ---------------------------------------------------------------------------

# Worksheet names must be ≤ 31 chars and exclude : \ / ? * [ ]
_FORBIDDEN = set(":\\/?*[]")


def _safe_sheet_name(stem: str, used: set[str]) -> str:
    cleaned = "".join(c for c in stem if c not in _FORBIDDEN).strip()
    cleaned = cleaned[:31] or "Sheet"
    name = cleaned
    n = 2
    while name in used:
        suffix = f" ({n})"
        name = (cleaned[: 31 - len(suffix)]) + suffix
        n += 1
    used.add(name)
    return name


def _is_track_chair(r: Member) -> bool:
    return r.role.strip().lower() == "track chair"


def _track_and_role(r: Member) -> tuple[str, str]:
    """Return (track label, short role code) for grouping in the merged output."""
    info = FILE_TRACK_INFO.get(r.source_file)
    track = info[0] if info else os.path.splitext(r.source_file)[0]
    if info and info[1]:
        return track, info[1]
    role_lower = r.role.lower().strip()
    role_code = ROLE_CODE.get(role_lower, r.role or "PC")
    return track, role_code


def write_merged_workbook(members: list[Member], output_path: str) -> None:
    """Write member rows into one xlsx with one sheet per (track, role).

    Track chairs are dropped — their entries exist in the source files only
    to support cross-file consistency checks. Output keeps only first name,
    middle name, last name, and affiliation; sheet names are like
    "Full Papers - PC", "Resource - PC", "Tutorials - PC".
    """
    kept = [r for r in members if not _is_track_chair(r)]
    dropped = len(members) - len(kept)

    grouped: dict[tuple[str, str], list[Member]] = defaultdict(list)
    for r in kept:
        grouped[_track_and_role(r)].append(r)

    if not grouped:
        print(
            f"\n{C.YEL}⚠ no member rows to write — skipped {output_path}"
            f" ({dropped} track chair row(s) dropped){C.RESET}"
        )
        return

    columns = ["first name", "middle name", "last name", "affiliation"]
    used_names: set[str] = set()
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        for track, role_code in sorted(grouped, key=_sheet_sort_key):
            sheet_label = f"{track} - {role_code}"
            sheet_name = _safe_sheet_name(sheet_label, used_names)
            sorted_recs = sorted(
                grouped[(track, role_code)],
                key=lambda r: (r.last_name.lower(), r.first_name.lower(), r.affiliation.lower()),
            )
            rows = [
                {
                    "first name": r.first_name,
                    "middle name": r.middle_name,
                    "last name": r.last_name,
                    "affiliation": r.affiliation,
                }
                for r in sorted_recs
            ]
            pd.DataFrame(rows, columns=columns).to_excel(
                writer,
                sheet_name=sheet_name,
                index=False,
            )
    print(
        f"\n{C.GREEN}✓ wrote {len(kept)} rows to {output_path}"
        f" across {len(grouped)} sheets"
        f" ({dropped} track chair row(s) dropped){C.RESET}"
    )


# ---------------------------------------------------------------------------
# ANSI capture → HTML report
# ---------------------------------------------------------------------------


# ANSI codes the script actually emits (see class C and the bare \033[1m used
# in _banner). Each maps to inline CSS for the HTML report.
_ANSI_STYLE = {
    "0": None,  # reset
    "1": "font-weight:bold",
    "91": "color:#ff5555",  # bright red
    "92": "color:#50fa7b",  # bright green
    "93": "color:#f1fa8c",  # bright yellow
    "94": "color:#8be9fd",  # bright blue
    "95": "color:#ff79c6",  # bright magenta
    "96": "color:#8be9fd",  # bright cyan
    "97": "color:#ffffff",  # bright white
    "38;5;250": "color:#bcbcbc",  # light grey
    "38;5;253": "color:#dadada",  # near-white grey
}

_ANSI_RE = re.compile(r"\033\[([0-9;]*)m")


class _Tee(io.TextIOBase):
    """Write-through stream: forwards to the real stdout AND a capture buffer."""

    def __init__(self, real: io.TextIOBase, capture: io.StringIO) -> None:
        self._real = real
        self._capture = capture

    def write(self, s: str) -> int:
        self._real.write(s)
        self._capture.write(s)
        return len(s)

    def flush(self) -> None:
        self._real.flush()

    def isatty(self) -> bool:
        return self._real.isatty()


def _ansi_to_html(text: str) -> str:
    """Convert ANSI-coded text to an HTML fragment with inline-styled spans."""
    out: list[str] = []
    open_spans = 0
    i = 0
    for m in _ANSI_RE.finditer(text):
        chunk = text[i:m.start()]
        if chunk:
            out.append(
                chunk.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            )
        codes = [c for c in m.group(1).split(";") if c] or ["0"]
        # Multi-part codes like "38;5;250" arrive as separate split tokens — try
        # them as a triple first, then fall back to single codes.
        triple = ";".join(codes[:3]) if len(codes) >= 3 else None
        if triple and triple in _ANSI_STYLE:
            style = _ANSI_STYLE[triple]
            codes = codes[3:]
            if style:
                out.append(f'<span style="{style}">')
                open_spans += 1
        for code in codes:
            style = _ANSI_STYLE.get(code)
            if style is None:
                # Reset → close every open span
                out.append("</span>" * open_spans)
                open_spans = 0
            else:
                out.append(f'<span style="{style}">')
                open_spans += 1
        i = m.end()
    tail = text[i:]
    if tail:
        out.append(
            tail.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        )
    out.append("</span>" * open_spans)
    return "".join(out)


_HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Committee scan report</title>
<style>
  body {{ background:#1e1f29; color:#f8f8f2; font-family:
         "SF Mono", Menlo, Consolas, monospace; padding:1.5rem; font-size:13px; }}
  pre  {{ white-space:pre-wrap; word-break:break-word; margin:0; line-height:1.4; }}
</style>
</head>
<body><pre>{body}</pre></body>
</html>
"""


def _save_html_report(captured: str, path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(_HTML_TEMPLATE.format(body=_ansi_to_html(captured)))


# ---------------------------------------------------------------------------
# Scan (scripts/scan_committee.py calls scan())
# ---------------------------------------------------------------------------


def _force_colors_on() -> None:
    """Re-enable the C palette regardless of TTY detection.

    Used when --report is set so the captured stream contains ANSI codes that
    can be translated to HTML, even when stdout is being piped.
    """
    global _COLOR
    _COLOR = True
    C.RESET = "\033[0m"
    C.BOLD = "\033[1m"
    C.DIM = "\033[38;5;250m"
    C.RED = "\033[91m"
    C.GREEN = "\033[92m"
    C.YEL = "\033[93m"
    C.BLUE = "\033[94m"
    C.MAG = "\033[95m"
    C.CYAN = "\033[96m"
    C.GREY = "\033[38;5;253m"
    C.WHITE = "\033[97m"


def scan(
    input_dir: str = DEFAULT_INPUT_DIR,
    output: str = DEFAULT_OUTPUT_FILE,
    *,
    no_merge: bool = False,
    layout: str | None = None,
    mappings: str | None = None,
    report: str | None = None,
) -> int:
    """Print the inconsistency report and write the merged workbook.

    Returns the exit status: 0, or 2 if input_dir does not exist. With
    report, the colourised output is also saved as an HTML file.
    """
    if not os.path.isdir(input_dir):
        print(f"Directory not found: {input_dir}", file=sys.stderr)
        return 2

    capture: io.StringIO | None = None
    real_stdout = sys.stdout
    if report:
        capture = io.StringIO()
        _force_colors_on()
        sys.stdout = _Tee(real_stdout, capture)

    try:
        return _scan(input_dir, output, no_merge, layout, mappings)
    finally:
        if capture is not None:
            sys.stdout = real_stdout
            _save_html_report(capture.getvalue(), report)
            print(f"{C.GREEN}✓ wrote HTML report to {report}{C.RESET}")


def _scan(
    input_dir: str,
    output: str,
    no_merge: bool,
    layout: str | None,
    mappings: str | None,
) -> int:
    if layout:
        load_layout(layout)
    members = load_all(input_dir)
    aff_map: dict[str, str] = {}
    if mappings:
        aff_map = load_mappings(mappings)
        print(
            f"{C.DIM}Loaded {len(aff_map)} affiliation replacement(s) "
            f"from {mappings}{C.RESET}"
        )
    aff_matches = normalize(members, aff_map)
    print(f"{C.BOLD}Loaded {len(members)} member rows from {input_dir}/{C.RESET}")

    if aff_map:
        report_affiliation_replacements(aff_matches, aff_map)

    report_per_file_role_counts(members)

    total = 0
    total += report_within_file_duplicates(members)
    total += report_easychair_id_collisions(members)
    total += report_email_collisions(members)

    by_name: dict[tuple[str, str], list[Member]] = defaultdict(list)
    for r in members:
        if r.first_name or r.last_name:
            by_name[r.name_key].append(r)

    _banner("SUSPICIOUS NAME MATCHES ACROSS FILES", C.MAG)
    total += report_same_name_diff_email(by_name)
    total += report_same_name_diff_aff(by_name)
    total += report_same_last_initial_diff_first(members)

    total += report_first_or_last_only(members)
    total += report_missing_affiliations(members)

    _banner(
        f"SUMMARY — {total} potential inconsistency group(s) found",
        C.GREEN if total == 0 else C.YEL,
    )

    if not no_merge:
        write_merged_workbook(members, output)

    estimate_unique_members(members)
    return 0
