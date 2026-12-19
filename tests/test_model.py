"""
Pydantic model validation tests (toolkit/model.py): Author (including the
email validation), Paper (including the contact-author priority),
ProceedingsExport issue tracking and statistics, and tolerance of authors
with different affiliations or emails across papers.
"""

import pytest
from pydantic import ValidationError

from toolkit.model import (
    Author,
    Paper,
    ProceedingsExport,
    Track,
    validate_author_name_consistency,
)

from make_fixtures import make_paper


def contact_last_names(paper):
    return [a.last_name for a in paper.corresponding_authors]


# --- Author -----------------------------------------------------------------

def test_valid_author():
    author = Author(first_name="John", last_name="Doe", email="john.doe@example.com",
                    affiliation="University of Example", country="USA")
    assert author.full_name == "John Doe"
    assert author.email == "john.doe@example.com"


def test_author_can_have_a_single_name():
    assert Author(first_name="", last_name="Suharto").full_name == "Suharto"
    assert Author(first_name="Suharto", last_name=" ").full_name == "Suharto"


def test_a_single_name_goes_in_the_last_name():
    """ACM eRights rejects an author without a last name."""
    author = Author(first_name="Suharto", last_name="")
    assert (author.first_name, author.last_name) == ("", "Suharto")
    author.email = "s@example.org"  # validate_assignment runs the check again
    assert (author.first_name, author.last_name) == ("", "Suharto")


def test_contact_is_the_first_corresponding_author_at_an_acm_open_institution():
    authors = [Author(first_name="A", last_name="One", email="a@x.org", is_corresponding=True),
               Author(first_name="B", last_name="Two", email="b@x.org", is_corresponding=True, acm_open_member="Member University"),
               Author(first_name="C", last_name="Three", email="c@x.org", acm_open_member="Member University")]
    paper = Paper(submission_id=1, title="T", authors=authors, track_name="T", section_name="S", paper_type="P")
    assert [a.last_name for a in paper.corresponding_authors] == ["Two"]


def test_contact_is_the_first_corresponding_author_if_none_is_at_an_acm_open_institution():
    authors = [Author(first_name="A", last_name="One", email="a@x.org", is_corresponding=True),
               Author(first_name="B", last_name="Two", email="b@x.org", is_corresponding=True),
               Author(first_name="C", last_name="Three", email="c@x.org", acm_open_member="Member University")]
    paper = Paper(submission_id=1, title="T", authors=authors, track_name="T", section_name="S", paper_type="P")
    assert [a.last_name for a in paper.corresponding_authors] == ["One"]


def test_author_without_a_name_is_rejected():
    with pytest.raises(ValidationError):
        Author(first_name=" ", last_name="", email="john.doe@example.com")


def test_invalid_email_is_rejected():
    with pytest.raises(ValidationError):
        Author(first_name="John", last_name="Doe", email="not-an-email")


def test_author_with_minimal_fields():
    author = Author(first_name="Jane", last_name="Smith")
    assert author.email is None and author.affiliation is None


# --- Paper ------------------------------------------------------------------

def test_valid_paper():
    paper = make_paper([Author(first_name="John", last_name="Doe", email="john@example.com"),
                        Author(first_name="Jane", last_name="Smith", email="jane@example.com")],
                       submission_id=123, title="A Great Paper")
    assert paper.author_count == 2
    assert paper.title == "A Great Paper"
    assert len(paper.corresponding_authors) == 1


def test_paper_without_authors_is_rejected():
    with pytest.raises(ValidationError):
        make_paper([])


def test_paper_with_empty_title_is_rejected():
    with pytest.raises(ValidationError):
        make_paper([Author(first_name="John", last_name="Doe")], title="")


def test_first_author_is_contact_when_nobody_is_marked_and_nobody_has_email():
    paper = make_paper([Author(first_name="A", last_name="First"),
                        Author(first_name="B", last_name="Second")])
    assert contact_last_names(paper) == ["First"]


def test_priority_1_first_marked_corresponding_with_email():
    paper = make_paper([
        Author(first_name="A", last_name="First", email="a@example.com"),
        Author(first_name="B", last_name="Second", email="b@example.com", is_corresponding=True),
        Author(first_name="C", last_name="Third", email="c@example.com", is_corresponding=True),
    ])
    assert contact_last_names(paper) == ["Second"]


