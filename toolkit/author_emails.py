"""
Emails to the contact authors
=============================

author_emails() writes one email for each paper, to send before the eRights
upload. Each email gives:

- the next steps, with their deadlines: correct the author data, prepare
  the camera-ready version, complete the eRights form, upload to TAPS and
  check what TAPS makes, register
- the author data that TAPS will print in the heading (see heading_previews)
- what the authors must correct or confirm for this paper: the contact author
  that we chose, the paper type, authors
  with several institutions in one affiliation, missing emails and
  affiliations, names in capitals, and the ACM Open status
- open access and article processing charges (APCs), for full and short papers
  (APC_ARTICLE_TYPES: the other types are not APC-eligible)
- the address for questions
- answers to frequent questions about eRights and TAPS, with screenshots if
  screenshots_dir has them (see SCREENSHOTS)

Each email has an HTML version and a plain text version.

To send them:

- write_eml_drafts: one draft (.eml) per paper, to the contact author with the
  co-authors and proceedings email in Cc, to open and send from any mail client.
- write_email_preview: one HTML page with all the emails, to check them before
  sending, with a link to each draft.
- send_author_emails: sends them through an SMTP server, from an address that
  can send (not a mailing list), as a dry run unless dry_run=False, and logs
  each sent email. The notebook does not use it: it writes the drafts.

Usage:
    from toolkit.author_emails import author_emails, write_email_preview, write_eml_drafts

    emails = author_emails(export, config, help_email="proceedings@example.org", erights_by="12 January 2027", taps_by="12 January 2027")
    write_eml_drafts(emails, "out/drafts")
    write_email_preview(emails, "out/author-emails.html", "out/drafts")
"""

import base64
import csv
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from email.headerregistry import Address
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from urllib.parse import quote
from xml.sax.saxutils import escape

from .acm_open import ACM_OPEN_LIST_URL, AcmOpenMembers, acm_open_status
from .affiliations import CANNOT_SEPARATE, SEVERAL_INSTITUTIONS, affiliation_detail_problems, institutions
from .easychair.rules import ConferenceConfig
from .model import Author, Paper, ProceedingsExport
from .previews import heading_previews

# ACM's page on open access, with the APCs of each year
ACM_OPEN_ACCESS_POLICY_URL = "https://www.acm.org/publications/openaccess"
ACM_OPEN_ACCESS_URL = "https://authors.acm.org/open-access/initiatives-services-authors-site"

TAPS_WORKFLOW_URL = "https://authors.acm.org/proceedings/production-information/taps-production-workflow"
TAPS_GUIDE_URL = "https://www.acm.org/binaries/content/assets/publications/taps/acm_taps.pdf"

LATEX_PACKAGES_URL = "https://authors.acm.org/proceedings/production-information/accepted-latex-packages"
LATEX_GUIDE_URL = "https://authors.acm.org/proceedings/production-information/preparing-your-article-with-latex"
WORD_GUIDE_URL = ("https://authors.acm.org/proceedings/production-information/"
                  "preparing-your-article-with-microsoft-word")
ACCESSIBILITY_URL = "https://www.sigaccess.org/welcome-to-sigaccess/resources/describing-figures/"
CCS_URL = "https://dl.acm.org/ccs"
ORCID_URL = "https://orcid.org"
AOE_URL = "https://time.is/Anywhere_on_Earth"

# The screenshots of the FAQ: {name: (file in screenshots_dir, caption)}. The name is the Content-ID in the email.
SCREENSHOTS = {
    "erights-form": ("erights-form.png", "The author data in the eRights form"),
    "taps-upload": ("taps-upload.png", "The TAPS page to upload your files"),
    "taps-approval": ("taps-approval.png", "The TAPS page to check and approve your paper"),
}


def _address(author: Author) -> str:
    """'Name <email>', with the name in quotes if it has characters that have a meaning in an address."""
    return str(Address(author.full_name, *author.email.rsplit("@", 1)))


def _names(authors: List[Author]) -> str:
    return ", ".join(a.full_name for a in authors)


def _primary_affiliation_note(author: Author, parts: List[str], acm_open_members: Optional[AcmOpenMembers]) -> str:
    """For a corresponding author with several institutions (parts, from institutions()): the primary affiliation
    decides the APC, and which of the institutions is an ACM Open member."""
    note = (f" For open access, ACM will look at the corresponding author's primary affiliation to decide [whether an APC "
            f"will be due]({ACM_OPEN_ACCESS_URL}).")
    if not acm_open_members:
        return note
    status = [(part, acm_open_members.match(part, author.country)) for part in parts]
    primary, primary_member = status[0]
    others = [(part, member) for part, member in status[1:] if member]
    if primary_member:
        note += (f" The institution listed first, \"{primary}\", seems to be an ACM Open institution "
                 f"({primary_member}).")
    elif others:
        names = " and ".join(f"\"{part}\" ({member})" for part, member in others)
        note += (f" We did not find the institution listed first, \"{primary}\", on ACM's list of ACM Open "
                 f"institutions, but we found {names}. If {'that' if len(others) == 1 else 'one of these'} is the "
                 f"primary affiliation, list it first.")
    else:
        note += " We did not find any of these institutions on ACM's list of ACM Open institutions."
    return note


