"""
ACM Open members
================

ACM Open institutions pay for the open access publishing of their authors. If
no author of a paper is at an ACM Open institution, the authors may have to pay
an article processing charge (APC). The loader marks each author whose
affiliation matches a member. For the paper types that pay an APC
(APC_ARTICLE_TYPES), it prefers such an author among those marked corresponding
(see Paper.validate_corresponding_author), and records a warning if the contact
author is not at a member institution.

The members are in config/acm_open_members.json, a copy of ACM's participant
list (https://libraries.acm.org/acmopen/open-participants):

    {"participants": {"<country>": ["<name on ACM's list>", ...]},
     "aliases": {"<name on ACM's list>": "<regular expression>"},
     "no_name_match": ["<name on ACM's list>", ...]}

An affiliation matches a member in one of three ways:

1. Its name. The affiliation is split at commas, and each part is compared
   with the names on the list, ignoring case, accents, punctuation and the
   words "the" and "at". A part matches if it starts with the name, unless the
   name continues with "of", "for", "de" and the like. "University of
   Washington, Seattle" matches "University of Washington", but "Victoria
   University of Wellington" does not match "Victoria University". The
   matcher also tries short forms of a name: without "Library" at the end,
   without "Inc", "Ltd", "GmbH" and the like, the acronym in brackets, and
   "University of X" for "X University" and the reverse. Names in
   no_name_match are too general to compare (for example "National
   University") and match only through an alias.
2. An alias: a regular expression, matched anywhere in the affiliation and
   ignoring case, for a member whose usual name differs from its name on the
   list (for example "Delft University of Technology" for "TU Delft Library").
3. The country. Some countries are members as a whole ("Kenya - All academic
   institutions"). An author in such a country matches if the affiliation looks
   academic (a university, college, institute, school or academy).

ACM's page lists only some members (1,966 names of the 3,053 it counts in
December 2026), so a paper can be open access even if no author matches. Add an
alias when you find a member that the matcher misses.

To update the copy, save ACM's page from a browser ("Save Page As", HTML only)
and run:
    python -m scripts.update_acm_open_members saved_page.html

Usage:
    from toolkit.acm_open import load_acm_open_members

    members = load_acm_open_members("config/acm_open_members.json")
    members.match("University of Waterloo")        # 'University of Waterloo'
    export = load_easychair_data(source, config, acm_open_members=members)
"""

import json
import re
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple, Union

ACM_OPEN_LIST_URL = "https://libraries.acm.org/acmopen/open-participants"

# The ACM article types that need an ACM Open contact author, an APC waiver or an article processing
# charge (APC): "research article" (full paper) and short paper ("Article Types Eligible for Open Access
# Publishing Under ACM OPEN", https://libraries.acm.org/acmopen/article-types, checked 18 December 2026).
# The third APC-eligible type, survey article, is not a conference article type. Demonstrations, extended
# abstracts, tutorials, posters, work-in-progress papers and the other types are not APC-eligible.
APC_ARTICLE_TYPES = ("full paper", "short paper")

# Email domains that are not an institution's. ACM Open needs the institutional email of the contact author.
PERSONAL_EMAIL = re.compile(
    r"@(?:(?:gmail|googlemail|outlook|hotmail|live|msn|yahoo|ymail|icloud|me|mac|aol|proton|protonmail|pm|gmx|"
    r"yandex|qq|163|126|foxmail|naver|hanmail)\.(?:com|net|me|[a-z]{2}|co\.[a-z]{2}|com\.[a-z]{2})"
    r"|web\.de|mail\.ru)$", re.IGNORECASE)