def test_priority_2_first_author_with_email():
    paper = make_paper([
        Author(first_name="A", last_name="First"),
        Author(first_name="B", last_name="Second", email="b@example.com"),
        Author(first_name="C", last_name="Third", email="c@example.com"),
    ])
    assert contact_last_names(paper) == ["Second"]


def test_priority_3_first_author_fallback():
    paper = make_paper([Author(first_name="A", last_name="First"),
                        Author(first_name="B", last_name="Second")])
    assert contact_last_names(paper) == ["First"]


def test_marked_corresponding_without_email_falls_back_to_first_with_email():
    paper = make_paper([
        Author(first_name="A", last_name="First", email="a@example.com"),
        Author(first_name="B", last_name="Second", is_corresponding=True),
    ])
    assert contact_last_names(paper) == ["First"]


@pytest.mark.parametrize("authors, priority", [
    ([Author(first_name="A", last_name="First", email="a@example.com", is_corresponding=True)], 1),
    ([Author(first_name="A", last_name="First"), Author(first_name="B", last_name="Second", email="b@example.com")], 2),
    ([Author(first_name="A", last_name="First", is_corresponding=True)], 3),
])
def test_paper_records_how_the_contact_author_was_chosen(authors, priority):
    paper = make_paper(authors)
    assert paper.contact_priority == priority
    assert paper.contact_author is paper.corresponding_authors[0]


def test_contact_author_choice_survives_revalidation_in_a_track():
    paper = make_paper([
        Author(first_name="A", last_name="First"),
        Author(first_name="B", last_name="Second", email="b@example.com", is_corresponding=True),
        Author(first_name="C", last_name="Third", email="c@example.com", is_corresponding=True),
    ])
    track = Track(original_name="T", section_name="T", papers=[paper])   # runs the validator again
    assert track.papers[0] is paper
    assert [a.last_name for a in paper.marked_corresponding] == ["Second", "Third"]
    assert (paper.contact_priority, contact_last_names(paper)) == (1, ["Second"])

    unmarked = make_paper([Author(first_name="A", last_name="First", email="a@example.com")])
    Track(original_name="T", section_name="T", papers=[unmarked])
    assert unmarked.contact_priority == 2 and unmarked.marked_corresponding == []


def test_priority_0_the_submitter_among_the_marked_authors():
    authors = [
        Author(first_name="A", last_name="First", email="a@example.com", is_corresponding=True, person_id=1),
        Author(first_name="B", last_name="Second", email="b@example.com", is_corresponding=True, person_id=2),
    ]
    paper = make_paper(authors, submitter_person_id=2)
    assert (paper.contact_priority, contact_last_names(paper)) == (0, ["Second"])
    assert paper.submitter is authors[1] and paper.marked_corresponding == authors
    Track(original_name="T", section_name="T", papers=[paper])                 # runs the validator again
    assert (paper.contact_priority, contact_last_names(paper)) == (0, ["Second"])
    assert paper.marked_corresponding == authors


def test_priority_0_prefers_a_marked_acm_open_author_to_a_submitter_who_is_not_at_one():
    def choice(submitter, *members, marked=(), no_email=(), acm_type="short paper"):
        authors = [Author(first_name="A", last_name=f"Author{n}", person_id=n, acm_open_member="M" if n in members else "",
                          email=None if n in no_email else f"a{n}@example.com", is_corresponding=n in marked)
                   for n in (1, 2, 3)]
        paper = make_paper(authors, submitter_person_id=submitter, acm_type=acm_type)
        Track(original_name="T", section_name="T", papers=[paper])             # runs the validator again
        assert paper.contact_is_submitter == (paper.contact_author.person_id == submitter)
        return paper.contact_priority, paper.contact_author.person_id

    assert choice(3, 1, 2, 3, marked=(1, 2, 3)) == (0, 3)       # the submitter is at a member institution
    assert choice(1, 2, 3, marked=(1, 3)) == (0, 3)             # not at one: the first marked author who is
    assert choice(1, 2, marked=(1, 3)) == (0, 1)                # never an author without the mark
    assert choice(2, marked=(1, 2)) == (0, 2)                   # nobody is at one: the submitter
    assert choice(1, 2, marked=(1, 2), acm_type="demonstration") == (0, 1)     # no APC: the submitter
    assert choice(1, 1, marked=(2, 3)) == (1, 2)                # a submitter without the mark: a marked author
    assert choice(2) == (0, 2)                                  # nobody is marked: the submitter
    assert choice(2, marked=(1,), no_email=(1,)) == (0, 2)      # no marked author has an email: the submitter


