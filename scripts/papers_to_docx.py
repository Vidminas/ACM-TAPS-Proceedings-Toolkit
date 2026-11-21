"""
Make the Word list of accepted papers
=====================================

Reads one or more ACM XML files and writes the titles and authors of the
papers as a Word document, for example for the conference website. The
headings, codes and sequence of the paper types come from the settings of
the year.

Run the command from the root folder of the repository:

    python -m scripts.papers_to_docx --config config/chiir2027.json --input_xml out.xml --output_docx papers.docx
"""

import argparse

from toolkit.easychair.rules import ConferenceConfig
from toolkit.frontmatter.papers import create_word_doc, extract_papers_from_xml


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", help="Settings of the year (headings, codes, sequence of paper types)")
    parser.add_argument("--input_xml", nargs="+", required=True, help="ACM XML file(s)")
    parser.add_argument("--output_docx", default="papers_list.docx", help="Word file to write")
    args = parser.parse_args(argv)

    papers = [paper for xml_file in args.input_xml for paper in extract_papers_from_xml(xml_file)]
    config = ConferenceConfig.from_json(args.config) if args.config else None
    create_word_doc(papers, args.output_docx, config)


if __name__ == "__main__":
    main()
