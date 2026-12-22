"""The emails to the contact authors: what each paper type gets, and the actions for each paper."""

import re

from make_fixtures import author_row, fixture_config, make_paper, write_export
from toolkit import AcmOpenMembers, author_emails, load_easychair_data, several_institutions
from toolkit.author_emails import _CELL as CELL

HELP = "proceedings@example.org"


def row(sid, first, last, affiliation, email=None, corresponding=False):
    return {**author_row(sid, first=first, last=last, email=email if email is not None else f"{last.lower()}@x.org",
                         corresponding=corresponding), "Affiliation": affiliation}


def emails_for(tmp_path, submissions, authors, files=None):
    source = write_export(tmp_path, submissions, authors, fmt="xlsx" if files else "csv", files=files)
    members = AcmOpenMembers({"Testland": ["Member University"]})
    config = fixture_config(overrides={3: "Workshop"})
    export = load_easychair_data(source, config, acm_open_members=members)
    return {int(e["paper_id"]): e for e in author_emails(export, config,
                                                         help_email=HELP, erights_by="12 January 2027",
                                                         taps_by="12 January 2027", slow_replies_until="4 January 2027",
                                                         register_by="15 January 2027",
                                                         registration_url="https://example.org/register",
                                                         acm_open_members=members)}


def step(email, n):
    """The text of step n of an email."""
    body = email["body"]
    start = body.index(f"STEP {n}.")
    ends = [i for i in (body.find(f"STEP {n + 1}.", start), body.find("QUESTIONS", start)) if i > 0]
    return body[start:min(ends)]


def paper(sid, track, title):
    return {"#": sid, "Track name": track, "Title": title, "Authors": "x", "Decision": "accept"}


