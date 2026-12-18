"""
ACM eRights
===========

The files for the ACM eRights upload, and the analysis of eRights XML files.

Upload files:

- csv_export.py: the eRights CSV (35 columns, no header row), one file for
  each paper type and one for all papers, and check_erights_csv()
- xml_export.py: the Sheridan 'erights_record' XML
- crosscheck.py: compares the XML with the EasyChair export after each export

Analysis of an eRights XML file (command line: scripts/check_acm_xml.py):

- xml_checks.py: author identity, field completion, checks of names and
  emails, similar affiliations, and the functions that print the results
- xml_statistics.py: generate_statistics, print_statistics,
  normalize_country_name, calculate_author_score
- xml_aggregation.py: merge_statistics and merge_quality_stats combine the
  results of more than one file
- xml_report.py: the full report of one or more files

Summary of the analysis rules (the details are in the docstrings of
xml_checks.py and xml_statistics.py):

- Field completion: if an author has more than one paper, the empty fields
  are filled from the other papers. A value that is not empty is never
  replaced.
- Author identity: the same email (upper case and lower case ignored)
  identifies one person. The same full name also identifies one person if
  one or more of the records has no email. The same name with two different
  emails identifies two persons.
- Similar affiliations: three steps: known aliases, then email domains, then
  string similarity.
- Countries: pycountry changes country codes and abbreviations to full names.
- Statistics: the identities of each author are merged before the count.
  Thus, each person counts one time.

Use from Python:

    import xml.etree.ElementTree as ET
    from toolkit.acm_erights.xml_aggregation import merge_statistics
    from toolkit.acm_erights.xml_checks import (
        check_email_name_consistency, check_name_capitalization, complete_author_fields,
        find_similar_affiliations,
    )
    from toolkit.acm_erights.xml_statistics import generate_statistics, print_statistics

    tree = ET.parse("chiir2027.xml")
    root = tree.getroot()

    name_issues = check_name_capitalization(root)       # [{"paper_id", "author_name", "field", "issue", ...}]
    email_issues = check_email_name_consistency(root)   # emails used with different names
    groups = find_similar_affiliations(root)            # [{"affiliations": [...], "match_type": ...}]

    stats = generate_statistics(root)
    print_statistics(stats, root=root)                  # root adds the merged affiliation counts

    # Combine the statistics of more than one file
    combined = merge_statistics([generate_statistics(ET.parse(f).getroot())
                                 for f in ["full.xml", "short.xml"]])

    # Fill empty fields, then write a new file
    counts = complete_author_fields(root)  # affiliations_added, countries_added, departments_added
    tree.write("completed.xml", encoding="utf-8", xml_declaration=True)
"""