@dataclass(frozen=True)
class AcmOpenStatus:
    """
    The ACM Open situation of a paper, from the ACM Open members of its authors
    (Author.acm_open_member). kind is one of:

    - "member": the contact author is at an ACM Open institution, with an
      institutional email: ACM will waive the APC
    - "personal_email": the contact author is at an ACM Open institution, but
      with a personal email (PERSONAL_EMAIL), which ACM cannot match to it
    - "co_author": the contact author is not at an ACM Open institution, but
      the co-authors in members are
    - "none": no author is at an ACM Open institution
    """
    kind: str
    members: Tuple = ()

    def members_are(self) -> str:
        """'A (X) is', 'A (X) and B (Y) are' or 'A (X), B (Y) and C (Z) are'."""
        names = [f"{a.full_name} ({a.acm_open_member})" for a in self.members]
        if len(names) == 1:
            return f"{names[0]} is"
        return f"{', '.join(names[:-1])} and {names[-1]} are"


def acm_open_status(paper) -> AcmOpenStatus:
    """The AcmOpenStatus of a Paper. The emails and the loader's warnings both use it."""
    contact = paper.contact_author
    if contact.acm_open_member:
        personal = contact.has_email and PERSONAL_EMAIL.search(contact.email)
        return AcmOpenStatus("personal_email" if personal else "member")
    members = tuple(a for a in paper.authors if a.acm_open_member)
    return AcmOpenStatus("co_author", members) if members else AcmOpenStatus("none")


# "University" in other languages, after the replacements in normalise().
_UNIVERSITY = {w: "university" for w in ("universitat", "universite", "universita", "universiteit", "universitet",
                                         "universidad", "universidade", "uniwersytet", "universiti")}
# Words dropped before comparing names.
_DROPPED = {"the", "at"}
# Words that continue a name: "Victoria University" + "of Wellington" is another institution.
_CONNECTORS = {"of", "for", "in", "de", "do", "da", "di", "del", "della", "des", "der", "du",
               "la", "le", "zu", "fur", "en", "van", "von"}
# Words that do not tell institutions apart, after normalise(). A short form made only of these is not used.
_GENERIC = {
    "university", "universities", "college", "institute", "institut", "instituto",
    "school", "academy", "technology", "technological", "technical", "science", "sciences",
    "applied", "research", "national", "state", "international", "library", "libraries",
    "division", "center", "centre", "laboratory", "laboratories", "group", "open", "european",
    "federal", "polytechnic", "education", "online", "main", "campus", "central", "community",
    "hochschule", "fachhochschule", "technische", "studies", "arts", "design", "engineering",
    "management", "business", "global", "new", "development",
    "and", "und", "y", "e", "i", "et",
} | _CONNECTORS
_ACADEMIC = re.compile(r"univ|college|institut|school|academ|polytechn|politecn|hochschule|ecole|escuela|escola",
                       re.IGNORECASE)
# Not "One Nation One Subscription (ONOS)" in India: it covers only institutions that the government funds
_ALL_ACADEMIC = re.compile(r"\ball academic institutions\b", re.IGNORECASE)

_LIBRARY_SUFFIX = re.compile(
    r"[\s,-]*(?:(?:online|main|campus|central)\s+)?(?:library|libraries|bibliothek|biblioteca|bibliotheek)$",
    re.IGNORECASE)
_COMPANY_SUFFIX = re.compile(
    r"[\s,]+(?:inc|ltd|llc|lp|co|gmbh|ggmbh|limited|corporation|company|group|technologies|"
    r"pvt|private|pty|lda|crl|c\.r\.l|s\.a|e\.v)\.?,?$",
    re.IGNORECASE)
_GERMAN_LIBRARY = re.compile(
    r"^.*?Universit\w*?[-\s]*(?:und\s+Landes)?bibliothek\s+(?:der\s+|des\s+)?(.+)$", re.IGNORECASE)
_SCHOOL_LIBRARY = re.compile(r"^(?:Hochschulbibliothek|Hochschul-\s*und\s+Landesbibliothek|Bibliothek)\s+"
                             r"(?:der\s+)?(.+)$", re.IGNORECASE)