def _contact_reason(paper: Paper) -> str:
    """Why Paper.validate_corresponding_author chose the corresponding author, to them ("because ...")."""
    contact = paper.contact_author
    marked = paper.marked_corresponding
    several = f"several authors are marked as corresponding in EasyChair ({_names(marked)}), and you are the first of them"
    at_member = f"at an ACM Open institution ({contact.acm_open_member})"
    if paper.contact_priority == 0:
        if not paper.contact_is_submitter:
            return (f"{several} {at_member}. {paper.submitter.full_name}, who submitted the paper, does not seem to be "
                    "at one")
        if not paper.contact_was_marked:
            return (f"you submitted the paper in EasyChair, and no author {'with an email ' if marked else ''}is marked "
                    "as corresponding")
        if len(marked) == 1:
            return "you are marked as the corresponding author in EasyChair, and you submitted the paper"
        return ("you submitted the paper in EasyChair, and you are one of the authors marked as corresponding "
                f"(with {_names([a for a in marked if a is not contact])})")
    if paper.contact_priority == 1:
        if len(marked) == 1:
            return "you are marked as the corresponding author in EasyChair"
        return f"{several} {at_member if contact.acm_open_member else 'with an email'}"
    if paper.contact_priority == 2:
        return ("no author with an email is marked as corresponding in EasyChair, and you are the first author "
                "with an email")
    return "no author has an email in EasyChair, and you are the first author"


def _action_items(paper: Paper, export: ProceedingsExport,
                  acm_open_members: Optional[AcmOpenMembers] = None) -> List[str]:
    """What the authors of this paper must correct or confirm, one paragraph each."""
    items = [
        f"Paper type: your paper will be published as a {paper.paper_type} in the section "
        f"\"{paper.section_name}\" of the proceedings. "
        f"If this is not the type of your accepted submission, tell us ASAP."
    ]
    contact = paper.contact_author
    marked = paper.marked_corresponding
    if paper.contact_priority == 3:
        items.append("Corresponding author: no author has an email in EasyChair. Send us the email of the "
                     "corresponding author. Without it, nobody will receive the ACM forms.")
    elif len(paper.authors) > 1 and (len(marked) > 1 or not paper.contact_was_marked):
        # a choice that is not obvious: let the authors confirm it
        items.append(f"Corresponding author: ACM accepts only one corresponding author for each paper, who will "
                         f"complete the ACM forms for all authors. If another author must be the corresponding "
                     f"author instead of {contact.full_name}, let us know.")

    for author in paper.authors:
        parts = institutions(author.affiliation)
        several = len(parts) >= 2
        if several:
            item = (f"Several affiliations: the affiliation of {author.full_name} (\"{author.affiliation}\") seems "
                    f"to name more than one institution. If it does, enter each one as a separate affiliation in "
                    f"the eRights form, with \"Add Another Affiliation\".")
            if author is contact:  # only the corresponding author's primary affiliation matters (for the APC)
                item += " List the primary affiliation (the institution where most of the research was done) first."
                if paper.apc_eligible:
                    item += _primary_affiliation_note(author, parts, acm_open_members if export.acm_open_checked else None)
            items.append(item)
        problems = [p for p in affiliation_detail_problems(author.affiliation, author.country)
                    if not (several and p in (SEVERAL_INSTITUTIONS, CANNOT_SEPARATE))]  # explained above
        if problems:
            items.append(
                f"Affiliation: the affiliation of {author.full_name} (\"{author.affiliation}\") "
                f"{'; '.join(problems)}. Correct it in the eRights form."
            )

    no_affiliation = [a for a in paper.authors if not a.affiliation]
    if no_affiliation:
        items.append(f"Missing affiliation: add the affiliation of {_names(no_affiliation)} in the eRights form.")
    no_email = [a for a in paper.authors if not a.has_email and a is not contact]
    if no_email:
        items.append(f"Missing email: add the email of {_names(no_email)} in the eRights form. ACM needs a "
                     f"different email for each author.")

    for first, author in paper.same_email_pairs():
        items.append(f"Same email: {first.full_name} and {author.full_name} have the same email {author.email}. "
                     f"Give each author their own email in the eRights form.")

    for author in paper.authors:
        if not author.has_mixed_case_name:
            items.append(f"Name: \"{author.full_name}\" is not in mixed case. Correct it in the eRights form, for "
                         f"example \"Ana Silva\".")

    if paper.apc_eligible and export.acm_open_checked:  # unchecked, nobody seems to be at an ACM Open institution
        items += _acm_open_items(paper)
    return items