def test_emails_adapt_to_the_paper_type_and_list_the_actions(tmp_path):
    emails = emails_for(tmp_path, [
        paper(1, "Full & Perspective", "Full"), paper(2, "Short", "Short"), paper(3, "Short", "Workshop summary"),
    ], [
        row(1, "Ann", "Lee", "Other University", corresponding=True),
        row(1, "Bo", "Kim", "Member University", corresponding=True),
        row(1, "Cy", "Tan", "University of Riverton; Example Research"),
        row(2, "Ann", "Lee", "Other University", corresponding=True),
        row(2, "Bo", "Kim", "Member University"),
        row(2, "DI", "WU", "Third University", email=""),
        row(3, "Ann", "Lee", "Other University", corresponding=True),
    ])

    full = emails[1]
    assert full["to"] == "Bo Kim <kim@x.org>"                       # the marked author at ACM Open
    assert full["cc"] == "Ann Lee <lee@x.org>, Cy Tan <tan@x.org>, proceedings@example.org"
    assert "published as a Full Paper" in full["body"] and "ACM article type" not in full["body"]
    assert ("You are the corresponding author of this paper, because several authors are marked as corresponding "
            "in EasyChair (Ann Lee, Bo Kim), and you are the first of them at an ACM Open institution (Member University).") in step(full, 1)
    assert "You are the corresponding author" not in full["body"].split("STEP 1.")[0]          # not in the opening
    assert "Only the corresponding author will receive the emails from ACM and TAPS." in step(full, 1)
    assert "Only the corresponding author" not in full["body"].split("STEP 1.")[0]
    assert "Take a moment to celebrate before the final steps." in full["body"].split("STEP 1.")[0]
    assert step(full, 1).index("Bo Kim   ← corresponding author") < step(full, 1).index("You are the corresponding")
    assert ("Corresponding author: ACM accepts only one corresponding author for each paper, who will complete the "
            "ACM forms for all authors. If another author must be the corresponding author instead of Bo Kim, "
            "let us know.") in step(full, 1)
    assert "Several affiliations: the affiliation of Cy Tan" in full["body"]
    assert "Article processing charge (APC)." in step(full, 3)
    assert "initiatives-services-authors-site" in step(full, 3)
    assert "ACM Open: " not in full["body"]                       # nothing to do: the contact is a member
    assert HELP in full["body"] and "rightsreview@acm.org" in full["body"]
    assert "Correct or confirm these points for your paper:" in step(full, 1) and "Several affiliations" in step(full, 1)
    assert ("deadlines are:\n\n- ACM eRights form and camera-ready version in TAPS: 12 January 2027 (AoE)\n"
            "- Registration of at least one author: 15 January 2027\n\n"
            "AoE is 23:59 Anywhere on Earth (https://time.is/Anywhere_on_Earth) time.") in full["body"]
    assert "Acceptance is conditional on meeting these deadlines." in full["body"]
    assert '<a href="https://time.is/Anywhere_on_Earth">Anywhere on Earth</a> time' in full["html"]
    assert ">http" not in full["html"] and "](" not in full["html"] + full["body"]   # words as links, not addresses
    assert "- Follow the instructions for LaTeX or Word in the frequently asked questions below." in step(full, 2)
    faq = full["body"].split("FREQUENTLY ASKED QUESTIONS")[1]       # the details for LaTeX and Word are only there
    for detail in ("\\documentclass[sigconf,natbib=true]{acmart}", "accepted-latex-packages", "Manuscript Validation",
                   "preparing-your-article-with-latex", "preparing-your-article-with-microsoft-word"):
        assert detail in faq and detail not in step(full, 2), detail
    assert (f"write to {HELP}. Many answers are in the frequently asked questions below. Please note that we may be slower to reply over the holidays, before 4 January 2027."
            in full["body"].split("QUESTIONS")[1])
    assert [line for line in full["body"].split("\n") if line.startswith("STEP ")] == [
        "STEP 1. NOW: CHECK YOUR AUTHOR DATA", "STEP 2. NOW: PREPARE THE CAMERA-READY VERSION OF YOUR PAPER",
        "STEP 3. BY 12 JANUARY 2027 (AOE): COMPLETE THE ACM ERIGHTS FORM",
        "STEP 4. BY 12 JANUARY 2027 (AOE): UPLOAD THE CAMERA-READY VERSION TO TAPS",
        "STEP 5. BY 15 JANUARY 2027: REGISTER FOR CHIIR 2027"]
    assert "TAPS will email you the PDF and HTML versions" in step(full, 4)
    assert "tapsadmin@aptaracorp.awsapps.com" in step(full, 4) and "once TAPS has accepted it" in step(full, 4)
    assert "final version" not in full["body"]
    assert "Bo Kim   ← corresponding author" in step(full, 1)                       # the author data is in step 1
    assert "At least one author of each paper must register (https://example.org/register) by 15 January 2027" in step(full, 5)
    assert "De-anonymise it: add the authors and any funding acknowledgements, replace" in step(full, 2) and "anonymous=true" not in full["body"] and "The authors and their order cannot change" in step(full, 1)
    assert "sequence of the authors" not in full["body"] and "**" not in full["body"]
    assert "Creative Commons" not in full["body"] and "contact author" not in full["body"].lower()
    assert "contact author" not in full["html"].lower()
    assert "University of Riverton\". If you want" not in full["body"] and "complete the form again" not in full["body"]
    assert "correct them in the form where needed. The authors and their order cannot change" in step(full, 1)
    assert "Tell us as soon as possible if something that you cannot edit in the form needs to change" in step(full, 3)
    assert ("TAPS will print the author block in your camera-ready paper exactly as submitted in the eRights form, not from "
            "your LaTeX or Word source. We will set up your eRights form with the details below, from your EasyChair submission."
            in step(full, 1))
    for repeated in ("cannot change", "exactly as", "Only the corresponding author will receive",
                     "as soon as possible"):
        assert full["body"].count(repeated) == 1, repeated

    short = emails[2]
    assert "the corresponding author, Ann Lee, is not at an ACM Open institution" in short["body"]
    assert "ACM Open: as far as we can tell from ACM's list (https://" in short["body"]    # we may be wrong
    assert "but Bo Kim (Member University) is" in short["body"]
    assert "Missing email: add the email of DI WU in the eRights form" in short["body"]
    assert "Name: \"DI WU\" is not in mixed case" in short["body"]

    workshop = emails[3]
    assert "published as a Workshop" in workshop["body"] and "ACM article type" not in workshop["body"]
    assert "Article processing charge" not in workshop["body"] and "ACM Open:" not in workshop["body"]
    assert "Corresponding author:" not in workshop["body"]               # one marked author: nothing to confirm
    assert "TAPS" in workshop["body"] and HELP in workshop["body"]


