# Settings

This folder contains three kinds of file:

- `chiir<year>.json`: the settings of one conference year, for example `chiir2027.json`
- `affiliations_mapping.json`: an optional map of affiliation names
- `acm_open_members.json`: a copy of ACM's list of ACM Open members, with aliases for members whose usual name is different, for the selection of the contact author (see "ACM Open" in the top-level README)

## Settings of a conference year

The notebook (step 2) and the command line read the same file. For a new year, copy the file of the previous year, give it the name `chiir<year>.json` and change it. A test makes sure that each `chiir*.json` file loads and that its name agrees with its `name` and `year`.

```json
{
  "name": "CHIIR",
  "year": 2027,
  "accepted_decisions": ["accept", "probably accept"],
  "paper_types": [
    {"name": "Full Paper", "acm_type": "full paper", "prefix": "fp", "heading": "Full Papers", "file_stem": "Full-Papers"}
  ],
  "category_rules": [
    {"field": "track name", "equals": ["Full & Perspective"], "paper_type": "Full Paper"}
  ],
  "paper_type_overrides": {"42": "Workshop"}
}
```

- **`accepted_decisions`:** The EasyChair decision labels of the papers to include. Upper case and lower case are not important.
- **`paper_types`:** The paper types of the proceedings, in the sequence of the proceedings. `name` is the name in the proceedings, in the section titles and in the rules.
  - `acm_type` is the ACM article type for eRights. It must be one of the types of the ACM document [Article Types for ACM Sponsored and ICPS Conference Proceedings](https://libraries.acm.org/binaries/content/assets/publications/taps/conferencepapertypes-csvfields-current.pdf), for example `full paper`, `short paper`, `demonstration`, `extended abstract` or `tutorial`. Two or more paper types can have the same `acm_type`. Use the page counts of the ACM document to select the type.
  - `prefix` is the start of the event tracking number. For example, submission 42 of type `fp` becomes `fp42`. Give each paper type a different prefix.
  - `heading` is the heading in the Word list of papers. It is also the section title in the eRights files, and thus the section in the ACM Digital Library, for example `Full Papers`. If you give `--section_column`, that column gives the section title. If a paper type has no `heading`, the section title is its `name`. If you change a heading, also change `PAPER_TYPE_WEIGHTS` in `toolkit/acm_erights/xml_statistics.py`.
  - `file_stem` is the end of the name of the eRights CSV file, for example `CHIIR-2027-Full-Papers.csv`.
  - `call_url` (optional) is the call for papers of the type. The emails to the authors ask the authors to follow all its instructions.
  - `final_version` (optional) is a note for the camera-ready version of the type, for example what the authors must remove. The emails to the authors add it after the link to the call.
  - `anonymous` (optional, default `true`) tells whether the submissions of the type were anonymous. If it is `true`, the emails to the authors tell them to de-anonymise the final version.
- **`category_rules`:** The loader examines the rules from the top to the bottom. The first rule that agrees with the paper gives the paper type. `field` is an EasyChair column, for example `track name`. A rule has one of two kinds of condition:
  - `equals`: the column is exactly one of the strings. Use this kind for track names, because each year has a fixed list of tracks.
  - `contains` and `contains_all`: the column contains one or more of the `contains` strings and all of the `contains_all` strings. Use this kind for text such as form fields.

  The comparison ignores upper case, lower case and extra spaces. If an accepted paper agrees with no rule, the loader records the error `uncategorised`.
- **`paper_type_overrides`** (optional): The paper type of individual papers, by EasyChair submission number. The overrides apply before the rules. Use them when EasyChair has no field that shows the paper type, for example for a track that contains workshops and tutorials.

## Affiliation map

The file `affiliations_mapping.json` changes affiliation names from authors and committee members to one standard name for the proceedings. This section gives the rules for its entries.

The file has this structure:

```json
{
  "affiliations": {
    "<lowercase-from>": "<presentation-ready-to>",
    ...
  }
}
```

Two scripts can use the file:

- `scripts/scan_committee.py` uses it only if you give `--mappings PATH`. Without this option, the script only removes extra spaces and corrects the capital letters of names. It does not change affiliations.
- The paper export can also use it (`scripts/easychair_to_acm.py --affiliation_mapping`, or `AFFILIATION_MAPPING` in step 3 of the notebook). The default is off, because TAPS prints the affiliation exactly as you upload it.

---

### Rule 1: Use the top-level organization

Change each affiliation to the **university** or the **company or institute**.

- **Remove departments.** Remove `Department of Computer Science`, `Faculty of Engineering`, `School of Information`, `Graduate School of Information Science`, `College of Information Science and Engineering`, `Dipartimento di Informatica` (an Italian department prefix) and similar text. Without the map, the export writes a department in the eRights department field (see "Affiliation checks" in the top-level README). With the map, the department of a mapped affiliation is not in the export.
- **Remove countries and cities** that are not part of the name of the institution. Examples:
  - `"Tongji University, Shanghai, China"` → `"Tongji University"`
  - `"Donghua University, Shanghai"` → `"Donghua University"`
  - `"Hansung University Seoul"` → `"Hansung University"`
- **Keep campus names** that identify one campus of an institution with more than one campus. The campus name is part of the official name. If an author writes only the name of the main institution, change it to the name of the main campus. Examples:
  - `University of Maryland` / `…, College Park` → `University of Maryland, College Park`
  - `University of Michigan` / `…, Ann Arbor` / `… - Ann Arbor` → `University of Michigan - Ann Arbor`
  - `University of Minnesota` / `…, Twin Cities` / `… - Twin Cities` → `University of Minnesota - Twin Cities`
  - `University of Virginia` / `…, Charlottesville` → `University of Virginia, Charlottesville`
  - `New York University, Abu Dhabi` → `New York University Abu Dhabi`. This campus gives its own degrees. It is different from NYU New York.
  - `The University of Nottingham Ningbo China` stays the same, because it is a different campus.
- **Company suffixes: decide for each company. Use the form that most authors used.** Some entries keep legal suffixes such as `Inc.`, `Ltd.`, `LLC`, `Corp.`, `Co., Ltd.`, `LP`, `SE` and `Group`. Other entries remove them. Use the form that occurs most in the submitted data. If the counts are equal or there are no counts, use the name that the company uses for itself. If you still cannot decide, use the preference of Marwah Alaofi, from her manual edits.
  - **The brand name without a suffix**, because most authors used this form:
    - `Adobe`, `Adobe Inc.`, `Adobe Systems` → `Adobe`
    - `Apple Inc`, `Apple Inc.` → `Apple`
    - `Baidu Inc.` → `Baidu`
    - `Google LLC` → `Google`
    - `Kuaishou Tech`, `Kuaishou Technology` → `Kuaishou`
  - **The name with the suffix**, because most authors used it, or because it is the official name:
    - `Alibaba` → `Alibaba Group`
    - `Bloomberg` → `Bloomberg LP`
    - `Booking` → `Booking.com`
    - `eBay Inc` → `eBay Inc.`
    - `Huawei Technologies Co Ltd` → `Huawei Technologies Ltd.`
- **Remove an acronym in parentheses** if no submitted record uses it. There are three reasons for this rule:
  - No submitted record contains the acronym.
  - The institutions do not include their acronym in the name on their websites.
  - The manual edits of Marwah Alaofi always removed the acronym.

  Examples:
  - `Agency for Science, Technology and Research (A*STAR)` → `Agency for Science, Technology and Research`
  - `Institut National de la Recherche Scientifique (INRS)` → `Institut National de la Recherche Scientifique`
  - `Massachusetts Institute of Technology (MIT)` → `Massachusetts Institute of Technology`
  - `Mohamed bin Zayed University of Artificial Intelligence (MBZUAI)` → `Mohamed bin Zayed University of Artificial Intelligence`
  - `National Institute of Advanced Industrial Science and Technology (AIST)` → `National Institute of Advanced Industrial Science and Technology`
  - `Norwegian University of Science and Technology (NTNU)` → `Norwegian University of Science and Technology`
  - `Pohang University of Science and Technology (POSTECH)` → `Pohang University of Science and Technology`
  - `Tomorrow Advancing Life (TAL)` → `Tomorrow Advancing Life`
  - `Ulsan National Institute of Science and Technology (UNIST)` → `Ulsan National Institute of Science and Technology`
  - `Universidade Estadual de Campinas (UNICAMP)` → `Universidade Estadual de Campinas`

  **Exception:** Keep the text in parentheses if it is a campus or location name, not an acronym. Examples:
  - `Harbin Institute of Technology (Shenzhen)`
  - `Hong Kong University of Science and Technology (Guangzhou)`
  - `Qilu University of Technology (Shandong Academy of Sciences)`. Here the text in parentheses is part of the legal name after a merger.

---

### Rule 2: Keep the names of independent research organizations

Some labs or divisions are independent research organizations with a strong brand. Keep the specific name of these organizations. Do not change them to the name of the parent company.

- `Microsoft Research` and `Microsoft Research Asia` stay different from `Microsoft`.
- `Google DeepMind` stays different from `Google`.
- `Huawei Ireland Research Center` stays different from `Huawei`.
- `Facebook` and `Meta` stay different if the authors wrote them that way.

#### Exception: keep the institutes of the Chinese Academy of Sciences

The named institutes of the Chinese Academy of Sciences (ICT, IIE, IA, CNIC and others) are independent research organizations with a strong brand. **Always keep their full names.** Do not change them to `Chinese Academy of Sciences`.

- `Institute of Computing Technology, Chinese Academy of Sciences` (ICT-CAS). This entry also corrects the typing errors `Institute of Computing Technolgy, ...` and `Intitute of Computing Technology, ...`.
- `Institute of Information Engineering, Chinese Academy of Sciences` (IIE-CAS)
- `Institute of Automation, Chinese Academy of Sciences` (IA-CAS)
- `Computer Network Information Center, Chinese Academy of Sciences` (CNIC-CAS)

#### Exception: change general divisions to the parent company

If a division of a company is not an independent research organization, use the name of the parent company.

- Example: `"Walmart Global Tech"` → `"Walmart"`

---

### Rule 3: Join two or more organizations with " & "

Sometimes an author gives **two or more different top-level organizations**. Examples are a university and a company, or a university and an independent research institute. Keep all of them. Put ` & ` (an ampersand with one space on each side) between them.

- `"university of stavanger and google deepmind"` → `"University of Stavanger & Google DeepMind"`
- `"example research and faculty of engineering, university of riverton"` → `"Example Research & University of Riverton"`

This rule also applies to three organizations: `"University of Riverton & Example Research & Examplesoft"`.

---

### Rule 4: French joint research units (UMR)

A French joint research unit (UMR), for example IRIT or LIG, has two owners: a university and the national research center (CNRS). Use the names of the two owners, so that each owner gets credit.

- Example: `"institut de recherche en informatique de toulouse"` → `"Université de Toulouse & CNRS"`

---

### Rule 5: Format of keys and values

- **Write all keys in lower case.** The script compares the keys without upper case and lower case differences. Thus, each key must be fully in lower case.
- **Write each value exactly as the proceedings must show it.** Use the correct capital letters and punctuation.
- **Use one name consistently for each large international university.** This name is often in the language of the country.
  - `"University de Montreal"` / `"University of Montreal"` → `"Université de Montréal"`
  - `"Technische Universität Wien"` → `"TU Wien"`
- **Add keys for different hyphens and spaces.** The script does not correct hyphens or spaces. If the standard name has a hyphen without spaces, or a space and no hyphen, add a key for each incorrect form.
  - `"ISTI CNR"` → `"ISTI-CNR"`
  - `"University of Milano - Bicocca"` → `"University of Milano-Bicocca"`
- **Correct the capital letters of affiliations.** The script corrects the capital letters of names only. It does not correct affiliations. If an affiliation is in lower case or has incorrect capital letters, add a key with the correct value. Examples:
  - `"the university of texas at austin"` → `"The University of Texas at Austin"`
  - `"Université d'aix-Marseille, CNRS"` → `"Université d'Aix-Marseille, CNRS"`

---

### Rule 6: Old names and typing errors

- **Use the current official name.** Change old names and alternative names to the current official name.
  - `"Université Pierre et Marie Curie"` → `"Sorbonne Université"`
  - `"Beijing University of Aeronautics and Astronautics"` → `"Beihang University"`
- **Add keys for typing errors.** If a misspelled name occurs in the data, add it as a key in lower case. Then the script finds and corrects it.
  - Example: the key `"institute of computing technolgy, chinese academy of sciences"` has a value with the correct spelling.

---

### Checklist for a new entry

1. Make sure that the key is fully in lower case.
2. Make sure that the value is exactly the text for the proceedings.
3. Remove the department, the city and the country from the value. Keep the company suffix if the authors used it.
4. Keep the name of an independent research organization (Rule 2), for example ICT-CAS.
5. If the string has two or more organizations, put ` & ` between them.
6. Look for an existing key for the same affiliation. Ignore upper case and lower case. If there is such a key, add a new key with the same value. Do not change the existing value.