def _acm_open_items(paper: Paper) -> List[str]:
    contact = paper.contact_author
    status = acm_open_status(paper)
    if status.kind == "personal_email":
        return [f"ACM Open: the corresponding author, {contact.full_name}, is at an ACM Open institution "
                f"({contact.acm_open_member}), but the email {contact.email} is not an institutional email. "
                f"Provide the institutional email in the field \"Institutional Email\" of the eRights form, for ACM "
                f"to waive the APC."]
    if status.kind == "member":
        return []
    if status.kind == "co_author":
        that_author = "that author" if len(status.members) == 1 else "one of them"
        return [f"ACM Open: as far as we can tell from [ACM's list]({ACM_OPEN_LIST_URL}), the corresponding author, "
                f"{contact.full_name}, is not at an ACM Open institution, but {status.members_are()}. If {that_author} becomes the corresponding author, with the "
                f"institutional email, ACM will waive the APC. Let us know if this is not correct, or if we must change the corresponding author."]
    return [f"ACM Open: we did not find the institution of any author on [ACM's list of ACM Open institutions]"
            f"({ACM_OPEN_LIST_URL}). If the institution of an author takes part in ACM Open under another name, "
            f"tell us, and make that author the corresponding author, with the institutional email. Otherwise ACM "
            f"will ask for an APC (see step 3)."]


# An email is a list of blocks: ("h", heading), ("p", paragraph), ("ul" or "ol", [items]), ("authors", paper) or
# ("img", a name in SCREENSHOTS).
# In the text, **words** are bold in HTML, and [words](web address) are a link in HTML and "words (web address)" in
# plain text. In HTML, other web addresses and email addresses become links too.
Block = Tuple[str, Any]


_OPEN_ACCESS_BLOCK: Block = (
    "p", f"**Article processing charge (APC).** Since 1 January 2026, [all ACM publications are fully open access]({ACM_OPEN_ACCESS_POLICY_URL}). "
         f"Open access publishing requires paying an APC. ACM will waive the APC if the "
         f"corresponding author's primary affiliation is in [ACM Open]({ACM_OPEN_LIST_URL}) and they use their institutional "
         f"email in the field \"Institutional Email\". "
         f"Otherwise, you may have to pay an APC, see [ACM's information about APCs]({ACM_OPEN_ACCESS_URL}).")


def _faq_blocks(help_email: str, solo: bool, screenshots: bool) -> List[Block]:
    """Frequent questions about eRights and TAPS (adapted from ACM's pages and the CHI 2027
    instructions, https://chi2027.acm.org/publication-ready-author-instructions/, which the emails do not mention:
    their deadlines and steps differ)."""
    def image(name):
        return [("img", name)] if screenshots else []

    return [
        ("h", "Frequently asked questions"),
        ("p", "**Which email address goes where in the eRights form?**"),
        ("ul", ["\"Email\" will be printed on your paper.",
                "\"Institutional Email\" determines whether you will be asked to pay an APC. It will not be printed."]),
        ("p", "**What else must I fill in?**"),
        ("ul", [f"The [ORCID]({ORCID_URL}) of {'the author' if solo else 'every author'} and the city of every "
                "affiliation. EasyChair does not give us these.",
                "Outside the US, leave \"State / Province\" empty if it is the same as the city. Otherwise the name "
                "will be printed twice.",
                "At the end, click \"finalize all data\". Without it, you will not get the email from TAPS."]),
        *image("erights-form"),
        ("p", "**I did not get the email from TAPS. What can I do?**"),
        ("p", "Check your spam folder. If there is no email 48 hours after you finalised the eRights form, write to "
              f"{help_email}."),
        ("p", "**What must I check before I upload?**"),
        ("ul", ["There are no tracked changes or comments, and nothing runs into the margins.",
                "Acknowledgements come first, then references, then appendices.",
                "Table captions are above the tables, and figure captions are below the figures.",
                "Diagrams are vector graphics, or PNG with at least 300 dpi. Use JPG only for photos.",
                "Material from others names its author, copyright holder and source."]),
        ("p", "**I use LaTeX. What must I do?**"),
        ("ul", ["Use \\documentclass[sigconf,natbib=true]{acmart}. Only one file can have a \\documentclass command, so remove any other "
                "acmart template sample files.",
                f"Use only [packages accepted by TAPS]({LATEX_PACKAGES_URL}).",
                "Add the rights commands from the eRights confirmation before \\begin{document}, and remove the "
                "\\received commands.",
                "Put web addresses in \\url{}.",
                "Make sure that the title and the authors each fit on one line at the top of the pages. If not, use "
                "\\title[short title]{...} and \\renewcommand{\\shortauthors}{...}.",
                "Correct all errors. Check your bibliography for any missing, incorrect, duplicated, or incomplete entries.",
                f"For more details, see [ACM's LaTeX guide]({LATEX_GUIDE_URL})."]),
        ("p", "**I use Word. What must I do?**"),
        ("ul", ["Attach ACM's \"primary article template\" to your document, and give every part of the text a style of "
                "the template.",
                "Run \"Crosslinking\", and then \"Manuscript Validation\". Upload the file only when the validation "
                "succeeds.",
                "You do not have to add the copyright block: TAPS adds it.",
                f"For more details, see [ACM's Word guide]({WORD_GUIDE_URL})."]),
        ("p", "**How do I make the ZIP file for TAPS?**"),
        ("ul", ["Put your Word or LaTeX files and figures in a folder \"source\" and, if you want, your PDF in a "
                "folder \"pdf\". ZIP these two folders, not the folder that contains them.",
                "Give the ZIP file exactly the name that the TAPS page shows. Keep it under 10 MB if you can.",
                "In file names, use only letters without accents, numbers, \"-\" and \"_\"."]),
        *image("taps-upload"),
        ("p", "**How do I check and approve the result?**"),
        ("p", "Be very thorough, and check all of these in **both** the PDF and the HTML version:"),
        ("ul", ["All links work: web links, and links to figures, tables, sections and references.",
                "The references are complete and correct.",
                "The figures display correctly, and the colours are correct, also in the tables.",
                "All sections of your source are there.",
                "The formatting (italics, bold, colours) and special characters are printed correctly.",
                "The title, names, affiliations and emails are correct."]),
        ("p", "Then:"),
        ("ol", ([] if solo else ["Ask your co-authors to check both versions too."]) + [
                "If the PDF has errors, click \"Reject\", correct the source files that you download from TAPS, and "
                "upload them again. If only the HTML has errors, or you cannot correct an error, use \"Contact "
                "Support\" on the TAPS page.",
                "When everything is correct, download the source files generated by TAPS, if you want to keep them. You "
                "cannot do this after you approve.",
                "Last, click \"Approve\", only when you are completely sure that this exact version can be published. "
                "You cannot undo it."]),
        *image("taps-approval"),
        ("p", "**I cannot fix TAPS errors or am stuck. What can I do?**"),
        ("p", "Action all messages from TAPS about processing errors, and check the TAPS page regularly, because "
              "emails can get lost or delayed. Most errors come from LaTeX packages that TAPS does not accept. If your files are in processing for "
              "more than 24 hours, use \"Contact Support\" on the TAPS page (the TAPS team prefers this to email). "
              f"If the deadline is near, also write to {help_email}."),
    ]


