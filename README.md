# ACM TAPS Proceedings Toolkit

This toolkit is for the **Proceedings Chair** of **CHIIR 2027**. It moves the data for accepted papers from EasyChair to ACM eRights and TAPS. It also makes the table of contents and the front matter.

**Start with [`proceedings.ipynb`](proceedings.ipynb).** This notebook is the procedure. Do its steps in sequence during the proceedings period. Each step contains its instructions. The settings of each conference year are in a JSON file in the `config` folder, for example `config/chiir2027.json`. The notebook and the command line use the same file. For a new year, copy the file of the previous year and change it. Then set `CONFIG_FILE` in step 2 of the notebook to the new file.

| Step in the notebook | Result |
|---|---|
| 1–3 Load and examine the EasyChair export | A count of the decisions, a count of papers for each paper type, and a list of problems to correct |
| 4 Send each contact author an email about their paper | A draft email (.eml) for each paper, to the contact author with the co-authors in Cc, to open and send from any mail client, and an HTML page to check all the emails: the heading data, what to correct or confirm, and (for full and short papers) open access and APCs |
| 5 Make the eRights upload | eRights CSV files with 35 columns, ACM XML, the results of the cross-checks, and a list of accepted papers (`.docx`) |
| 6 Send one paper again | CSV and XML for one paper, after ACM removes that paper from TAPS and eRights |
| 7 Table of contents | A table of contents with page numbers, from the TAPS file `ExportMetadata.xlsx` |
| 8 Front matter | Committee lists (`.docx`) and the front-matter template |

## Installation

You must have Python 3.10 or a later version.

1. Make a virtual environment:

   ```bash
   python -m venv .venv
   ```

2. Install the dependencies:

   ```bash
   .venv/bin/pip install -r requirements.txt
   ```

**WARNING:** Do not put EasyChair or TAPS exports in the repository. These files contain the names and emails of authors. Keep them in a different folder. The default folder in the notebook is `~/CHIIR2027-proceedings`.

The notebook outputs also contain author data. Thus, the first cell of the notebook installs the `nbstripout` Git filter in the repository, if it is not installed. This filter removes the notebook outputs before each commit. If you edit the notebook without running it, install the filter yourself:

```bash
.venv/bin/nbstripout --install
```

The `.gitignore` file also ignores spreadsheet, CSV, XML and Word files.

To try the toolkit with invented data, do these steps:

1. Make the invented data:

   ```bash
   .venv/bin/python tests/make_fixtures.py ~/CHIIR2027-demo
   ```

2. In step 1 of the notebook, set `DATA_DIR = Path.home() / "CHIIR2027-demo"` and `EASYCHAIR_EXPORT = DATA_DIR / "export.xlsx"`.

## Lessons from the previous CHIIR chairs

The toolkit includes these lessons:

- **TAPS uses the eRights data for the paper heading.** TAPS does not use the affiliations, emails or addresses in the camera-ready source. If an author writes too much in a field, the heading is not correct. To correct the heading, ACM must remove the paper from TAPS and remove its eRights form. Thus, the toolkit does these tasks:
  - It finds affiliations that contain too much detail (`affiliation_too_detailed`).
  - It makes a heading preview. Send this preview to the authors before the eRights upload.
  - It gives a procedure to send one paper again. Use it for the one or two papers that still have problems.
- **There is only one contact author.** Authors often mark more than one author as corresponding. Previously, ACM sent emails to the last marked author. This author was usually a senior author who did not reply. Now the toolkit selects one of the marked authors: usually the one who submitted the paper, or one at an ACM Open institution (see "Contact author"). The toolkit shows all papers that have more than one marked author.
- **Authors do not always read the instructions.** Be prepared to send the email of step 4 more than once.

## Command line

The scripts are in the `scripts` folder. Run them from the root folder of the repository, with `python -m`. Each script shows its options with `--help`.

The command line uses the same settings file as the notebook. The last cell of the notebook shows the command for your data. Use this command to do the export again without Jupyter. For example:

```bash
.venv/bin/python -m scripts.easychair_to_acm --config config/chiir2027.json --input ~/CHIIR2027-proceedings/export.xlsx --format csv --event_id 1234567 --submission_date 15-OCT-2026 --approval_date 01-DEC-2026 --output ~/CHIIR2027-proceedings/output/
```

These are the other formats:

- `--format xml --proceeding_id 2027-CHIIR` for ACM XML
- `--format preview` for the heading preview
- `--format txt` or `--format md` for a simple list of papers

The `--output` path must be outside the repository. Use `--paper_id N` to export only paper N. To process an export of an earlier year, use the settings file of that year, for example `--config config/chiir2026.json`. The command compares each export with the EasyChair data. If it finds an error, the exit status is 1.

| Script | Function |
|---|---|
| `easychair_to_acm` | Converts the EasyChair export to eRights CSV, ACM XML, a heading preview or a list |
| `check_acm_xml` | Analyzes ACM XML: contact authors, similar affiliations, authors with more than one identity, statistics (`--interactive`, `--output`) |
| `taps_to_toc` | Converts the TAPS file `ExportMetadata.xlsx` to a table of contents (`.txt` and `.csv`) |
| `scan_committee` | Merges and cleans the committee spreadsheets (`--layout` for the files of the year, `--mappings config/affiliations_mapping.json`) |
| `committee_to_docx` | Converts committee sheets to a `.docx` file for the front matter (`--section "SHEET=Heading:"`) |
| `papers_to_docx` | Converts ACM XML to a `.docx` list of accepted papers for the website |

## Repository layout

```
proceedings.ipynb             procedure (start here)
config/                       settings of each conference year, the optional affiliation map,
                              and README.md for both formats
scripts/                      command-line scripts (see the table above)
toolkit/                      library
  easychair/                    read the EasyChair export, the yearly rules, the loader, committee files
  acm_erights/                  eRights CSV and XML, cross-checks, analysis of eRights XML files
  frontmatter/                  table of contents, Word lists of papers and of the committee
  model.py                      Pydantic models: Author, Paper, Track, ProceedingsExport
  affiliations.py               affiliation cleaning, checks and the affiliation map
  previews.py                   heading previews, paper lists, summary
  author_emails.py              emails to the contact authors (step 4 of the notebook)
templates/                    CHIIR 2026 front matter, for use as a starting point
tests/                        pytest tests, in the same folders as toolkit/; make_fixtures.py makes invented EasyChair and TAPS data
```

To run the tests, use `.venv/bin/python -m pytest`. The file `pytest.ini` sets the test folder and the import path.

## How it works

This section is for maintainers. For the procedure of each year, use the notebook.

```
EasyChair export ──► toolkit.easychair ──► ProceedingsExport ──► toolkit.acm_erights ──► eRights CSV / ACM XML
 (xlsx or CSV files)  (read, rules, load)    (toolkit.model)    └► toolkit.previews ──► heading preview, lists
```

After each export, `toolkit.acm_erights.crosscheck` compares the files with the EasyChair export.

### Read the EasyChair data

The function `read_easychair()` reads one of these two inputs:

- The Excel workbook, with the sheets `Submissions`, `Authors` and `Submission files`
- The CSV files of the same three tables, in this sequence: `submission.csv`, `author.csv` and `submission_file.csv`. The file names can be different.

In EasyChair, tick the three tables at **Conference → Conference data download**. Without the table `Submission files`, the function still reads the data, but the submitters are unknown. The contact author can then be a different person (see "Contact author"), and the loader records the warning `submitters_unknown`.

The function changes known column names to one set of names. For example, `Organization` in the CSV file becomes `Affiliation`, and `Corresponding author` becomes `Corresponding?`.

The function reads CSV files with the UTF-8 encoding. If this encoding does not work, it uses the `mac_roman` encoding. Some EasyChair downloads use `mac_roman`.

These values mark a corresponding author: `✔`, `yes`, `y`, `true`, `1` and `x`.

### Accepted papers and paper types

EasyChair keeps deleted submissions in the export, with a tick in the `Deleted` column. The loader and the cross-check remove these submissions first (`drop_deleted()`). The loader records how many it removed as the notice `deleted_submissions_skipped`.

A submission is accepted if its `Decision` agrees with one of the `accepted_decisions`. The comparison ignores upper case and lower case.

The paper type comes from the first `CategoryRule` that agrees with the submission. A rule compares the column exactly (`equals`), or finds text in it (`contains`, `contains_all`). For the format, see [config/README.md](config/README.md).

`paper_type_overrides` gives the paper type of individual submissions, by submission number. The loader uses an override before the rules. Use the overrides when EasyChair has no field that shows the paper type. For example, the CHIIR 2027 tracks "Workshops & Tutorials" and "Demo, Design & Resource" each contain more than one paper type, so no rule applies to them.