def test_a_personal_email_of_an_acm_open_contact_author_is_flagged(tmp_path):
    emails = emails_for(tmp_path, [paper(1, "Short", "P")],
                        [row(1, "Ann", "Lee", "Member University", email="ann.lee@gmail.com", corresponding=True)])
    assert "is not an institutional email" in emails[1]["body"]
    assert "Provide the institutional email in the field \"Institutional Email\" of the eRights form, for ACM to waive the APC." in emails[1]["body"]


def test_institutional_emails_on_a_mail_server_are_not_personal():
    from toolkit.acm_open import PERSONAL_EMAIL as _PERSONAL_EMAIL
    assert all(_PERSONAL_EMAIL.search(e) for e in ["a@gmail.com", "a@yahoo.co.uk", "a@hotmail.fr", "a@web.de"])
    assert not any(_PERSONAL_EMAIL.search(e) for e in ["a@mail.utoronto.ca", "a@live.unt.edu", "a@me.example.edu"])


def test_no_acm_open_author_explains_the_apc(tmp_path):
    emails = emails_for(tmp_path, [paper(1, "Short", "P")],
                        [row(1, "Ann", "Lee", "Other University", corresponding=True)])
    assert "we did not find the institution of any author on ACM's list" in emails[1]["body"]


def test_several_institutions():
    assert several_institutions("University of Riverton; Example Research")
    assert several_institutions("Example Research, University of Milltown")
    assert several_institutions("University of Riverton; Center for Example Studies")
    assert several_institutions("University of Riverton and Example Center Research GmbH")
    assert not several_institutions("Riverton University of Science and Technology")
    assert not several_institutions("School of Computing Science, University of Riverton")
    assert not several_institutions("Example A&M University")
    assert not several_institutions("Centrum Voorbeelden & Informatica")
    assert not several_institutions("Department of Example Engineering & Management, Riverton University")
    assert not several_institutions("Example-Satellite GmbH & Co. KG")
    assert not several_institutions(None)


def test_drafts_carry_the_co_authors_in_cc_and_the_preview_lists_every_email(tmp_path):
    from email import message_from_bytes as parse
    from email.policy import default
    from toolkit import write_email_preview, write_eml_drafts

    emails = emails_for(tmp_path, [paper(1, "Short", "P"), paper(2, "Short", "Q")], [
        row(1, "Ann", "Lee", "Member University", corresponding=True), row(1, "Bo", "Kim", "Other University"),
        row(2, "Ann", "Lee", "Member University", corresponding=True),
    ])
    drafts = write_eml_drafts(list(emails.values()), tmp_path / "drafts")
    first = parse(drafts[0].read_bytes(), policy=default)
    assert (first["To"], first["Cc"], first["X-Unsent"]) == (
        "Ann Lee <lee@x.org>", "Bo Kim <kim@x.org>, proceedings@example.org", "1")
    text = first.get_body(("plain",)).get_content()
    html = first.get_body(("html",)).get_content()
    assert "1. Paper type: your paper will be published as a Short Paper" in text     # every paper gets this check
    assert "\n\n\n" not in text
    assert "<strong>How do I check and approve the result?</strong>" in html
    assert "<strong>12 January 2027</strong>" in html and '<a href="mailto:rightsreview@acm.org">' in html
    assert "<td>Ann Lee <strong>(corresponding author)</strong></td>" in html.replace(f" {CELL}", "")
    assert parse(drafts[1].read_bytes(), policy=default)["Cc"] == "proceedings@example.org"

    page = write_email_preview(list(emails.values()), tmp_path / "emails.html", tmp_path / "drafts").read_text(
        encoding="utf-8")
    assert page.count("<section") == 2 and "paper-1.eml" in page and "Bo Kim &lt;kim@x.org&gt;" in page
    assert "proceedings@example.org" in page
    assert 'href="drafts/paper-1.eml"' in page and "file:" not in page              # relative: the folder can move
    (tmp_path / "page").mkdir()
    other = write_email_preview(list(emails.values()), tmp_path / "page" / "emails.html", tmp_path / "drafts")
    assert 'href="../drafts/paper-1.eml"' in other.read_text(encoding="utf-8")