def _email_blocks(paper: Paper, config: ConferenceConfig, items: List[str], *, help_email: str,
                  erights_by: str, taps_by: str, slow_replies_until: Optional[str] = None,
                  register_by: Optional[str] = None, registration_url: Optional[str] = None,
                  screenshots: bool = False) -> List[Block]:
    """The email: an introduction, then one section for each step, with what the authors must do in it, and
    frequent questions after the signature."""
    same_day = erights_by == taps_by
    paper_type = config.paper_type(paper.paper_type)
    solo = len(paper.authors) == 1   # no co-authors to mention
    step = iter(range(1, 10))

    def heading(text):
        return ("h", f"Step {next(step)}. {text}")

    blocks: List[Block] = [
        ("p", f"Dear {paper.contact_author.full_name},"),
        ("p", f"Congratulations again on the acceptance of your {paper.paper_type} #{paper.submission_id}, "
              f"\"{paper.title}\", at {config.label}! Take a moment to "
              "celebrate before the final steps."),
        ("p", "Then please read this whole email, even if you have "
              "published with The ACM Publishing System (TAPS) before: details can change from year to year. "
              f"This year's {config.name} deadlines are:"),
        ("ul", ([f"ACM eRights form and camera-ready version in TAPS: **{erights_by}** (AoE)"] if same_day else [
                    f"ACM eRights form: **{erights_by}** (AoE)",
                    f"Camera-ready version in TAPS: **{taps_by}** (AoE)",
                ])
               + ([f"Registration{'' if solo else ' of at least one author'}: **{register_by}**"]
                  if register_by else [])),
        ("p", f"AoE is 23:59 [Anywhere on Earth]({AOE_URL}) time. Acceptance is conditional on meeting these deadlines."),

        heading("Now: check your author data"),
        ("p", "TAPS will print the author block in your camera-ready paper exactly as submitted in the eRights form, not from your LaTeX or "
              "Word source. We will set up your eRights form with the details below, from your EasyChair "
              "submission. Check the names, affiliations and emails, and correct them in the form where needed. "
              + ("No authors can be added at this point." if solo else
                 "The authors and their order cannot change at this point.")),
        ("authors", paper),
        ("p", ("As the only author, you are the corresponding author: you will receive the emails from ACM and "
               "TAPS. " if solo else
               f"You are the corresponding author of this paper, because {_contact_reason(paper)}. Only the "
               "corresponding author will receive the emails from ACM and TAPS. Tell your co-authors about them. ")
              + "Check your inbox regularly, including the spam or junk folder, for emails from ACM, TAPS and us."),
    ]
    if items:
        blocks += [("p", "**Correct or confirm these points for your paper:**"), ("ol", items)]

    blocks.append(heading("Now: prepare the camera-ready version of your paper"))
    todo = []
    if not paper_type or paper_type.anonymous:
        todo.append("De-anonymise it: add the authors and any funding acknowledgements, replace "
                    "anonymous links with public ones, and remove any blurring from figures. Where you "
                    "want, you can refer to your own work (e.g., \"in our previous research\").")
    todo += [
        "Address the reviewers' comments.",
        f"Ensure you have added [CCS concepts]({CCS_URL}), keywords, and full references with DOIs.",
        f"Add [alternative text]({ACCESSIBILITY_URL}) to all figures and tables, including those in appendices.",
        "Follow the instructions for LaTeX or Word in the frequently asked questions below.",
    ]
    if paper_type and (paper_type.final_version or paper_type.call_url):
        todo.append(" ".join(filter(None, [
            f"Follow all the instructions in the [call for {paper_type.display_heading}]({paper_type.call_url})."
            if paper_type.call_url else "",
            paper_type.final_version,
        ])))
    blocks.append(("ul", todo))

    blocks += [
        heading(f"By {erights_by} (AoE): complete the ACM eRights form"),
        ("p", "ACM Rights Review will email you the form (from rightsreview@acm.org, rightsreview@hq.acm.org or "
              "no-reply@acm.org). The confirmation will contain the ACM copyright block, conference data and DOI to include in your camera-ready paper. "
              "To publish supplementary material in the ACM Digital Library, choose \"yes\" in the form and let us know."),
        ("p", "Tell us **as soon as possible** if something that you cannot edit in the form needs to change, or if you "
              "submit the form with a mistake: we will have to reset it and you will then have to complete it again."),
    ]
    if paper.apc_eligible:
        blocks.append(_OPEN_ACCESS_BLOCK)

    blocks += [
        heading(f"By {taps_by} (AoE): upload the camera-ready version to TAPS"),
        ("p", "After submitting the eRights form, you will get an email from TAPS with instructions to upload your source files (from "
              "tapsadmin@aptaracorp.awsapps.com: add it to your safe senders). Use the ACM template and follow the "
              f"[TAPS workflow]({TAPS_WORKFLOW_URL}) and the [TAPS guide]({TAPS_GUIDE_URL})."),
        ("p", "TAPS will email you the PDF and HTML versions of your paper, or a list of problems. Check them, "
              f"correct any problems and upload again before {taps_by}. Your paper will be in the proceedings only "
              "once TAPS has accepted it."),
    ]
    if register_by:
        blocks += [
            heading(f"By {register_by}: register for {config.label}"),
            ("p", ("You must " if solo else "At least one author of each paper must ")
                  + (f"[register]({registration_url})" if registration_url else "register")
                  + f" by {register_by}"
                  + " and present the paper in person at the conference."),
        ]

    blocks += [
        ("h", "Questions"),
        ("p", f"If you have questions or need help with your camera-ready submission or the ACM forms, write to "
              f"{help_email}."
              + " Many answers are in the frequently asked questions below."
              + (f" Please note that we may be slower to reply over the holidays, before {slow_replies_until}."
                 if slow_replies_until else "")),
        ("p", f"Best regards,\nThe {config.label} proceedings chairs"),
    ]
    return blocks + _faq_blocks(help_email, solo, screenshots)