Each conference year has its own settings file in the `config` folder, for example `config/chiir2027.json`. The notebook (step 2) and `scripts/easychair_to_acm.py --config` read the same file.

If an accepted paper agrees with no rule, the loader records the error `uncategorised`. That paper is not in the output files.

The loader puts the papers into groups by paper type. The sequence of the groups is the sequence of `paper_types`.

The event tracking number is the prefix of the paper type, followed by the EasyChair submission number. An example is `fp42`. This number does not change when you export the data again.

### Author sequence

The author rows in EasyChair are not always in the correct sequence. Thus, the loader uses the `Authors` column of the submission, for example `"A, B and C"`. It finds each author row by the full name. If the full name does not agree, it tries a partial name.

If the loader cannot find an author in the `Authors` column, it puts that author last. It also records the warning `author_order_mismatch`.

If there is no `Authors` column, the loader uses the sequence of the rows. It records a notice about this.

### Contact author

Each paper has one contact author. The loader selects the contact author in this sequence:

0. The author who submitted the paper (uploaded its first version), if that author has an email and the corresponding mark, or if no author with the mark has an email. For the paper types that pay an APC (ACM article types `full paper` and `short paper`), if the submitter is not at an ACM Open institution, the first author with the corresponding mark who has an email and is at one, if any: the loader then records the warning `submitter_not_acm_open`. This information is in the table `Submission files`. If it selects a submitter without the corresponding mark, the loader records the warning `submitter_not_corresponding`.
1. The **first** author with the corresponding mark who has an email and is at an ACM Open institution. If no such author is at an ACM Open institution, the first author with the corresponding mark who has an email.
2. If there is no such author, the first author who has an email. The loader records the warning `contact_author_priority_2`.
3. If no author has an email, the first author. The loader records the error `contact_author_priority_3`.

If more than one author has the corresponding mark, the loader records the warning `multiple_corresponding`. This warning gives the name of the author who will receive the ACM emails, and the ACM Open member of that author. The ACM Open warnings (`contact_not_acm_open`) show a paper whose contact author is not at an ACM Open institution, but a co-author is.

#### ACM Open