_ALSO_COVERS = re.compile(r"\s+(?:og\s+universitetshospital|(?:including|incl\.?|inc)\s+.*)$", re.IGNORECASE)
_BRACKETS = re.compile(r"\(([^)]*)\)")
_BRACKET_PREFIX = re.compile(r"^(?:formerly|fka|prev\.?|previously|or)\s+", re.IGNORECASE)
_BRACKET_SKIP = re.compile(r"^(?:incl\.?|including|inc|provided by|the)\b|deemed", re.IGNORECASE)


def normalise(text: str) -> str:
    """Lower case ASCII words without accents, punctuation, 'the' or 'at'.

    "ae", "oe" and "ue" become "a", "o" and "u", so "Universitaet Tuebingen" and
    "Universität Tübingen" are the same, and "University" in other languages
    ("Universität", "Universiteit", "Universidad" ...) becomes "university".
    """
    text = unicodedata.normalize("NFKD", text.replace("ß", "ss"))
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    text = re.sub(r"['’`]", "", text.replace("&", " and "))
    text = re.sub(r"ae|oe|ue", lambda m: m.group()[0], text)
    words = (_UNIVERSITY.get(w, w) for w in re.findall(r"[a-z0-9]+", text))
    return " ".join(w for w in words if w not in _DROPPED)


def _is_acronym(word: str) -> bool:
    """'KAIST', 'UBL-MDA', 'UiO': capitals, digits and hyphens, with at most one small letter."""
    return (3 <= len(word) <= 10 and re.fullmatch(r"[A-Z][A-Za-z0-9-]+", word) is not None
            and sum(c.islower() for c in word) <= 1)


def _distinctive(key: str) -> bool:
    return len(key) >= 3 and any(w not in _GENERIC for w in key.split())


def _split_forms(name: str) -> List[str]:
    """Short forms from the places where a name splits in two: at " - ", at a comma, after its first word and
    before its last word.

    A side that is a short name is a form: one word before " - " ("OsloMet - Oslo Metropolitan University"),
    or an acronym as the first or last word ("DCU Dublin City University", "Leiden University UBL-MDA"). The
    other side is then a form too, if it is distinctive and is not two words that start with a generic word
    ("University Bangalore" in "PES University Bangalore"). The side before a comma is a form, and so is the
    side before " - " if the rest is generic ("FH Aachen - University of Applied Sciences")."""
    words = name.split()
    splits = []  # (left, right, split at a word, keep left)
    if " - " in name:
        left, right = name.split(" - ", 1)
        splits.append((left, right, False, not _distinctive(normalise(right))))
    if "," in name:
        left, right = name.split(",", 1)
        splits.append((left, right.strip(), False, True))
    if len(words) >= 3 and re.search(r"[a-z]", name):  # not in names written in capitals
        splits += [(words[0], " ".join(words[1:]), True, False), (" ".join(words[:-1]), words[-1], True, False)]
    forms = []
    for left, right, at_word, keep_left in splits:
        for side, other, is_left in ((left, right, True), (right, left, False)):
            if at_word:  # an acronym next to an ordinary word: not "KADIR" in "KADIR HAS University"
                neighbour = other.split()[0] if is_left else other.split()[-1]
                short = _is_acronym(side) and not neighbour.isupper()
            else:  # a word after " - " or a comma is usually a place: "Anurag University, Hyderabad"
                short = is_left and " " not in side.strip()
            if not short:
                continue
            forms.append(side)
            key = normalise(other)
            if _distinctive(key) and (len(key.split()) >= 3 or key.split()[0] not in _GENERIC):
                forms.append(other)
        if keep_left and left not in forms:  # the loop has added a one-word left side already
            forms.append(left)
    return forms