_NAMED_LINK = re.compile(r"\[([^\[\]]+)\]\((https?://[^\s()]+)\)")


def _plain(text: str) -> str:
    return _NAMED_LINK.sub(r"\1 (\2)", text).replace("**", "")


def _text(blocks: List[Block], author_data: str) -> str:
    """The email as plain text."""
    parts = []
    for kind, content in blocks:
        if kind == "h":
            parts.append(content.upper())
        elif kind == "p":
            parts.append(_plain(content))
        elif kind == "ul":
            parts.append("\n".join(f"- {_plain(item)}" for item in content))
        elif kind == "ol":
            parts.append("\n\n".join(f"{n}. {_plain(item)}" for n, item in enumerate(content, start=1)))
        elif kind == "authors":
            parts.append(author_data)
        elif kind == "img":
            parts.append(f"[Screenshot in the HTML version of this email: {SCREENSHOTS[content][1]}]")
    return "\n\n".join(parts) + "\n"


_LINK = re.compile(_NAMED_LINK.pattern + r"|https?://[^\s<>\"]*[^\s<>\".,;:)]|[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_P = 'style="margin: 0 0 0.8em"'
_CELL = 'style="border-bottom: 1px solid #ddd; padding: 4px 10px 4px 0; text-align: left; vertical-align: top"'


def _inline(text: str) -> str:
    """Escaped HTML, with links and **bold**."""
    def link(match):
        if match.group(1):
            return f'<a href="{match.group(2)}">{match.group(1)}</a>'
        target = match.group(0)
        href = target if target.startswith("http") else f"mailto:{target}"
        return f'<a href="{href}">{target}</a>'
    html = _LINK.sub(link, escape(text))
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html).replace("\n", "<br>\n")


def _authors_table(paper: Paper) -> str:
    rows = []
    for n, author in enumerate(paper.authors, start=1):
        name = escape(author.full_name)
        if author is paper.contact_author:
            name += " <strong>(corresponding author)</strong>"
        cells = [str(n), name] + [escape(value or "") or "<em>none</em>"
                                  for value in (author.printed_affiliation, author.country, author.email)]
        rows.append("<tr>" + "".join(f"<td {_CELL}>{c}</td>" for c in cells) + "</tr>")
    head = "".join(f"<th {_CELL}>{h}</th>" for h in ("", "Name", "Affiliation", "Country", "Email"))
    return (f'<table style="border-collapse: collapse; margin: 0 0 0.8em; font-size: 0.95em">'
            f"<thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>")


