"""
Synthetic EasyChair exports for tests and for trying the notebook.

All people, emails and papers are invented. The tracks are the CHIIR 2027
EasyChair tracks (no form fields). Each paper exercises one case:

  #1  'Full & Perspective'; authors listed out of order in the author rows;
      2nd AND last author marked corresponding  → contact must be the 2nd
  #2  'Short'; address-style affiliation → affiliation_too_detailed
  #3  'Demo, Design & Resource' (no rule: set by override); nobody marked
      corresponding  → first author with email
  #4  'DC'  → Doctoral Consortium
  #5  Rejected  → not exported
  #6  Accepted in an unknown track  → 'uncategorised' error
  #7  'Full & Perspective' perspective paper; non-ASCII name; author with
      blank affiliation filled from their other paper (#1)
  #8  'Workshops & Tutorials' (no rule: set by override); same author as #1
      with a different affiliation (kept)

fixture_config() is the real 2027 config (config/chiir2027.json) plus
the overrides a chair would set for #3 and #8.

Usage:
    python tests/make_fixtures.py [output_dir]   # default: tests/data
"""

import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_2027 = REPO_ROOT / "config" / "chiir2027.json"

TICK = "✔"

SUBMISSIONS = [
    # id, track, title, authors (true order), decision
    (1, "Full & Perspective", "Searching Together: Collaborative Query Formulation",
     "Ada Lovelace, Bram Visser and Chen Wei", "accept"),
    (2, "Short", "Short Notes on Relevance", "Dana Scully", "probably accept"),
    (3, "Demo, Design & Resource", "A Demo of Conversational Browsing",
     "Eli Novak and Fay Okafor", "accept"),
    (4, "DC", "Doctoral Work on Search as Learning", "Gus Moreau", "accept"),
    (5, "Full & Perspective", "A Rejected Paper", "Hana Ito", "reject"),
    (6, "Misc", "An Uncategorised Paper", "Ivan Petrov", "accept"),
    (7, "Full & Perspective", "Perspectives on Interactive IR",
     "Zoë Ångström and Ada Lovelace", "accept"),
    (8, "Workshops & Tutorials", "Tutorial: Running User Studies", "Ada Lovelace", "accept"),
]

# What a chair sets in PAPER_TYPE_OVERRIDES for the two combined tracks
FIXTURE_OVERRIDES = {3: "Demonstration Paper", 8: "Tutorial"}


AUTHORS = [
    # submission, first, last, email, country, affiliation, person id, corresponding
    (1, "Chen", "Wei", "chen.wei@example.edu", "China", "Example University", 103, True),
    (1, "Ada", "Lovelace", "ada@example.ac.uk", "United Kingdom", "University of Example", 101, False),
    (1, "Bram", "Visser", "bram@example.nl", "Netherlands", "Example Institute of Technology", 102, True),
    (2, "Dana", "Scully",
     "dana@example.ac.uk", "United Kingdom",
     "School of Computing, University of Example, 18 Example Street, Glasgow G12 8QQ, United Kingdom",
     104, True),
    (3, "Eli", "Novak", "eli@example.cz", "Czech Republic", "Example Technical University", 105, False),
    (3, "Fay", "Okafor", "fay@example.ng", "Nigeria", "University of Example Lagos", 106, False),
    (4, "Gus", "Moreau", "gus@example.fr", "France", "Université d'Exemple", 107, True),
    (5, "Hana", "Ito", "hana@example.jp", "Japan", "Example University Tokyo", 108, True),
    (6, "Ivan", "Petrov", "ivan@example.bg", "Bulgaria", "Example Academy", 109, True),
    (7, "Zoë", "Ångström", "zoe@example.se", "Sweden", "Exempel Universitet", 110, True),
    (7, "Ada", "Lovelace", "ada@example.ac.uk", "", "", 101, False),
    (8, "Ada", "Lovelace", "ada@example.ac.uk", "United Kingdom", "Example Analytical Engines Ltd", 101, True),
]


# submission: person id of the author who submitted it (none for #3: the submitter is unknown)
SUBMITTERS = {1: 102, 2: 104, 4: 107, 5: 108, 6: 109, 7: 110, 8: 101}


def submissions_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "#": sid, "Track #": 1, "Track name": track, "Title": title, "Authors": authors,
                "Submitted": "2026-10-01 12:00", "Last updated": "2026-10-08 09:30",
                "Form fields": "", "Keywords": "search\nusers", "Decision": decision,
                "Abstract": f"Abstract of {title}.",
            }
            for sid, track, title, authors, decision in SUBMISSIONS
        ]
    )


def authors_frame(csv_variant: bool = False) -> pd.DataFrame:
    """Excel column names, or the CSV download's names when csv_variant."""
    affiliation, corresponding = ("Organization", "Corresponding author") if csv_variant else ("Affiliation", "Corresponding?")
    mark = "yes" if csv_variant else TICK
    return pd.DataFrame(
        [
            {
                "Submission #": sid, "First name": first, "Last name": last, "Email": email,
                "Country": country, affiliation: aff, "Web page": "", "Person #": pid,
                corresponding: mark if corr else "",
            }
            for sid, first, last, email, country, aff, pid, corr in AUTHORS
        ]
    )