ACM Open institutions pay for the open access publishing of their authors. If no author of a paper is at an ACM Open institution, the authors may have to pay an article processing charge (APC). Only full papers and short papers (ACM article types `full paper` and `short paper`) are [APC-eligible](https://libraries.acm.org/acmopen/article-types); demonstrations, extended abstracts, tutorials, work in progress and the other types are published without a charge. The list is `APC_ARTICLE_TYPES` in `toolkit/acm_open.py`. The loader records the ACM Open warnings only for these types, and only their author emails explain APCs. The ACM document on the CSV fields says that if a co-author is at an ACM Open institution, ACM needs the institutional email of that co-author.

The loader compares the affiliation of each author with the member list in `config/acm_open_members.json`. Then it records these warnings:

- `contact_not_acm_open`: the contact author is not at an ACM Open institution, but a co-author is. The warning gives the names of these co-authors.
- `no_acm_open_author`: no author of the paper is at an ACM Open institution.
- `contact_personal_email`: the contact author is at an ACM Open institution, but with a personal email (such as Gmail). ACM needs the institutional email to waive the APC.

The file is a copy of ACM's [list of members](https://libraries.acm.org/acmopen/open-participants), grouped by country (checked 18 December 2026). An affiliation agrees with a member in one of three ways:

- **The name.** The loader splits the affiliation at commas. A part agrees if it starts with the name on ACM's list. The comparison ignores upper and lower case, accents, punctuation, and "the" and "at", and "Universität", "Universiteit", "Universidad" and so on are the same as "University". Short forms of the names also agree, for example "University of Kassel" for "Universitaetsbibliothek Kassel", "Adobe" for "Adobe Inc." and "KAIST" for "Korea Advanced Institute of Science and Technology (KAIST)". A part does not agree if the name continues with "of", "for", "de" and so on: "Victoria University of Wellington" is not "Victoria University".
- **An alias.** Some members have a different name on ACM's list, for example "TU Delft Library" for "Delft University of Technology". The file gives a regular expression for each of these members in `aliases`. The expression can be anywhere in the affiliation, and the comparison ignores upper and lower case. Use `\b` around short names, for example `\bsap\b`, so that `SAP` does not agree with `Sapienza`. Do not use a city name alone, for example `\bdelft\b`: it agrees with every organisation in that city. Names that are too general to compare, for example "National University", are in `no_name_match` and agree only through an alias.
- **The country.** For some countries, ACM lists all academic institutions, for example "Kenya - All academic institutions". The entry covers only the place it names, so "Niue - All academic institutions", which ACM lists under New Zealand, does not cover New Zealand. India's "One Nation One Subscription" covers only institutions that the government funds, so it is not treated as covering the whole country. An author in such a country agrees if the affiliation contains "university", "college", "institute", "school" or "academy".

With the 2027 data, 102 of the 149 different affiliations agree with a member. Most of the others are not on ACM's list. But ACM's page shows only 1,966 of the 3,053 members that it counts, so a warning can still be incorrect. Look for the institution on ACM's list. If it is there under another name, add an alias.

To update the copy, save ACM's page from a browser ("Save Page As", HTML only), because ACM's site refuses scripts. Then run this command. It keeps the aliases.

```bash
.venv/bin/python -m scripts.update_acm_open_members ~/Downloads/participant-list.html
```

The notebook always uses the member list. The command line uses it unless you give `--acm_open_members ''`.

**NOTE:** The CHIIR 2026 converter kept all corresponding marks. Thus, ACM sent its emails to the last marked author.

### Missing fields for authors with more than one paper

The loader identifies one person by the first name, the last name and the email. If a field is empty in one paper, the loader copies the value from a different paper of the same person. This applies to these fields: email, country, affiliation and web page.

The loader **never** replaces a value that is not empty. An author can have a different affiliation on each paper.

### Affiliation checks

TAPS writes the eRights affiliation in the paper heading. eRights has a field for the department and a field for the institution. The function `split_affiliation()` separates an affiliation that has two parts with a comma between them, where one part is clearly a department ("Department of", "School of", "Faculty of", "Institute of" or "... Department") and the other part is a university, a college, a company or a research organization. For example, the export writes "School of Computing Science, University of Glasgow" as the department "School of Computing Science" and the institution "University of Glasgow". The sequence of the two parts is not important. The export writes all other affiliations in the institution field, without change.

The function `affiliation_detail_problems()` finds affiliations that can give a bad heading. For each problem, the loader records the warning `affiliation_too_detailed`. These are the problems:

- The affiliation has three or more parts with commas between them.
- The affiliation has an organization and a school, institute, center, lab or group that can be independent, for example "Alan Turing Institute". `split_affiliation()` does not separate them.
- The affiliation contains words from a postal address, or a postcode.
- The affiliation ends with the country of the author.
- The affiliation contains `;`, `/` or `&`. These characters can show two or more institutions in one field.
- The affiliation contains an email or a URL.
- The affiliation has more than 100 characters.

The file `affiliations_mapping.json` can replace full affiliation strings with a standard name. This function is optional. For its rules, see [config/README.md](config/README.md). The loader records each replacement as the notice `affiliation_canonicalised`.

**NOTE:** The mapping file joins two institutions with ` & `. The affiliation check gives a warning for these affiliations. This is intentional, because TAPS prints the full string.

### Severity levels

| Severity | Meaning | Examples |
|---|---|---|
| error | You must correct it. The export ends with exit status 1. | `no_accepted_papers`, `uncategorised`, `no_authors`, `contact_author_priority_3`, `duplicate_author_email` |
| warning | Examine it. | `submitters_unknown`, `affiliation_too_detailed`, `multiple_corresponding`, `submitter_not_corresponding`, `submitter_not_acm_open`, `invalid_email`, `name_consistency`, `missing_approval_date`, `name_not_mixed_case`, `contact_not_acm_open`, `no_acm_open_author`, `contact_personal_email` |
| info | It is usually correct. | The same name with different emails, `affiliation_canonicalised` |

If an email is not valid, the loader does not remove the author. It removes the email and records the warning `invalid_email`.

### Outputs

- **eRights CSV:** This file has the 35 fields of the ACM document [Article Types for ACM Sponsored and ICPS Conference Proceedings](https://libraries.acm.org/binaries/content/assets/publications/taps/conferencepapertypes-csvfields-current.pdf) (version of 11 December 2026). It has no header row, the same as in 2026. There is one file for each paper type and one file, `All-Papers`, for all papers. The file obeys these rules of the ACM document:
  - `paper_type` contains the ACM article type, for example `full paper`. The section title contains the `heading` of the paper type in the config, for example `Design Papers`. The ACM Digital Library shows the papers under these section titles.
  - The contact-author column contains `yes` or `no`.
  - The dates use the format `MM/DD/YYYY`.
  - A person with one name has that name in `last_name` and an empty `first_name`.
  - Each character that is not ASCII is a decimal HTML code, for example `&#287;` for `ğ`. ACM recommends this, because it does not convert all characters correctly.
- **ACM XML:** This is the Sheridan `erights_record` format. The institution is in `<affiliations><affiliation><institution>`. `<paper_type>` contains the ACM article type, and `<section>` contains the `heading` of the paper type in the config. The XML keeps `Y` or `N` and the date format `DD-MON-YYYY`.

#### ACM article types

ACM accepts only the article types of its list, for example `full paper`, `short paper`, `demonstration`, `extended abstract` and `tutorial`. Each paper type in the config has an `acm_type` (see [config/README.md](config/README.md)). The config does not load if an `acm_type` is not in the list. The list is `ACM_ARTICLE_TYPES` in `toolkit/easychair/rules.py`. If ACM changes its document, change this list.

#### Fields that EasyChair cannot supply

The ACM document gives two more fields as required. The export cannot fill them, because the EasyChair export does not contain them:

- `city`: the city of the affiliation.
- `orcid`: the ORCID of the author.

Ask ACM if the upload can have these fields empty. In 2026 the upload did not have them.
- **Heading preview:** There is one block for each paper. Each block shows the affiliation and email of each author, as the upload will show them. It also shows the contact author.

### Cross-checks

After each export, the function `check_xml_against_source()` (for the CSV files, `check_csv_against_source()`) reads the EasyChair export again. It makes sure of these conditions:

- The output contains all the accepted papers that have a paper type, and no other papers.
- The author sequence agrees with `Submissions.Authors`.
- The departments, institutions and countries agree with the author rows.
- Each paper has one contact author.

The function `check_erights_csv()` makes sure that each row has 35 columns, that `paper_type` is an ACM article type, that each author has a last name, that each paper has one `yes`, and that the authors of a paper do not have the same email.

The script `scripts/check_acm_xml.py` does more analysis. It finds similar affiliation names and authors with more than one identity. It also calculates statistics. For its rules, see the docstrings of `toolkit/acm_erights/xml_checks.py` and `xml_statistics.py`.

## Troubleshooting

| Problem | Cause and remedy |
|---|---|
| The notebook finds no accepted papers. | The decision labels are not the same as `ACCEPTED_DECISIONS` in step 2. Compare them with the decision count that the notebook shows. |
| The notebook shows the error `uncategorised`. | No category rule agrees with the track or form field of the paper. Add or change a `CategoryRule` in step 2. |
| The script shows `UnicodeDecodeError`. | The CSV file has an unusual encoding. Save the CSV file again with the UTF-8 encoding. |
| The table of contents step shows `Missing required columns`. | TAPS changed the column names. Compare the Excel column names with the names in `toolkit/frontmatter/toc.py`. |
| The page numbers in the table of contents are not correct. | Examine `ORDER ID` and `PDFPAGES` in TAPS. Then export the file from TAPS again. |

## Acknowledgements

This toolkit uses the code of two earlier projects:

- [**acm-proceedings**](https://github.com/MarwahAlaofi/acm-proceedings) by Oleg Zendel and Marwah Khaled Hasan Alaofi (SIGIR proceedings, MIT License, see `LICENSE-MIT-sigir`). The EasyChair loader with validation, the ACM XML exporter, the ACM XML report (`check_acm_xml`), the committee scanner and the Word exports come from this project.
- [**ACM-TAPS-Proceedings-Toolkit**](https://github.com/NeuraSearch/ACM-TAPS-Proceedings-Toolkit) by Niall McGuire and Yashar Moshfeghi (CHIIR 2026 proceedings). The eRights CSV format, the CHIIR category rules, the table of contents (`taps_to_toc`), the front-matter template and the procedure come from this project.

We also thank Maria Gäde. Her scripts for earlier CHIIR proceedings (EasyChair XML to ACM eRights) helped this work. This toolkit does not include code from these scripts.

The `NOTICE` file shows which files come from which project.

The CHIIR Proceedings Chair maintains this toolkit. If you have questions about the ACM systems (eRights, TAPS, front matter), speak to your ACM proceedings coordinator.