def _html(blocks: List[Block]) -> str:
    """The email as an HTML fragment (a <div>), with inline styles, which mail clients keep."""
    parts = []
    for kind, content in blocks:
        if kind == "h":
            parts.append(f'<h3 style="margin: 1.4em 0 0.5em; font-size: 1.1em">{escape(content)}</h3>')
        elif kind == "p":
            parts.append(f"<p {_P}>{_inline(content)}</p>")
        elif kind in ("ul", "ol"):
            items = "".join(f'<li style="margin-bottom: 0.4em">{_inline(item)}</li>' for item in content)
            parts.append(f'<{kind} style="margin: 0 0 0.8em; padding-left: 1.5em">{items}</{kind}>')
        elif kind == "authors":
            parts.append(_authors_table(content))
        elif kind == "img":  # width: Outlook ignores max-width
            parts.append(f'<p {_P}><img src="cid:{content}" alt="{escape(SCREENSHOTS[content][1])}" width="640" '
                         f'style="max-width: 100%; height: auto; border: 1px solid #ddd"></p>')
    return ('<div style="font-family: Calibri, Arial, Helvetica, sans-serif; font-size: 11pt; line-height: 1.4; '
            'color: #222">\n' + "\n".join(parts) + "\n</div>")


def _html_document(email: Dict[str, str]) -> str:
    return (f'<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>{escape(email["subject"])}</title></head>'
            f'<body>\n{email["html"]}\n</body></html>\n')


def author_emails(
    export: ProceedingsExport,
    config: ConferenceConfig,
    help_email: str,
    erights_by: str,
    taps_by: str,
    slow_replies_until: Optional[str] = None,
    register_by: Optional[str] = None,
    registration_url: Optional[str] = None,
    acm_open_members: Optional[AcmOpenMembers] = None,
    screenshots_dir: Union[str, Path, None] = None,
) -> List[Dict[str, Any]]:
    """
    One email for each paper, to its contact author.

    Args:
        export: the loaded export (load_easychair_data, with acm_open_members for the ACM Open notes)
        config: the settings of the conference year
        help_email: the address of the proceedings chairs, for questions
        erights_by: the date by which the contact author must complete the eRights form, e.g. "12 January 2027"
        taps_by: the date by which the camera-ready version must be in TAPS
        slow_replies_until: if given, the email says that the chairs may be slower to reply before this date
            (e.g. "4 January 2027", after the holidays)
        register_by: if given, a last step: at least one author must register by this date (registration_url)
        acm_open_members: the ACM Open members (load_acm_open_members), the same as for the export, to say
            which institution of a corresponding author with several institutions is a member. The ACM Open
            points need an export loaded with them (export.acm_open_checked)
        screenshots_dir: the folder with the files of SCREENSHOTS, to show them in the FAQ (None: no screenshots)

    Returns:
        List of dicts with paper_id, contact_name, contact_email, to, cc (co-authors and proceedings email),
        cc_count, paper_type, title, items
        (what the authors must correct or confirm), apc (whether the email explains the APC), subject, body
        (the whole text), html (the whole email as an HTML <div>) and images ({Content-ID: file} of the
        screenshots in html)
    """
    images = {name: Path(screenshots_dir) / file for name, (file, _) in SCREENSHOTS.items()} if screenshots_dir else {}
    missing = [str(path) for path in images.values() if not path.exists()]
    if missing:
        raise FileNotFoundError(f"No screenshot {', '.join(missing)} (screenshots_dir=None leaves them out)")
    previews = {p["paper_id"]: p["text"] for p in heading_previews(export)}
    emails = []
    for track in export.tracks:
        for paper in track.papers:
            contact = paper.contact_author
            co_authors = [a for a in paper.authors if a is not contact and a.has_email]
            items = _action_items(paper, export, acm_open_members)
            blocks = _email_blocks(paper, config, items, help_email=help_email, erights_by=erights_by,
                                   taps_by=taps_by, slow_replies_until=slow_replies_until, register_by=register_by,
                                   registration_url=registration_url, screenshots=bool(images))
            emails.append({
                "paper_id": str(paper.submission_id),
                "contact_name": contact.full_name,
                "contact_email": contact.email or "",
                "to": _address(contact) if contact.has_email else "",
                "cc": _merge_cc(", ".join(_address(a) for a in co_authors), help_email),
                "cc_count": len(co_authors),
                "paper_type": paper.paper_type,
                "title": paper.title,
                "items": items,
                "apc": paper.apc_eligible,
                "subject": f"{config.label}: author data and next steps for your {paper.paper_type} "
                           f"(paper #{paper.submission_id})",
                "body": _text(blocks, previews[str(paper.submission_id)]),
                "html": _html(blocks),
                "images": images,
            })
    return emails