def files_rows() -> list:
    """Rows of the table 'Submission files'."""
    return [{"Submission #": sid, "Version": 1, "Author #": person} for sid, person in SUBMITTERS.items()]


def taps_frame() -> pd.DataFrame:
    """A small ACM TAPS 'Export Metadata' sheet for the table-of-contents step."""
    return pd.DataFrame(
        [
            {"ORDER ID": 2, "PAPER TYPE": "Full Paper", "TITLE": "Perspectives on Interactive IR",
             "FIRST AUTHOR": "Zo&#x00EB; &#x00C5;ngstr&#x00F6;m",
             "OTHER AUTHORS": "Ada Lovelace!~!University of Example", "PDFPAGES": 11},
            {"ORDER ID": 1, "PAPER TYPE": "Full Paper",
             "TITLE": "Searching Together&#x003A; Collaborative Query Formulation",
             "FIRST AUTHOR": "Ada Lovelace",
             "OTHER AUTHORS": "Bram Visser!~!Example Institute of Technology!;!Chen Wei!~!Example University",
             "PDFPAGES": 12},
            {"ORDER ID": 3, "PAPER TYPE": "Short Paper", "TITLE": "Short Notes on Relevance",
             "FIRST AUTHOR": "Dana Scully", "OTHER AUTHORS": "", "PDFPAGES": 5},
        ]
    )


def fixture_config(overrides=None):
    """config/chiir2027.json with FIXTURE_OVERRIDES (or the given overrides)."""
    from toolkit import ConferenceConfig

    base = ConferenceConfig.from_json(CONFIG_2027)
    return ConferenceConfig.model_validate(
        {**base.model_dump(), "paper_type_overrides": FIXTURE_OVERRIDES if overrides is None else overrides})


def author_row(submission_id, first="Ann", last="Lee", email="ann@x.org", corresponding=True) -> dict:
    """One Authors row (Excel column names) with invented defaults."""
    return {"Submission #": submission_id, "First name": first, "Last name": last, "Email": email,
            "Affiliation": "U", "Country": "UK", "Corresponding?": TICK if corresponding else ""}


def write_export(out_dir, submissions, authors=None, fmt="csv", files=None):
    """
    Write a small EasyChair export from row dicts and return its source: the
    CSV files (submission.csv, author.csv, and submission_file.csv if files is
    given), or the .xlsx path when fmt="xlsx".
    Without authors, each submission gets one author_row(). files: rows of
    the table 'Submission files'.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    submissions_df = pd.DataFrame(submissions)
    authors_df = pd.DataFrame(authors if authors is not None else [author_row(s["#"]) for s in submissions])
    if fmt == "xlsx":
        source = out / "export.xlsx"
        with pd.ExcelWriter(source) as writer:
            submissions_df.to_excel(writer, sheet_name="Submissions", index=False)
            authors_df.to_excel(writer, sheet_name="Authors", index=False)
            if files is not None:
                pd.DataFrame(files).to_excel(writer, sheet_name="Submission files", index=False)
        return source
    source = (out / "submission.csv", out / "author.csv")
    submissions_df.to_csv(source[0], index=False)
    authors_df.to_csv(source[1], index=False)
    if files is not None:
        source += (out / "submission_file.csv",)
        pd.DataFrame(files).rename(columns=str.lower).to_csv(source[2], index=False)
    return source


def make_paper(authors, submission_id=1, title="Paper", **fields):
    """A Paper with the given authors (Author objects) and invented track, section and type."""
    from toolkit.model import Paper

    return Paper(submission_id=submission_id, title=title, authors=authors,
                 track_name="Track", section_name="Section", paper_type="Type", **fields)


def papers(export) -> dict:
    """Exported papers by submission number."""
    return {p.submission_id: p for t in export.tracks for p in t.papers}


def issues(export, category) -> list:
    """Validation issues of one category."""
    return [i for i in export.validation_issues if i.category == category]


def write_fixtures(out_dir) -> dict:
    """Write export.xlsx, the three CSV files and ExportMetadata.xlsx; return their paths."""
    xlsx = write_export(out_dir, submissions_frame(), authors_frame(), fmt="xlsx", files=files_rows())
    submission_csv, author_csv, files_csv = write_export(out_dir, submissions_frame(), authors_frame(csv_variant=True),
                                                         files=files_rows())
    taps_xlsx = Path(out_dir) / "ExportMetadata.xlsx"
    taps_frame().to_excel(taps_xlsx, index=False)
    return {"xlsx": xlsx, "submission_csv": submission_csv, "author_csv": author_csv, "files_csv": files_csv,
            "taps_xlsx": taps_xlsx}


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "data"
    for name, path in write_fixtures(target).items():
        print(f"{name}: {path}")
