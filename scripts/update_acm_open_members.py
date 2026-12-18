"""
Update the ACM Open member list
===============================

Rebuilds config/acm_open_members.json from ACM's participant list
(https://libraries.acm.org/acmopen/open-participants). ACM's site refuses
scripts, so save the page from a browser first ("Save Page As", HTML only).
The aliases and no_name_match entries of the current file are kept; the
script warns about any whose name is no longer on the list.

Usage:
    python -m scripts.update_acm_open_members ~/Downloads/participant-list.html
    python -m scripts.update_acm_open_members page.html --output config/acm_open_members.json
"""

import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

from toolkit.acm_open import ACM_OPEN_LIST_URL, AcmOpenMembers, participants_from_html

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = REPO_ROOT / "config" / "acm_open_members.json"


def members_file(participants: Dict[str, List[str]], total: Optional[int], previous: dict,
                 checked: str) -> dict:
    """The content of the member file, keeping the aliases and no_name_match of the previous one."""
    listed = {n for names in participants.values() for n in names}
    old_aliases, old_skip = previous.get("aliases") or {}, previous.get("no_name_match") or []
    aliases = {n: p for n, p in old_aliases.items() if n in listed}
    no_name_match = [n for n in old_skip if n in listed]
    for name in sorted((set(old_aliases) | set(old_skip)) - listed):
        print(f"Warning: '{name}' is no longer on ACM's list; its alias or no_name_match entry was dropped",
              file=sys.stderr)
    data = {
        "source": ACM_OPEN_LIST_URL,
        "checked": checked,
        "listed_on_acm_site": total,
        "aliases": aliases,
        "no_name_match": no_name_match,
        "participants": participants,
    }
    AcmOpenMembers(participants, aliases, no_name_match)  # raises if an alias is not a valid expression
    return data


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("html", help="ACM's participant page, saved from a browser")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="member file to write (default: %(default)s)")
    parser.add_argument("--checked", default=datetime.date.today().isoformat(),
                        help="date the page was saved, YYYY-MM-DD (default: today)")
    args = parser.parse_args(argv)

    participants, total = participants_from_html(Path(args.html).read_text(encoding="utf-8"))
    if not participants:
        print("No participants found. Is this ACM's participant page, saved as HTML?", file=sys.stderr)
        return 1
    output = Path(args.output)
    previous = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {}
    data = members_file(participants, total, previous, args.checked)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {sum(map(len, participants.values()))} names in {len(participants)} countries "
          f"(ACM counts {total or '?'}) to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
