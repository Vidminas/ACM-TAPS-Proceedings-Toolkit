"""
Conference configuration
========================

Everything that changes from one year (or conference) to the next lives in a
``ConferenceConfig``. The notebook and ``scripts/easychair_to_acm.py --config``
read it from config/<name><year>.json (format: config/README.md).

Usage:
    from toolkit.easychair.rules import ConferenceConfig, CategoryRule, PaperType

    config = ConferenceConfig(
        name="CHIIR", year=2027,
        accepted_decisions=["accept", "probably accept"],
        paper_types=[PaperType(name="Full Paper", acm_type="full paper", prefix="fp",
                               heading="Full Papers", file_stem="Full-Papers")],
        category_rules=[CategoryRule(field="form fields",
                                     contains=["(category) full paper"],
                                     paper_type="Full Paper")],
    )
"""

import json
from pathlib import Path
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator, model_validator

# The article types that ACM eRights accepts for conference proceedings
# ("Article Types for ACM Sponsored and ICPS Conference Proceedings", 11 Dec 2026:
# https://libraries.acm.org/binaries/content/assets/publications/taps/conferencepapertypes-csvfields-current.pdf).
# ACM accepts no other values.
ACM_ARTICLE_TYPES = (
    "abstract", "brief-report", "course", "demonstration", "editorial", "extended abstract",
    "full paper", "introduction", "invited talk", "invited talk abstract", "keynote", "obituary",
    "oration", "panel", "plenary talk", "poster", "prefatory", "short paper", "technical note",
    "tutorial", "work-in-progress",
)


def normalize(text) -> str:
    """Lower case with runs of whitespace collapsed, for comparisons."""
    return " ".join(str(text or "").split()).lower()


class PaperType(BaseModel):
    """A paper type of the conference, in the order it should appear in the proceedings."""
    name: str = Field(..., description="Name of the type in the proceedings, e.g. 'Design Paper'")
    acm_type: str = Field(..., description="ACM article type for eRights, one of ACM_ARTICLE_TYPES")
    prefix: str = Field(..., description="Event tracking number prefix, e.g. 'fp' -> fp123")
    heading: Optional[str] = Field(None, description="Section heading for lists/ToC (defaults to name)")
    file_stem: Optional[str] = Field(None, description="Per-type CSV file name part (defaults to name)")
    call_url: Optional[str] = Field(None, description="The call for papers of the type (in the author emails)")
    anonymous: bool = Field(True, description="Whether submissions were anonymous, so the final version must be "
                                              "de-anonymised (in the author emails)")
    final_version: str = Field("", description="What the final version of this type needs, from its call for papers "
                                               "(in the author emails)")

    @field_validator("acm_type")
    @classmethod
    def acm_accepts_type(cls, value: str) -> str:
        if value not in ACM_ARTICLE_TYPES:
            raise ValueError(f"'{value}' is not an ACM article type. Use one of: {', '.join(ACM_ARTICLE_TYPES)}")
        return value

    @property
    def display_heading(self) -> str:
        return self.heading or self.name

    @property
    def csv_stem(self) -> str:
        return self.file_stem or self.name.replace(" ", "-")