def test_email_html_preserves_non_ascii_affiliation_characters():
    from email import message_from_bytes
    from email.policy import default
    from toolkit.author_emails import email_message

    affiliation = "Example Place \u2013 Fable University"
    email = {
        "to": "author@example.org",
        "cc": "",
        "subject": "Test",
        "body": affiliation,
        "html": f"<p>{affiliation}</p>",
        "images": {},
    }

    message = message_from_bytes(email_message(email).as_bytes(), policy=default)
    assert affiliation in message.get_body(("plain",)).get_content()
    assert affiliation in message.get_body(("html",)).get_content()


class FakeSMTP:
    """Records what would go to the mail server."""
    instances = []

    def __init__(self, host, port, **kwargs):
        self.host, self.port, self.sent, self.login_args, self.tls = host, port, [], None, False
        FakeSMTP.instances.append(self)

    def ehlo(self):
        pass

    def has_extn(self, name):
        return name == "starttls"

    def starttls(self, context=None):
        self.tls = True

    def login(self, user, password):
        self.login_args = (user, password)

    def send_message(self, message):
        self.sent.append(message)

    def quit(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def sample_emails(tmp_path):
    return list(emails_for(tmp_path, [paper(1, "Short", "P"), paper(2, "Short", "Q"), paper(3, "Short", "R")], [
        row(1, "Ann", "Lee", "Member University", corresponding=True), row(1, "Bo", "Kim", "Other University"),
        row(2, "Ann", "Lee", "Member University", corresponding=True),
        row(3, "Cy", "Tan", "Other University", email="", corresponding=True),
    ]).values())


def test_a_dry_run_sends_nothing(tmp_path, monkeypatch):
    import smtplib
    from toolkit import send_author_emails

    FakeSMTP.instances = []
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    result = send_author_emails(sample_emails(tmp_path), "Chairs <chairs@example.org>", "smtp.example.org",
                                log_file=tmp_path / "sent.csv")
    assert result == {"sent": ["1", "2"], "already_sent": [], "no_email": ["3"]}
    assert FakeSMTP.instances == [] and not (tmp_path / "sent.csv").exists()


def test_sending_uses_tls_logs_each_email_and_does_not_send_twice(tmp_path, monkeypatch):
    import smtplib
    from toolkit import send_author_emails

    FakeSMTP.instances = []
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    emails = sample_emails(tmp_path)
    send = dict(sender="Chairs <chairs@example.org>", smtp_host="smtp.example.org", username="me",
                password="secret", log_file=tmp_path / "sent.csv", reply_to="chairs@example.org",
                dry_run=False, delay=0)

    result = send_author_emails(emails[:1], **send)
    assert result["sent"] == ["1"]
    server = FakeSMTP.instances[0]
    assert server.tls and server.login_args == ("me", "secret")
    message = server.sent[0]
    assert (message["From"], message["To"], message["Cc"], message["Reply-To"]) == (
        "Chairs <chairs@example.org>", "Ann Lee <lee@x.org>",
        "Bo Kim <kim@x.org>, proceedings@example.org", "chairs@example.org")
    assert message["Message-ID"].endswith("@example.org>")

    result = send_author_emails(emails, **send)                 # a second run sends only the rest
    assert result == {"sent": ["2"], "already_sent": ["1"], "no_email": ["3"]}
    assert (tmp_path / "sent.csv").read_text().count("\n") == 3  # header and two emails


def test_sending_refuses_a_server_without_tls(tmp_path, monkeypatch):
    import smtplib
    import pytest
    from toolkit import send_author_emails

    class NoTLS(FakeSMTP):
        def has_extn(self, name):
            return False

    monkeypatch.setattr(smtplib, "SMTP", NoTLS)
    with pytest.raises(RuntimeError, match="STARTTLS"):
        send_author_emails(sample_emails(tmp_path), "chairs@example.org", "smtp.example.org", username="me",
                           password="secret", log_file=tmp_path / "sent.csv", dry_run=False)


def test_names_with_special_characters_are_quoted(tmp_path):
    emails = emails_for(tmp_path, [paper(1, "Short", "P")], [
        row(1, "J.", "Smith", "Member University", corresponding=True), row(1, "Ann", "Lee, Jr", "Other University",
                                                                            email="lee@x.org")])
    assert emails[1]["to"] == '"J. Smith" <smith@x.org>'
    assert emails[1]["cc"] == '"Ann Lee, Jr" <lee@x.org>, proceedings@example.org'


def test_several_affiliations_say_which_institution_is_acm_open(tmp_path):
    emails = emails_for(tmp_path, [paper(1, "Full & Perspective", "P"), paper(2, "Short", "Q"), paper(3, "Short", "R")], [
        row(1, "Ann", "Lee", "Member University; Other University", corresponding=True),
        row(2, "Ann", "Lee", "Other University; Member University", corresponding=True),
        row(2, "Bo", "Kim", "Other University; Third University"),
        row(3, "Ann", "Lee", "Other University; Member University", corresponding=True),
    ])
    first = emails[1]["body"]
    assert "corresponding author's primary affiliation to decide" in first and "initiatives-services-authors-site" in first
    assert 'The institution listed first, "Member University", seems to be an ACM Open institution (Member University).' in first
    second = emails[2]["body"]
    assert ('We did not find the institution listed first, "Other University", on ACM\'s list of ACM Open '
            'institutions, but we found "Member University" (Member University). If that is the primary affiliation, list it first.') in second
    assert ('the affiliation of Bo Kim ("Other University; Third University") seems to name more than one '
            'institution. If it does, enter each one as a separate affiliation in the eRights form, with '
            '"Add Another Affiliation".\n') in second               # a co-author: no primary, no APC
    assert "any of these institutions" not in second
    assert "corresponding author's primary affiliation to decide" not in emails[3]["body"]    # a workshop: no APC


def test_institutions():
    from toolkit.affiliations import institutions
    assert institutions("School of Computing, University of Riverton, Example Research") == [
        "School of Computing, University of Riverton", "Example Research"]
    assert institutions("University of Riverton; EXIS") == ["University of Riverton", "EXIS"]
    assert institutions("Example Research and Riverton University") == ["Example Research", "Riverton University"]
    assert institutions("Centrum Voorbeelden & Informatica") == ["Centrum Voorbeelden & Informatica"]
    assert institutions("Dept. of CS, Riverton University, Milltown") == ["Dept. of CS, Riverton University, Milltown"]
    assert institutions("") == []


def test_the_submitter_is_the_contact_author_and_the_email_says_why(tmp_path):
    def person(r, n):
        return {**r, "Person #": n}
    emails = emails_for(tmp_path, [paper(1, "Short", "P"), paper(2, "Short", "Q"), paper(3, "Short", "Workshop"),
                                  paper(4, "Short", "R"), paper(5, "Short", "S")], [
        person(row(1, "Ann", "Lee", "Member University", corresponding=True), 11),
        person(row(1, "Bo", "Kim", "Member University"), 12),
        person(row(2, "Ann", "Lee", "Other University", corresponding=True), 11),
        person(row(2, "Bo", "Kim", "Other University", corresponding=True), 12),
        person(row(3, "Ann", "Lee", "Other University", corresponding=True), 11),
        person(row(3, "Bo", "Kim", "Member University"), 12),
        person(row(4, "Ann", "Lee", "Other University", corresponding=True), 11),
        person(row(4, "Bo", "Kim", "Member University", corresponding=True), 12),
        person(row(5, "Ann", "Lee", "Other University", corresponding=True), 11),
        person(row(5, "Bo", "Kim", "Member University"), 12),
    ], files=[
        {"Submission #": 5, "Version": 1, "Author #": 11, "Author Name": "Ann Lee"},
        {"Submission #": 4, "Version": 1, "Author #": 11, "Author Name": "Ann Lee"},
        {"Submission #": 3, "Version": 1, "Author #": 11, "Author Name": "Ann Lee"},
        {"Submission #": 1, "Version": 2, "Author #": 11, "Author Name": "Ann Lee"},   # a later version
        {"Submission #": 1, "Version": 1, "Author #": 12, "Author Name": "Bo Kim"},    # the first: the submitter
        {"Submission #": 2, "Version": 1, "Author #": 11, "Author Name": "Ann Lee"},
    ])
    assert emails[3]["to"] == "Ann Lee <lee@x.org>"                      # a workshop pays no APC: the submitter
    fourth = emails[4]
    assert fourth["to"] == "Bo Kim <kim@x.org>" and "ACM Open: " not in fourth["body"]    # not Ann Lee, the submitter
    assert ("because several authors are marked as corresponding in EasyChair (Ann Lee, Bo Kim), and you are the first of "
            "them at an ACM Open institution (Member University). Ann Lee, who submitted the "
            "paper, does not seem to be at one. Only the") in fourth["body"]
    fifth = emails[5]                                                     # Bo Kim is not marked: only recommended
    assert fifth["to"] == "Ann Lee <lee@x.org>"
    assert "but Bo Kim (Member University) is. If that author becomes the corresponding author" in fifth["body"]
    first = emails[1]
    assert first["to"] == "Ann Lee <lee@x.org>"                          # Bo Kim submitted it, but is not marked
    assert "because you are marked as the corresponding author in EasyChair. Only the" in first["body"]
    second = emails[2]
    assert second["to"] == "Ann Lee <lee@x.org>"
    assert ("because you submitted the paper in EasyChair, and you are one of the authors marked as "
            "corresponding (with Bo Kim).") in second["body"]


def test_a_department_before_its_university_is_not_a_second_institution(tmp_path):
    from toolkit.affiliations import institutions
    assert institutions("Centre for Research in Learning, University of Riverton") == [
        "Centre for Research in Learning, University of Riverton"]
    assert institutions("University of A, Centre for Research in X, University of B") == [
        "University of A", "Centre for Research in X, University of B"]
    assert institutions("University of Riverton, Example Research") == ["University of Riverton", "Example Research"]
    body = emails_for(tmp_path, [paper(1, "Short", "P")], [
        row(1, "Ann", "Lee", "School of Research Methods, University of X", corresponding=True)])[1]["body"]
    assert "Several affiliations" not in body and "may include a department or a second institution" in body


def test_without_a_member_list_the_emails_say_nothing_about_acm_open(tmp_path):
    source = write_export(tmp_path, [paper(1, "Short", "P")], [row(1, "Ann", "Lee", "Member University", corresponding=True)])
    export = load_easychair_data(source, fixture_config(overrides={}))
    email = author_emails(export, fixture_config(overrides={}), help_email=HELP, erights_by="5 January 2027",
                          taps_by="12 January 2027")[0]
    assert not any(i.startswith("ACM Open") for i in email["items"])
    assert "Article processing charge (APC)." in email["body"]          # the general APC paragraph stays


def test_the_final_version_step_has_the_rules_of_the_paper_type(tmp_path):
    from make_fixtures import fixture_config
    from toolkit.author_emails import _email_blocks
    from toolkit.model import Author, Paper
    base = fixture_config()
    types = [t.model_copy(update={"call_url": "https://example.org/call", "final_version": "At most 4 pages."})
             for t in base.paper_types]
    config = base.model_copy(update={"paper_types": types})
    paper = Paper(submission_id=1, title="P", authors=[Author(first_name="A", last_name="B", email="a@x.org")],
                  track_name="T", section_name="S", paper_type=types[0].name)
    def step2(config):
        from toolkit.author_emails import _text
        return step({"body": _text(_email_blocks(paper, config, [], help_email=HELP, erights_by="1 Jan", taps_by="1 Jan"), "")}, 2)
    text = step2(config)
    assert (f"- Follow all the instructions in the call for {types[0].display_heading} (https://example.org/call). "
            "At most 4 pages.") in text
    assert "- De-anonymise it" in text and "AI" not in text
    named = config.model_copy(update={"paper_types": [t.model_copy(update={"anonymous": False}) for t in types]})
    assert "De-anonymise" not in step2(named)
    bare = base.model_copy(update={"paper_types": [
        t.model_copy(update={"call_url": None, "final_version": ""}) for t in base.paper_types]})
    assert "Follow all the instructions" not in step2(bare)


def test_separate_erights_and_taps_deadlines():
    from make_fixtures import fixture_config
    from toolkit.author_emails import _email_blocks, _text
    from toolkit.model import Author, Paper
    config = fixture_config()
    paper = Paper(submission_id=1, title="P", authors=[Author(first_name="A", last_name="B", email="a@x.org")],
                  track_name="T", section_name="S", paper_type=config.paper_types[0].name)
    body = _text(_email_blocks(paper, config, [], help_email=HELP, erights_by="5 January 2027",
                               taps_by="12 January 2027"), "")
    assert ("- ACM eRights form: 5 January 2027 (AoE)\n- Camera-ready version in TAPS: 12 January 2027 (AoE)\n\n"
            in body)
    assert "STEP 3. BY 5 JANUARY 2027 (AOE): COMPLETE THE ACM ERIGHTS FORM" in body
    assert "STEP 4. BY 12 JANUARY 2027 (AOE): UPLOAD THE CAMERA-READY VERSION TO TAPS" in body


def test_the_email_says_why_the_corresponding_author_was_chosen():
    from toolkit.author_emails import _contact_reason
    from toolkit.model import Author

    def reason(authors, **fields):
        return _contact_reason(make_paper(authors, **fields))

    def a(last, marked=False, email=True, pid=None, member=""):
        return Author(first_name="A", last_name=last, email=f"{last}@x.org" if email else None,
                      is_corresponding=marked, person_id=pid, acm_open_member=member)

    assert reason([a("One", True, pid=1)], submitter_person_id=1) == (
        "you are marked as the corresponding author in EasyChair, and you submitted the paper")
    assert reason([a("One", pid=1), a("Two", pid=2)], submitter_person_id=1) == (
        "you submitted the paper in EasyChair, and no author is marked as corresponding")
    assert reason([a("One", pid=1), a("Two", True, email=False)], submitter_person_id=1) == (
        "you submitted the paper in EasyChair, and no author with an email is marked as corresponding")
    assert reason([a("One", True)]) == "you are marked as the corresponding author in EasyChair"
    assert reason([a("One", True), a("Two", True)]) == (
        "several authors are marked as corresponding in EasyChair (A One, A Two), and you are the first of them "
        "with an email")
    apc = dict(submitter_person_id=1, acm_type="full paper")
    ending = " at an ACM Open institution (M). A One, who submitted the paper, does not seem to be at one"
    assert reason([a("One", True, pid=1), a("Two", member="M"), a("Three", True, member="M")], **apc) == (
        "several authors are marked as corresponding in EasyChair (A One, A Three), and you are the first of them" + ending)
    assert reason([a("One", pid=1), a("Two", True, member="M")], **apc) == (
        "you are marked as the corresponding author in EasyChair")
    assert reason([a("One", email=False), a("Two")]) == (
        "no author with an email is marked as corresponding in EasyChair, and you are the first author with an email")


def test_a_corresponding_author_with_no_acm_open_institution(tmp_path):
    body = emails_for(tmp_path, [paper(1, "Short", "P")], [
        row(1, "Ann", "Lee", "Other University; Third University", corresponding=True)])[1]["body"]
    assert "List the primary affiliation (the institution where most of the research was done) first." in body
    assert "We did not find any of these institutions on ACM's list of ACM Open institutions." in body


def test_a_single_author_email_does_not_mention_co_authors(tmp_path):
    email = emails_for(tmp_path, [paper(1, "Short", "P")],
                       [row(1, "Ann", "Lee", "Member University", corresponding=False)])[1]
    body = email["body"]
    assert "co-author" not in body.lower() and "Corresponding author:" not in body
    assert "Take a moment to celebrate" in body
    assert "As the only author, you are the corresponding author" in step(email, 1)
    assert "No authors can be added" in step(email, 1) and "their order" not in body
    assert "- Registration: 15 January 2027" in body and "You must register (https://example.org/register) by 15 January 2027" in body


def test_two_authors_with_the_same_email_are_pointed_out(tmp_path):
    email = emails_for(tmp_path, [paper(1, "Short", "P")], [
        row(1, "Ann", "Lee", "Member University", email="lab@x.org", corresponding=True),
        row(1, "Bo", "Kim", "Member University", email="lab@x.org")])[1]
    assert ("Same email: Ann Lee and Bo Kim have the same email lab@x.org. Give each author their own email in the "
            "eRights form.") in email["items"]


def test_the_faq_comes_last_and_embeds_the_screenshots(tmp_path):
    from email import message_from_bytes, policy

    import pytest
    from toolkit import write_email_preview, write_eml_drafts
    from toolkit.author_emails import SCREENSHOTS

    config = fixture_config(overrides={})
    source = write_export(tmp_path, [paper(1, "Short", "P")],
                          [row(1, "Ann", "Lee", "Member University", corresponding=True)], fmt="csv")
    export = load_easychair_data(source, config)
    options = dict(help_email=HELP, erights_by="5 January 2027", taps_by="12 January 2027")

    plain = author_emails(export, config, **options)[0]
    assert plain["body"].index("Best regards") < plain["body"].index("FREQUENTLY ASKED QUESTIONS")
    assert "Screenshot" not in plain["body"] and "<img" not in plain["html"] and plain["images"] == {}

    shots = tmp_path / "shots"
    shots.mkdir()
    with pytest.raises(FileNotFoundError, match="erights-form.png"):
        author_emails(export, config, screenshots_dir=shots, **options)
    for name, (file, _) in SCREENSHOTS.items():
        (shots / file).write_bytes(name.encode())
    emails = author_emails(export, config, screenshots_dir=shots, **options)
    assert "[Screenshot in the HTML version of this email: The author data in the eRights form]" in emails[0]["body"]
    assert not re.search(r"(?<![a-z])(sig)?chi(?![a-z])", emails[0]["body"] + emails[0]["html"], re.I)   # not our rules

    message = message_from_bytes(write_eml_drafts(emails, tmp_path / "drafts")[0].read_bytes(), policy=policy.default)
    html = message.get_body(("related", "html"))
    assert html.get_content_type() == "multipart/related"
    images = {part["Content-ID"]: part.get_content() for part in message.walk() if part.get_content_maintype() == "image"}
    assert images == {f"<{name}>": name.encode() for name in SCREENSHOTS}
    assert all(f'src="cid:{name}"' in message.get_body(("html",)).get_content() for name in SCREENSHOTS)

    page = write_email_preview(emails, tmp_path / "emails.html", tmp_path / "drafts").read_text(encoding="utf-8")
    assert 'src="shots/taps-upload.png"' in page and "cid:" not in page


def test_co_authors_at_acm_open_institutions_in_one_sentence(tmp_path):
    def point(*co_authors):
        body = emails_for(tmp_path, [paper(1, "Short", "P")], [
            row(1, "Ann", "Lee", "Other University", corresponding=True),
            *(row(1, first, last, "Member University") for first, last in co_authors)])[1]["body"]
        return body[body.index("ACM Open: "):]

    assert "but Bo Kim (Member University) is. If that author becomes the corresponding author," in point(("Bo", "Kim"))
    assert ("but Bo Kim (Member University) and Cy Tan (Member University) are. If one of them becomes the "
            "corresponding author,") in point(("Bo", "Kim"), ("Cy", "Tan"))
    assert ("but Bo Kim (Member University), Cy Tan (Member University) and Di Wu (Member University) are. "
            in point(("Bo", "Kim"), ("Cy", "Tan"), ("Di", "Wu")))