def test_a_submitter_without_email_or_not_an_author_falls_back_to_the_marked_author():
    for submitter in (1, 99):
        paper = make_paper([
            Author(first_name="A", last_name="First", person_id=1),
            Author(first_name="B", last_name="Second", email="b@example.com", is_corresponding=True, person_id=2),
        ], submitter_person_id=submitter)
        assert (paper.contact_priority, contact_last_names(paper)) == (1, ["Second"])


def test_paper_keeps_the_authors_marked_corresponding():
    paper = make_paper([
        Author(first_name="A", last_name="First", email="a@example.com"),
        Author(first_name="B", last_name="Second", email="b@example.com", is_corresponding=True),
        Author(first_name="C", last_name="Third", email="c@example.com", is_corresponding=True),
    ])
    assert [a.last_name for a in paper.marked_corresponding] == ["Second", "Third"]
    assert contact_last_names(paper) == ["Second"]


# --- ProceedingsExport --------------------------------------------------------

def test_issue_tracking():
    export = ProceedingsExport(proceeding_id="2026-TEST", conference_name="TEST 2026")
    export.add_issue("warning", "test_category", "This is a test warning", paper_id=123)
    export.add_issue("error", "test_category", "This is a test error", paper_id=124, author_name="Test Author")
    assert len(export.validation_issues) == 2
    assert (export.error_count, export.warning_count) == (1, 1)
    assert export.has_errors and export.has_warnings


def test_statistics_count_unique_authors():
    john = dict(first_name="John", last_name="Doe", email="john@example.com")
    paper1 = make_paper([Author(**john), Author(first_name="Jane", last_name="Smith", email="jane@example.com")],
                        submission_id=1)
    paper2 = make_paper([Author(**john)], submission_id=2)  # same person as on paper 1
    export = ProceedingsExport()
    export.tracks.append(Track(original_name="Track A Original", section_name="Section A", papers=[paper1, paper2]))
    export.update_statistics()
    assert (export.total_papers, export.total_authors, export.unique_authors) == (2, 3, 2)


# --- Different affiliations / emails across papers ----------------------------

def export_with(*papers):
    export = ProceedingsExport()
    export.tracks.append(Track(original_name="Track", section_name="Section", papers=list(papers)))
    return export


def test_different_affiliations_across_papers_are_not_flagged():
    john = dict(first_name="John", last_name="Doe", email="john@example.com", country="USA")
    paper1 = make_paper([Author(**john, affiliation="MIT")], submission_id=1)
    paper2 = make_paper([Author(**john, affiliation="Stanford")], submission_id=2)
    assert [a.affiliation for p in (paper1, paper2) for a in p.authors] == ["MIT", "Stanford"]

    issues = validate_author_name_consistency(export_with(paper1, paper2))
    assert [i for i in issues if i.severity in ("error", "warning")] == []


def test_different_emails_across_papers_are_info_only():
    paper1 = make_paper([Author(first_name="Jane", last_name="Smith", email="jane@mit.edu", affiliation="MIT")],
                        submission_id=3)
    paper2 = make_paper([Author(first_name="Jane", last_name="Smith", email="jane@stanford.edu",
                                affiliation="Stanford")], submission_id=4)
    issues = validate_author_name_consistency(export_with(paper1, paper2))
    assert [i for i in issues if i.severity == "error"] == []
    assert [i.severity for i in issues] == ["info"]


# --- Email validation -------------------------------------------------------

@pytest.mark.parametrize("email", [
    "sean.o'brien@example.ie",
    "jörg@uni-münchen.de",
    "first+tag@sub.example.co.uk",
    "a@b.museum",
])
def test_valid_emails_are_kept(email):
    assert Author(first_name="A", last_name="B", email=email).email == email.lower()


@pytest.mark.parametrize("email", ["not-an-email", "two@@example.org", "a b@example.org", "a@example", "a@example."])
def test_malformed_emails_are_rejected(email):
    with pytest.raises(ValidationError):
        Author(first_name="A", last_name="B", email=email)


def test_apostrophe_email_keeps_its_owner_as_contact_author():
    authors = [
        Author(first_name="Sean", last_name="O'Brien", email="sean.o'brien@example.ie", is_corresponding=True),
        Author(first_name="Ann", last_name="Lee", email="ann@example.org", is_corresponding=True),
    ]
    paper = make_paper(authors)
    assert [a.full_name for a in paper.corresponding_authors] == ["Sean O'Brien"]