class CategoryRule(BaseModel):
    """
    One categorisation rule. Rules are checked in order; the first match wins.

    ``field`` is an EasyChair Submissions column (case-insensitive), e.g.
    'track name' or 'form fields'. The rule matches when the column:

    - is exactly one of ``equals`` (ignoring case and extra spaces), or
    - contains ANY of ``contains`` and ALL of ``contains_all``.

    Use ``equals`` for track names, which are a fixed list each year, and
    ``contains`` for text such as form fields.
    """
    field: str
    equals: List[str] = Field(default_factory=list)
    contains: List[str] = Field(default_factory=list)
    contains_all: List[str] = Field(default_factory=list)
    paper_type: str

    model_config = ConfigDict(frozen=True)

    # Normalised once when the rule is built; matches() runs for every row
    _field: str = PrivateAttr()
    _equals: frozenset = PrivateAttr()
    _contains: tuple = PrivateAttr()
    _contains_all: tuple = PrivateAttr()

    @model_validator(mode="after")
    def needs_one_kind_of_condition(self):
        has_contains = bool(self.contains or self.contains_all)
        if bool(self.equals) == has_contains:
            raise ValueError("CategoryRule needs 'equals', or 'contains'/'contains_all', but not both")
        self._field = normalize(self.field)
        self._equals = frozenset(map(normalize, self.equals))
        self._contains = tuple(map(normalize, self.contains))
        self._contains_all = tuple(map(normalize, self.contains_all))
        return self

    def matches(self, value: str) -> bool:
        value = normalize(value)
        if self._equals:
            return value in self._equals
        if self._contains and not any(s in value for s in self._contains):
            return False
        return all(s in value for s in self._contains_all)


class ConferenceConfig(BaseModel):
    """Per-conference settings used by the loader and exporters."""
    name: str = Field(..., description="Conference acronym, e.g. 'CHIIR'")
    year: int
    accepted_decisions: List[str] = Field(..., min_length=1,
                                          description="EasyChair decisions to include (case-insensitive)")
    paper_types: List[PaperType] = Field(..., min_length=1)
    category_rules: List[CategoryRule] = Field(..., min_length=1)
    paper_type_overrides: Dict[int, str] = Field(
        default_factory=dict,
        description="Paper type for individual submissions, by EasyChair submission number. "
                    "Checked before the rules; use it where EasyChair has no field that tells "
                    "paper types apart (e.g. one track for workshops and tutorials).",
    )

    model_config = ConfigDict(frozen=True)  # the normalised values below must not go stale

    _accepted: frozenset = PrivateAttr()

    @model_validator(mode="after")
    def normalise_decisions(self):
        self._accepted = frozenset(map(normalize, self.accepted_decisions))
        return self

    @model_validator(mode="after")
    def rules_use_known_types(self):
        known = {t.name for t in self.paper_types}
        unknown = sorted({r.paper_type for r in self.category_rules} - known)
        if unknown:
            raise ValueError(f"category_rules refer to undefined paper types: {unknown}")
        unknown = sorted(set(self.paper_type_overrides.values()) - known)
        if unknown:
            raise ValueError(f"paper_type_overrides refer to undefined paper types: {unknown}")
        return self

    @property
    def label(self) -> str:
        """e.g. 'CHIIR 2027'"""
        return f"{self.name} {self.year}"

    def is_accepted(self, decision) -> bool:
        return normalize(decision) in self._accepted

    def paper_type(self, name: str) -> Optional[PaperType]:
        return next((t for t in self.paper_types if t.name == name), None)

    def type_order(self, name: str) -> int:
        names = [t.name for t in self.paper_types]
        return names.index(name) if name in names else len(names)

    def heading_for(self, name: str) -> str:
        paper_type = self.paper_type(name)
        return paper_type.display_heading if paper_type else name

    def acm_type_for(self, name: str) -> str:
        paper_type = self.paper_type(name)
        return paper_type.acm_type if paper_type else ""

    def prefix_for(self, name: str) -> str:
        paper_type = self.paper_type(name)
        return paper_type.prefix if paper_type else "paper"

    def categorize(self, submission) -> Optional[str]:
        """
        Return the paper type for a submission row (dict-like with EasyChair
        column names): the override for its submission number if there is one,
        else the first matching rule, else None.
        """
        lowered = {normalize(k): v for k, v in dict(submission).items()}
        # read_easychair has already made '#' an int
        override = self.paper_type_overrides.get(lowered.get("#"))
        if override:
            return override
        for rule in self.category_rules:
            value = lowered.get(rule._field)
            if value is None or value != value:  # missing or NaN
                continue
            if rule.matches(str(value)):
                return rule.paper_type
        return None

    @classmethod
    def from_json(cls, path) -> "ConferenceConfig":
        return cls.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))