def _merge_cc(email_cc: Optional[str], cc: Optional[str]) -> str:
    """Combine Cc addresses while removing exact duplicates."""
    addresses = []
    for value in (email_cc, cc):
        if value:
            for address in (part.strip() for part in value.split(",")):
                if address and address.lower() not in {item.lower() for item in addresses}:
                    addresses.append(address)
    return ", ".join(addresses)


def email_message(email: Dict[str, str], sender: Optional[str] = None, reply_to: Optional[str] = None,
                  bcc: Optional[str] = None, cc: Optional[str] = None) -> EmailMessage:
    """The email as a message, in HTML and plain text, to the contact author with the co-authors in Cc."""
    message = EmailMessage()
    if sender:
        message["From"] = sender
    if email["to"]:  # empty if the contact author has no email
        message["To"] = email["to"]
    cc_value = _merge_cc(email.get("cc"), cc)
    if cc_value:
        message["Cc"] = cc_value
    if bcc:
        message["Bcc"] = bcc
    if reply_to:
        message["Reply-To"] = reply_to
    message["Subject"] = email["subject"]
    message.set_content(email["body"])
    message.add_alternative(_html_document(email), subtype="html")
    html_part = message.get_payload()[-1]
    for name, path in email["images"].items():  # inside the email, so mail clients show them without a download
        html_part.add_related(path.read_bytes(), "image", path.suffix.lstrip("."), cid=f"<{name}>",
                              filename=path.name, disposition="inline")
    html_leaf = html_part.get_payload()[0] if html_part.is_multipart() else html_part
    del html_leaf["Content-Transfer-Encoding"]
    html_leaf.set_payload(base64.encodebytes(_html_document(email).encode("utf-8")).decode("ascii"))
    html_leaf["Content-Transfer-Encoding"] = "base64"
    return message


def _draft_name(email: Dict[str, Any]) -> str:
    return f"paper-{email['paper_id']}.eml"


def write_eml_drafts(emails: List[Dict[str, str]], out_dir: Union[str, Path], sender: Optional[str] = None,
                     cc: Optional[str] = None) -> List[Path]:
    """
    One draft email (.eml) per paper, to the contact author with the co-authors
    and optional cc address in Cc. Open a draft in a mail client (Outlook, Thunderbird,
    Apple Mail and others), check it, and send it.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for email in emails:
        message = email_message(email, sender, cc=cc)
        message["X-Unsent"] = "1"  # mail clients open the file as a draft to send, not as a received email
        path = out_dir / _draft_name(email)
        path.write_bytes(bytes(message))
        paths.append(path)
    return paths


def write_email_preview(emails: List[Dict[str, str]], path: Union[str, Path], drafts_dir: Union[str, Path, None] = None,
                        cc: Optional[str] = None) -> Path:
    """
    One HTML page with all the emails, to read and check them in a browser
    before sending: a list of the papers, then each email with its To, Cc,
    subject and text (as the HTML version shows it). If drafts_dir holds the
    .eml drafts (write_eml_drafts), each email links to its draft, which opens
    in the mail client, ready to send. The links are relative to the page, so
    the page and the drafts can move together.
    """
    path = Path(path)
    drafts = Path(drafts_dir) if drafts_dir else None

    def relative(file):
        # Relative to the page, so the folder can be moved or shared with the page and the files in it
        return escape(quote(Path(os.path.relpath(file.resolve(), path.resolve().parent)).as_posix()))

    def draft_link(email):
        if not drafts:
            return ""
        return f' · <a href="{relative(drafts / _draft_name(email))}">open the draft (.eml)</a>'

    def html(email):
        text = email["html"]
        for name, file in email["images"].items():  # a browser cannot show the images inside the drafts
            text = text.replace(f'src="cid:{name}"', f'src="{relative(file)}"')
        return text

    rows = "\n".join(
        f'<tr><td><a href="#paper-{escape(e["paper_id"])}">#{escape(e["paper_id"])}</a></td>'
        f'<td>{escape(e["paper_type"])}</td><td>{escape(e["contact_name"])}</td>'
        f'<td>{"" if e["contact_email"] else "<b>no email</b>"}{escape(e["contact_email"])}</td>'
        f'<td>{e["cc_count"]}</td><td>{len(e["items"])}</td>'
        f'<td>{"yes" if e["apc"] else ""}</td></tr>'
        for e in emails)
    sections = "\n".join(
        f'<section id="paper-{escape(e["paper_id"])}">'
        f'<h2>Paper #{escape(e["paper_id"])}: {escape(e["title"])}</h2>'
        f'<p class="headers"><b>To:</b> {escape(e["to"]) or "<b>(no email)</b>"}<br><b>Cc:</b> '
        f'{escape(_merge_cc(e["cc"], cc)) or "(nobody)"}<br>'
        f'<b>Subject:</b> {escape(e["subject"])}</p>'
        f'<p class="links"><a href="#top">back to the list</a>{draft_link(e)}</p>'
        f'<div class="email">{html(e)}</div>'
        f'<details><summary>Plain text version</summary><pre>{escape(e["body"])}</pre></details></section>'
        for e in emails)
    path.write_text(f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Author emails ({len(emails)})</title>
<style>
body {{ font-family: system-ui, sans-serif; max-width: 60rem; margin: 2rem auto; padding: 0 1rem; color: #222; }}
table {{ border-collapse: collapse; width: 100%; font-size: 0.9rem; }}
th, td {{ border-bottom: 1px solid #ddd; padding: 0.3rem 0.5rem; text-align: left; vertical-align: top; }}
section {{ border-top: 3px solid #888; margin-top: 2.5rem; }}
.headers {{ background: #f4f4f4; padding: 0.6rem; }}
.email {{ border: 1px solid #ccc; padding: 1rem 1.2rem; }}
details {{ margin-top: 0.6rem; }}
pre {{ white-space: pre-wrap; font-family: ui-monospace, Menlo, monospace; font-size: 0.85rem; line-height: 1.4; }}
</style></head><body>
<h1 id="top">Author emails ({len(emails)})</h1>
<p>Check each email before sending it. "Items" counts what the authors must correct or confirm.</p>
<table><thead><tr><th>Paper</th><th>Type</th><th>Contact author</th><th>Email</th><th>Cc</th><th>Items</th>
<th>APC section</th></tr></thead><tbody>
{rows}
</tbody></table>
{sections}
</body></html>
""", encoding="utf-8")
    return path