def name_forms(name: str) -> Set[str]:
    """The normalised forms of a name on ACM's list that an affiliation can start with."""
    forms: List[str] = []
    main = name
    for inner in _BRACKETS.findall(name):
        main = main.replace(f"({inner})", " ")
        inner = inner.strip()
        if not inner or _BRACKET_SKIP.search(inner) or re.fullmatch(r"[A-Z][a-z]+", inner):
            continue  # a plain word is a note or a place: "WWIS (Admin)", "(Dongguan)"
        if "," in inner:  # "(SAIT, Device Solution Division)": only the acronyms
            forms += [p.strip() for p in inner.split(",") if _is_acronym(p.strip())]
        else:  # "(KAIST)", "(University of Nijmegen)", "(formerly Capitol College)"
            forms.append(_ALSO_COVERS.sub("", _BRACKET_PREFIX.sub("", inner)))
    main = _ALSO_COVERS.sub("", " ".join(main.split()))

    for _ in range(3):  # "Samsung Electronics Co., Ltd." has two suffixes
        main = _COMPANY_SUFFIX.sub("", _LIBRARY_SUFFIX.sub("", main)).strip(" ,-") or main
    forms += [main] + _split_forms(main)

    for form in list(forms):
        school = _SCHOOL_LIBRARY.match(form)
        university = _GERMAN_LIBRARY.match(form)
        if school:  # "Hochschulbibliothek Heilbronn", "Bibliothek der Hochschule Darmstadt"
            rest = school.group(1)
            forms.append(rest if " " in rest else f"Hochschule {rest}")
        elif university and re.search(r"universit|^TU\b|^Technisch", university.group(1), re.IGNORECASE):
            forms.append(re.sub(r"^(Freie|Technische)n\b", r"\1", university.group(1)))
        elif university:  # "Universitaetsbibliothek Kassel"
            rest = university.group(1)
            forms += [f"Universität {rest}", f"University of {rest}", f"{rest} University"]

    keys = {normalise(f) for f in forms}
    for key in list(keys):  # "University of X" <-> "X University" <-> "University X", for a one-word X
        m = re.fullmatch(r"university (?:(?:of|de|do|da|di|du|zu|des|del|della) )?(\w+)", key) \
            or re.fullmatch(r"(\w+) university", key)
        if m:
            keys |= {f"university of {m.group(1)}", f"{m.group(1)} university", f"university {m.group(1)}"}
    return {k for k in keys if _distinctive(k)}


def _covered_countries(country: str, name: str) -> List[str]:
    """The normalised countries that a country-wide entry covers: the places named before "All academic
    institutions" ("Cote D'Ivoire - Ivory Coast"), and the country it is listed under if that is the same
    place ("Sudan (the)", "Lao People's Democratic Republic"), not "New Zealand" for "Niue"."""
    places = [p for p in map(normalise, name.split(" - ")[:-1]) if p]
    listed = normalise(country)
    first = listed.split()[0] if listed else None
    if first and any(p.split()[0].startswith(first) or first.startswith(p.split()[0]) for p in places):
        places.append(listed)
    return places


def _segments(affiliation: str) -> List[str]:
    return [s for s in (normalise(p) for p in re.split(r"[,;/|()]|\s[-–—]\s", affiliation)) if s]