def _pending(emails: List[Dict[str, str]], log_file: Path):
    """The emails still to send, and the result so far: papers already in the log, and papers without a
    contact email."""
    logged = set()
    if log_file.exists():
        with log_file.open(newline="", encoding="utf-8") as f:
            logged = {row["paper_id"] for row in csv.DictReader(f)}
    result: Dict[str, List[str]] = {"sent": [], "already_sent": [], "no_email": []}
    todo = []
    for email in emails:
        if email["paper_id"] in logged:
            result["already_sent"].append(email["paper_id"])
        elif not email["to"]:
            result["no_email"].append(email["paper_id"])
        else:
            todo.append(email)
    return todo, result


@contextmanager
def _sent_log(log_file: Path):
    """A function that adds a sent email to the log (a CSV file), at once, so a stopped run loses nothing."""
    new = not log_file.exists()
    with log_file.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if new:
            writer.writerow(["paper_id", "sent_at", "to", "cc", "message_id"])

        def log(email: Dict[str, str], message_id: str = "") -> None:
            writer.writerow([email["paper_id"], datetime.now(timezone.utc).isoformat(timespec="seconds"),
                             email["to"], email["cc"], message_id])
            f.flush()
        yield log


def send_author_emails(
    emails: List[Dict[str, str]],
    sender: str,
    smtp_host: str,
    smtp_port: int = 587,
    username: Optional[str] = None,
    password: Optional[str] = None,
    log_file: Union[str, Path] = "sent-author-emails.csv",
    reply_to: Optional[str] = None,
    bcc: Optional[str] = None,
    dry_run: bool = True,
    delay: float = 2.0,
) -> Dict[str, List[str]]:
    """
    Send each email from `sender`, to the contact author with the co-authors in Cc.

    Nothing is sent unless dry_run is False. The SMTP server must accept mail
    from `sender` for the account `username`: port 465 uses TLS from the start,
    any other port must offer STARTTLS (the password never goes in clear text).
    Each sent email is added to log_file (paper ID, time, recipients, Message-ID),
    and papers already in the log are not sent again, so a stopped run can be
    started again. A paper whose contact author has no email is not sent.

    Returns:
        {"sent": [...], "already_sent": [...], "no_email": [...]} with paper IDs
        (in a dry run, "sent" lists the papers that would be sent)
    """
    import smtplib
    import ssl
    import time
    from email.utils import make_msgid

    log_file = Path(log_file)
    todo, result = _pending(emails, log_file)

    if dry_run:
        for email in todo:
            print(f"Would send paper #{email['paper_id']} from {sender} to {email['to']}"
                  + (f", cc {email['cc']}" if email["cc"] else ""))
        result["sent"] = [e["paper_id"] for e in todo]
        return result
    if not todo:
        return result

    context = ssl.create_default_context()
    if smtp_port == 465:
        server = smtplib.SMTP_SSL(smtp_host, smtp_port, context=context)
    else:
        server = smtplib.SMTP(smtp_host, smtp_port)
        server.ehlo()
        if not server.has_extn("starttls"):
            server.quit()
            raise RuntimeError(f"{smtp_host}:{smtp_port} does not offer STARTTLS; not sending the password in clear")
        server.starttls(context=context)
        server.ehlo()
    with server, _sent_log(log_file) as log:
        if username:
            server.login(username, password or "")
        for n, email in enumerate(todo):
            if n:
                time.sleep(delay)  # mail servers limit how fast one account sends
            message = email_message(email, sender, reply_to, bcc)
            message["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[-1].strip(">"))
            server.send_message(message)
            log(email, message["Message-ID"])
            result["sent"].append(email["paper_id"])
    return result