@dataclass
class AcmOpenMembers:
    """ACM Open members, to match affiliations against (see the module docstring)."""

    participants: Dict[str, List[str]]
    aliases: Dict[str, str] = field(default_factory=dict)
    no_name_match: Iterable[str] = ()

    def __post_init__(self):
        entries = [(country, name) for country, names in self.participants.items() for name in names]
        skip = set(self.no_name_match)
        unknown = (set(self.aliases) | skip) - {name for _, name in entries}
        if unknown:
            raise ValueError(f"Aliases or no_name_match for names not in the participants: {sorted(unknown)}")
        owners: Dict[str, List[Tuple[int, str]]] = {}  # key -> [(order, member)]
        self._countries: Dict[str, str] = {}          # normalised country -> member
        for order, (country, name) in enumerate(entries):
            if _ALL_ACADEMIC.search(name):  # "Kenya - All academic institutions", country "Kenya"
                for c in _covered_countries(country, name):
                    self._countries.setdefault(c, name)
            elif name not in skip:
                for key in name_forms(name):
                    owners.setdefault(key, []).append((order, name))
        # A form of several names ("CUNY", "University of York") belongs to the name it spells out in full
        # ("University of York", not "York University"), the shortest one if there are several; if there is
        # none, the form is ambiguous and not used.
        self._keys: Dict[str, Tuple[int, str]] = {}   # key -> (order, member)
        for key, members in owners.items():
            if len({name for _, name in members}) > 1:
                members = [m for m in members if normalise(_BRACKETS.sub(" ", m[1])) == key]
            if members:
                self._keys[key] = min(members, key=lambda m: len(m[1]))
        self._aliases = {name: re.compile(p, re.IGNORECASE) for name, p in self.aliases.items()}

    def __len__(self) -> int:
        return sum(map(len, self.participants.values()))

    def match(self, affiliation: Optional[str], country: Optional[str] = None) -> str:
        """The member that the affiliation matches, or ''."""
        if not affiliation:
            return ""
        for name, pattern in self._aliases.items():
            if pattern.search(affiliation):
                return name
        candidates = []  # (-length of the key, list order, member): the longest key wins, then list order
        for segment in _segments(affiliation):
            words = segment.split()
            for n in range(len(words), 0, -1):
                hit = self._keys.get(" ".join(words[:n]))
                if hit and (n == len(words) or words[n] not in _CONNECTORS):
                    candidates.append((-n, *hit))
                    break
        if candidates:
            return min(candidates)[2]
        if country and _ACADEMIC.search(affiliation):
            return self._countries.get(normalise(country), "")
        return ""


def load_acm_open_members(path: Union[str, Path]) -> AcmOpenMembers:
    """The members in a JSON file (see the module docstring)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return AcmOpenMembers(data.get("participants") or {}, data.get("aliases") or {}, data.get("no_name_match") or [])


class _ParticipantPage(HTMLParser):
    """Reads ACM's participant page: <li class="country-data-group" country-data="X"> holds the
    names of country X as <li> elements without nested lists."""

    def __init__(self):
        super().__init__()
        self.participants: Dict[str, List[str]] = {}
        self._country: Optional[str] = None
        self._text: Optional[List[str]] = None  # text of the current name <li>
        self._depth = 0                         # lists open inside the current country <li>

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "li" and "country-data-group" in (attrs.get("class") or "").split():
            self._country, self._depth = attrs.get("country-data") or "", 0
            self.participants.setdefault(self._country, [])
        elif tag == "li" and self._country is not None:
            self._text = []
        elif tag in ("ul", "ol"):
            self._depth += 1
            self._text = None  # an <li> with a nested list is a group, not a name

    def handle_endtag(self, tag):
        if tag in ("ul", "ol"):
            self._depth -= 1
        elif tag == "li" and self._country is not None and self._depth == 0:
            self._country = None  # the country <li> ends
        elif tag == "li" and self._text is not None:
            name = _repair_text(" ".join("".join(self._text).split()))
            if name:
                self.participants[self._country].append(name)
            self._text = None

    def handle_data(self, data):
        if self._text is not None:
            self._text.append(data)


def participants_from_html(html: str) -> Tuple[Dict[str, List[str]], Optional[int]]:
    """({country: [names]}, the total ACM gives) from the HTML of ACM's participant page."""
    page = _ParticipantPage()
    page.feed(html)
    page.close()
    total = re.search(r"Total Number of Institutions:?(?:\s|&nbsp;|<[^>]*>)*([\d,]+)", html)
    return ({c: names for c, names in page.participants.items() if names},
            int(total.group(1).replace(",", "")) if total else None)


def _repair_text(name: str) -> str:
    """Undo UTF-8 read as Latin-1 ('UNIVERSITÃ\\x81RIO' -> 'UNIVERSITÁRIO') and drop stray C1 control
    characters, which ACM's page has in some names."""
    def decode(m):  # one two-byte UTF-8 sequence, read as two Latin-1 characters
        try:
            return m.group().encode("latin-1").decode("utf-8")
        except UnicodeDecodeError:
            return m.group()
    return re.sub(r"[\x80-\x9f]", "", re.sub(r"[\xc2-\xdf][\x80-\xbf]", decode, name))
