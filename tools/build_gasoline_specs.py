"""Write data/reference/gasoline_specs.json and data/reference/gasoline_spec_areas.csv.

The United States has one gasoline market in winter and many in summer. This script holds
the rules that split it: who sets the limit, where, from which day, and on whose word.

Three design choices matter to anyone who reads or edits it:

* Rules are written as data, with a source id next to each one. The script refuses to write
  the files if a source, a programme or a county cannot be resolved.
* Counties are written by name and turned into FIPS codes from the Census Bureau's own list,
  so nobody types a code by hand.
* A value that no public source gives stays null and appears under "unknowns". It is never
  filled in from a regulation or from memory.

The script needs no settings and no keys, so it finds its folders from its own location and
never loads the application's configuration.

Run it with the project's Python. It downloads the Census county list unless you pass a copy:

    .venv/Scripts/python.exe tools/build_gasoline_specs.py [--census national_county2020.txt]
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import urllib.request
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

AS_OF = "2026-12-29"
ACCESSED = "2026-12-29"
REFERENCE_DIR = Path(__file__).resolve().parents[1] / "data" / "reference"
CENSUS_URL = "https://www2.census.gov/geo/docs/reference/codes2020/national_county2020.txt"

Json = dict[str, Any]


def src(publisher: str, title: str, url: str, quote: str | None = None, *, ref: str | None = None,
        date: str | None = None, human_url: str | None = None, note: str | None = None) -> Json:
    """One source that was opened. `quote` is copied exactly; `ref` points to a table or paragraph."""
    if not quote and not ref:
        raise ValueError(f"source without a quote or a table reference: {title}")
    entry: Json = {"publisher": publisher, "title": title, "url": url, "accessed": ACCESSED}
    for key, value in (("date", date), ("quote", quote), ("reference", ref), ("human_url", human_url), ("note", note)):
        if value:
            entry[key] = value
    return entry


def season(start: str | None, end: str | None) -> Json:
    """A yearly window in month-day form. Both ends are inside the window."""
    return {"start_mmdd": start, "end_mmdd": end}

# --------------------------------------------------------------------------------------
# Sources. Every entry was opened on ACCESSED. Quotes are exact and short.
# --------------------------------------------------------------------------------------

GPO = "U.S. Government Publishing Office"
EPA = "U.S. Environmental Protection Agency"
FR = "Federal Register (EPA rule or notice)"
ECFR_XML = "https://www.govinfo.gov/bulkdata/ECFR/title-40/ECFR-title40.xml"
ECFR_HUMAN = "https://www.ecfr.gov/current/title-40/chapter-I/subchapter-U/part-1090"
EPA_DOCS = "https://www.epa.gov/system/files/documents/"
ECFR_DATE = "current to 2026-12-23"


def cfr(section: str, title: str, quote: str | None = None, ref: str | None = None, note: str | None = None) -> Json:
    """A section of 40 CFR part 1090 read from the government's bulk eCFR file."""
    return src(GPO, f"40 CFR {section}, {title} (eCFR bulk file)", ECFR_XML, quote, ref=ref, date=ECFR_DATE,
               human_url=ECFR_HUMAN, note=note)


def fr(cite: str, doc: str, day: str, title: str, quote: str | None = None, ref: str | None = None,
       note: str | None = None) -> Json:
    """A Federal Register document, by citation and document number."""
    return src(FR, f"{title} ({cite}, document {doc})",
               f"https://www.govinfo.gov/content/pkg/FR-{day}/html/{doc}.htm", quote, ref=ref, date=day, note=note)


def letter(day: str, path: str, title: str, quote: str | None = None, ref: str | None = None,
           note: str | None = None) -> Json:
    """A Clean Air Act fuel waiver letter from EPA."""
    return src(EPA, title, EPA_DOCS + path, quote, ref=ref, date=day, note=note)


SOURCES: dict[str, Json] = {
    # --- 40 CFR part 1090 -------------------------------------------------------------
    "ECFR_1090_80": cfr("1090.80", "Definitions",
        "RBOB means a BOB produced or imported for use in an RFG covered area.",
        "Definitions of BOB, CBOB, conventional gasoline, E0, E10, E15, E85, GTAB, RBOB, RFG and summer season"),
    "ECFR_1090_95": cfr("1090.95", "Incorporation by reference", None,
        "Paragraph (c)(17): ASTM D4814-25a, the gasoline standard whose text is copyrighted"),
    "ECFR_1090_205": cfr("1090.205", "Gasoline sulfur standards",
        "A gasoline manufacturer must meet a sulfur average standard of 10.00 ppm for each compliance period.",
        "Paragraphs (a) to (d): 10.00 ppm average, 80 ppm at the refinery gate, 95 ppm downstream"),
    "ECFR_1090_210": cfr("1090.210", "Gasoline benzene standards",
        "A gasoline manufacturer must meet a benzene average standard of 0.62 volume percent for each compliance period.",
        "Paragraphs (a) and (b): 0.62 vol% average and 1.30 vol% maximum average without credits"),
    "ECFR_1090_215": cfr("1090.215", "Gasoline RVP standards",
        "must meet a maximum RVP per-gallon standard of 9.0 psi unless the gasoline is subject to one of the lower maximum RVP per-gallon standards",
        "Paragraph (a)(1) 9.0 psi; (a)(2) and Table 1 7.8 psi; (a)(3) RFG 7.4 psi; (a)(4) California; (a)(5) state plans; "
        "(b) and Table 2 the 1.0 psi ethanol allowance; (c) the most stringent limit governs"),
    "ECFR_1090_220": cfr("1090.220", "RFG standards",
        "Certified butane and certified pentane must not be blended with Summer RFG or Summer RBOB",
        "Paragraph (e)"),
    "ECFR_1090_230": cfr("1090.230", "Limitation on use of gasoline-ethanol blends", None,
        "Paragraph (a): no blend above 10 vol% ethanol in model year 2000 and older cars, heavy-duty gasoline engines, "
        "motorcycles or nonroad equipment"),
    "ECFR_1090_270": cfr("1090.270", "Denatured fuel ethanol standards", None, "Denaturant limit of 3.0 vol%"),
    "ECFR_1090_285": cfr("1090.285", "RFG covered areas", None,
        "Paragraphs (a) statutory, (b) Severe ozone, (c) opt-in: the county list for reformulated gasoline",
        "The section gives no start dates. It still lists the Kentucky part of Louisville, which left on 2026-05-27."),
    "ECFR_1090_290": cfr("1090.290", "Changes to RFG covered areas and procedures for opting out of RFG",
        "Effective 1 year after an area has been reclassified as a Severe ozone nonattainment area",
        "Paragraph (a)(1)"),
    "ECFR_1090_620": cfr("1090.620 and 1090.630", "Exemptions for territories, Alaska, Hawaii, Puerto Rico and the U.S. Virgin Islands",
        "for use in Alaska, Hawaii, Puerto Rico, or the U.S. Virgin Islands is exempt from the RVP standards in § 1090.215",
        "1090.620: Guam, American Samoa and the Northern Mariana Islands; 1090.630: the other exempt places"),
    "ECFR_1090_625": cfr("1090.625", "Exemptions for California gasoline and diesel fuel", None,
        "California gasoline must be segregated and may leave the state only if it is recertified or redesignated"),
    "ECFR_1090_1010": cfr("1090.1010", "Designation requirements for gasoline and regulated blendstocks",
        "CG or RFG must not be redesignated as BOB.",
        "Paragraph (b)(2): when one grade may be moved to another without a new certificate"),
    "ECFR_1090_1110": cfr("1090.1110", "Product transfer document requirements for gasoline", None,
        "Paragraph on designation statements for RBOB, CBOB and low-RVP grades"),
    "ECFR_1090_1615": cfr("1090.1615", "Gasoline treated as a blendstock", None,
        "The importer keeps title until the gasoline is certified, and blends it at the import terminal or a connected site"),
    "ECFR_52_NY": src(GPO, "40 CFR part 52, New York plan: Subpart 225-3, Fuel Composition and Use - Gasoline", ECFR_XML, None,
        ref="New York table of approved regulations: approved 70 FR 53304 (2005-09-08), state effective 2001-11-04",
        date=ECFR_DATE, human_url="https://www.ecfr.gov/current/title-40/chapter-I/subchapter-C/part-52"),
    "ECFR_52_IN": src(GPO, "40 CFR part 52, Indiana plan: 326 IAC 13-3", ECFR_XML, None,
        ref="Indiana table of approved regulations: 326 IAC 13-3 approved 68 FR 42978", date=ECFR_DATE,
        human_url="https://www.ecfr.gov/current/title-40/chapter-I/subchapter-C/part-52"),
    "ECFR_52_ME": src(GPO, "40 CFR 52.1031, Maine: Chapter 119, Motor Vehicle Fuel Volatility Limit", ECFR_XML,
        "7.8 psi RVP fuel required in 7 southern counties.", ref="Row for Chapter 119, state date 6/1/00, EPA date 3/6/02 (67 FR 10100)",
        date=ECFR_DATE, human_url="https://www.ecfr.gov/current/title-40/chapter-I/subchapter-C/part-52"),
    "ECFR_81": src(GPO, "40 CFR part 81, ozone designations", ECFR_XML, None,
        ref="2008 and 2015 ozone tables: areas classed Severe or Extreme, and areas classed Serious", date=ECFR_DATE,
        human_url="https://www.ecfr.gov/current/title-40/chapter-I/subchapter-C/part-81"),
    "CFR_80_70_2019": src(GPO, "40 CFR 80.70, Covered areas, July 1, 2019 edition",
        "https://www.govinfo.gov/content/pkg/CFR-2019-title40-vol19/xml/CFR-2019-title40-vol19-sec80-70.xml",
        "The St. Louis, Missouri, ozone nonattainment area is a covered area beginning June 1, 1999.",
        ref="Paragraph (j) lists the areas that joined before the programme began", date="2019-07-01"),
    "CFR_80_27_2020": src(GPO, "40 CFR 80.27, Controls and prohibitions on gasoline volatility, July 1, 2020 edition",
        "https://www.govinfo.gov/content/pkg/CFR-2020-title40-vol19/xml/CFR-2020-title40-vol19-sec80-27.xml",
        "from June 1 until September 15 in 1992 through 2013 was 7.8 psi",
        ref="Table 'Applicable Standards 1992 and Subsequent Years' and its footnotes", date="2020-07-01"),
    "CFR_80_27_2004": src(GPO, "40 CFR 80.27, Controls and prohibitions on gasoline volatility, July 1, 2003 and 2004 editions",
        "https://www.govinfo.gov/content/pkg/CFR-2004-title40-vol15/xml/CFR-2004-title40-vol15-sec80-27.xml", None,
        ref="Colorado row: 9.0 psi in the 2003 edition, 7.8 psi in the 2004 edition", date="2004-07-01"),

    # --- EPA pages --------------------------------------------------------------------
    "EPA_RFG": src(EPA, "Reformulated Gasoline", "https://www.epa.gov/gasoline-standards/reformulated-gasoline",
        "RFG is currently used in 17 states and the District of Columbia. About 25 percent of gasoline sold in the U.S. is reformulated.",
        ref="Lists of covered areas and of areas that opted out, with dates", date="updated 2026-06-03"),
    "EPA_STATE_FUELS": src(EPA, "State Fuels (boutique fuel list as of January 15, 2025)",
        "https://www.epa.gov/gasoline-standards/state-fuels",
        "Most of these programs set lower gasoline volatility requirements than the federal standards, and most are effective for only part of the year.",
        ref="Updated List of Boutique Fuel Programs and its notes 1 and 2", date="updated 2026-02-09"),
    "EPA_RVP": src(EPA, "Gasoline Reid Vapor Pressure", "https://www.epa.gov/gasoline-standards/gasoline-reid-vapor-pressure",
        "Alaska, Hawaii, and U.S. territories are exempted from federal volatility regulations.",
        ref="Table of every relaxation since 2014, with counties and effective dates", date="updated 2026-10-06",
        note="The page still names Ohio as a state without the ethanol allowance. Ohio got it back on 2026-04-28."),
    "EPA_WAIVERS": src(EPA, "Fuel Waivers", "https://www.epa.gov/gasoline-standards/fuel-waivers",
        "from May 21, 2026, until June 9, 2026", ref="Year-by-year list of waivers with first and last days"),
    "EPA_OXY": src(EPA, "State Winter Oxygenates", "https://www.epa.gov/gasoline-standards/state-winter-oxygenates",
        "Winter oxygenated gasoline programs are implemented by the States.",
        ref="Table 1 (areas in force) and Table 2 (areas ended or held as contingency)", date="updated 2026-12-16"),
    "EPA_SULFUR": src(EPA, "Gasoline Sulfur", "https://www.epa.gov/gasoline-standards/gasoline-sulfur",
        "maximum of 10ppm beginning in 2017", ref="Tier 3 programme summary",
        note="The page says maximum. In 40 CFR 1090.205 the 10 ppm figure is a yearly average with higher per-gallon caps."),

    # --- Year-round E15 law of December 23, 2026 --------------------------------------
    "HR11270_TEXT": src(GPO, "H.R. 11270, Farm, Food, and National Security Act of 2026, enrolled text, section 12808",
        "https://www.govinfo.gov/content/pkg/BILLS-119hr11270enr/html/BILLS-119hr11270enr.htm",
        "limitation established by paragraph (4) apply to all fuel blends containing gasoline and 10 to 15 percent denatured anhydrous ethanol",
        ref="Section 12808, Nationwide Consumer and Fuel Retailer Choice Act", date="2026-12"),
    "HR11270_STATUS": src(GPO, "H.R. 11270, bill status file",
        "https://www.govinfo.gov/bulkdata/BILLSTATUS/119/hr/BILLSTATUS-119hr11270.xml", None,
        ref="House vote 2026-12-11, Senate vote 2026-12-18, signed 2026-12-23; no public law number in the file yet", date="updated 2026-12-28"),
    "WH_SIGNED": src("The White House", "Congressional Bill H.R. 11270 Signed into Law",
        "https://www.whitehouse.gov/briefings-statements/2026/12/congressional-bill-h-r-11270-signed-into-law/",
        "On Wednesday, December 23, 2026, the President signed into law", date="2026-12-23"),

    # --- Federal Register: allowance and the Midwest ----------------------------------
    "FR_2024_04023": fr("89 FR 14760", "2024-04023", "2024-02-29", "Request From States for Removal of Gasoline Volatility Waiver",
        "6.8 psi RVP CBOB for 7.8 psi RVP areas, or 6.4 psi RVP RBOB for RFG areas",
        "Footnote 40 and the tables of petitioning states, refineries and supply"),
    "FR_2025_04751": fr("90 FR 13093", "2025-04751", "2025-03-20", "Extension of the effective date for Ohio and nine South Dakota counties",
        "EPA's regulations do not impose any volatility requirements on any type of blend of gasoline outside of the summer season."),
    "FR_2026_02229": fr("91 FR 5108", "2026-02229", "2026-02-04", "Reinstatement of the 1-psi waiver in Ohio",
        "approval of the request from Ohio to reinstate the 1-psi (pound per square inch) volatility waiver within the state"),
    "FR_2026_06275": fr("91 FR 16388", "2026-06275", "2026-04-01", "Fuels rule with the revised RVP table", None,
        "91 FR 16499: Table 2 to 40 CFR 1090.215(b)(3)(ii), printed without Ohio"),
    "FR_2019_11653": fr("84 FR 26980", "2019-11653", "2019-06-10", "Modifications to Fuel Regulations To Provide Flexibility for E15",
        "are effective as of May 30, 2019", "DATES paragraph on operational dates for subparts B and N",
        "Vacated in American Fuel & Petrochemical Manufacturers v. EPA, 3 F.4th 373 (D.C. Cir. 2021), as recorded in 89 FR 14760."),

    # --- Federal Register: RFG --------------------------------------------------------
    "FR_2020_23164": fr("85 FR 78412", "2020-23164", "2020-12-04", "Fuels Regulatory Streamlining",
        "translating the part 80 summer RFG VOC standard into an RVP per-gallon cap of 7.4 psi"),
    "FR_2023_22532": fr("88 FR 70602", "2023-22532", "2023-10-12", "Reformulated Gasoline Covered Areas: Dallas, Denver and Eastern Kern",
        "gasoline sold in the Denver area will be required to comply with the more stringent Federal RFG RVP per gallon cap of 7.4 psi"),
    "FR_2022_20458": fr("87 FR 60926", "2022-20458", "2022-10-07", "Ozone reclassifications, including Dallas and Denver to Severe",
        "The effective date of this rule is November 7, 2022."),
    "FR_2022_18320": fr("87 FR 52482", "2022-18320", "2022-08-26", "Removal of Southern Maine from the RFG covered areas",
        "are no longer Federal RFG covered areas as of September 30, 2021"),
    "FR_2015_02185": fr("80 FR 6658", "2015-02185", "2015-02-06", "Southern Maine joins the RFG programme",
        "a prohibition commencement date of May 1, 2015 for all refiners, importers, and distributors"),
    "FR_2026_04127": fr("91 FR 10008", "2026-04127", "2026-03-02", "Kentucky portion of the Louisville area leaves the RFG programme",
        "The effective date for removal of the Kentucky portion of the Louisville Area from the RFG program is May 27, 2026."),
    "FR_2019_01320": fr("84 FR 2453", "2019-01320", "2019-02-07", "Northern Kentucky leaves the RFG programme",
        "removed the requirement to sell federal RFG in the Northern Kentucky Area as of July 1, 2018"),
    "FR_02_13976": fr("67 FR 38398", "02-13976", "2002-06-04", "RFG covered areas: Maine, Sacramento and San Joaquin Valley",
        "The Sacramento ozone nonattainment area, therefore, became an RFG covered area as of June 1, 1996."),
    "FR_2024_31218": fr("90 FR 4320", "2024-31218", "2025-01-15", "Technical amendments to 40 CFR part 1090 and the updated boutique fuel list",
        "This revision fixes that transcription error.", "Effective 2025-07-01; updated list of fuels in state plans"),
    "FR_2026_11843": fr("91 FR 35639", "2026-11843", "2026-06-12", "Proposed rule on 2015 ozone standard attainment dates",
        "August 3, 2027, for Serious areas"),

    # --- Federal Register: 7.8 psi federal areas --------------------------------------
    "FR_2010_4085": fr("75 FR 9107", "2010-4085", "2010-03-01", "Denver 7.8 psi area widened",
        "during the high ozone season--June 1st to September 15th of each year--beginning in 2010"),
    "FR_2014_11911": fr("79 FR 29362", "2014-11911", "2014-05-22", "Florida and North Carolina: 7.8 psi relaxed to 9.0 psi",
        "This final rule will become effective on May 30, 2014."),
    "FR_2015_16392": fr("80 FR 38284", "2015-16392", "2015-07-02", "Birmingham, Alabama: 7.8 psi relaxed to 9.0 psi",
        "change the RVP standard for the Birmingham area from 7.8 pounds per square inch (psi) to 9.0 psi for gasoline"),
    "FR_2015_20243": fr("80 FR 49164", "2015-20243", "2015-08-17", "Charlotte area, North Carolina: 7.8 psi relaxed to 9.0 psi",
        "This rule is effective on October 16, 2015"),
    "FR_2017_11700": fr("82 FR 26354", "2017-11700", "2017-06-07", "Middle Tennessee: 7.8 psi relaxed to 9.0 psi",
        "allow the gasoline RVP standard for the five counties to rise from 7.8 pounds per square inch (psi) to 9.0 psi"),
    "FR_2017_27630": fr("82 FR 60675", "2017-27630", "2017-12-22", "Shelby County (Memphis), Tennessee: 7.8 psi relaxed to 9.0 psi",
        "This final rule is effective on January 22, 2018."),
    "FR_2017_27628": fr("82 FR 60886", "2017-27628", "2017-12-26", "Eleven Louisiana parishes: 7.8 psi relaxed to 9.0 psi",
        "This final rule is effective on January 25, 2018."),
    "FR_2018_23247": fr("83 FR 53584", "2018-23247", "2018-10-24", "Baton Rouge, Louisiana: 7.8 psi relaxed to 9.0 psi",
        "This final rule is effective on November 23, 2018."),
    "FR_2019_19986": fr("84 FR 49470", "2019-19986", "2019-09-20", "Atlanta, Georgia: 7.8 psi relaxed to 9.0 psi",
        "This final rule is effective on October 21, 2019.",
        note="The preamble also dates the national 9.0 psi limit: effective January 13, 1992."),

    # --- Federal Register: state fuel programmes --------------------------------------
    "FR_01_10251": fr("66 FR 20927", "01-10251", "2001-04-26", "Texas: low-RVP fuel in 95 counties",
        "establishing a low-Reid Vapor Pressure (RVP) fuel requirement for gasoline distributed in 95 counties in the eastern and central parts of Texas"),
    "FR_E7_1421": fr("72 FR 4432", "E7-1421", "2007-01-31", "Michigan: 7.0 psi fuel in Southeast Michigan",
        "RVP limit of 7.0 pounds per square inch (psi) for gasoline sold in Southeast Michigan"),
    "FR_2026_21268": fr("91 FR 66003", "2026-21268", "2026-10-19", "Arizona: Cleaner Burning Gasoline, winter oxygenates and set-aside",
        "This rule is effective on November 18, 2026."),
    "FR_2012_9446": fr("77 FR 23619", "2012-9446", "2012-04-20", "Alabama: 7.0 psi rule becomes a contingency measure",
        "will result in the federal RVP requirement of 7.8 psi applying for the Birmingham Area"),
    "FR_01_27828": fr("66 FR 56218", "01-27828", "2001-11-07", "Alabama: low-sulfur and low-RVP gasoline for Birmingham",
        "This final rule is effective on December 7, 2001."),
    "FR_01_22735": fr("66 FR 47142", "01-22735", "2001-09-11", "Alabama proposal that describes the state rule",
        "maximum RVP limit of 7.0 pounds per square inch (psi) for all gasoline sold in Jefferson and Shelby counties"),
    "FR_2010_24135": fr("75 FR 59090", "2010-24135", "2010-09-27", "Clark County, Nevada: winter gasoline rule suspended",
        "relaxation in the State's wintertime gasoline RVP requirement for Clark County from 9.0 to 13.5 psi"),
    "FR_2014_23767": fr("79 FR 60065", "2014-23767", "2014-10-06", "Illinois: 7.2 psi rule removed",
        "EPA approved this regulation on March 23, 1995 (60 FR 15233)."),
    "FR_2015_21536": fr("80 FR 52627", "2015-21536", "2015-09-01", "Georgia: 7.0 psi low-sulfur rule removed",
        "This rule is effective October 1, 2015."),
    "FR_04_13683": fr("69 FR 33862", "04-13683", "2004-06-17", "Georgia: 7.0 psi low-sulfur gasoline rule",
        "This rule will be effective July 19, 2004."),
    "FR_2017_06889": fr("82 FR 16932", "2017-06889", "2017-04-07", "Ohio: 7.8 psi rule removed",
        "The revision removes the 7.8 pounds per square inch (psi) low Reid Vapor Pressure (RVP) fuel requirements for the two areas"),
    "FR_2017_03082": fr("82 FR 10727", "2017-03082", "2017-02-15", "Ohio: proposal to remove the 7.8 psi rule",
        "EPA approved Ohio's 7.8 psi RVP program on May 25, 2007 (72 FR 29269)"),
    "FR_2017_15049": fr("82 FR 33012", "2017-15049", "2017-07-19", "Maine: 7.8 psi rule removed",
        "This rule is effective on August 18, 2017."),
    "FR_2018_27481": fr("83 FR 65301", "2018-27481", "2018-12-20", "Pennsylvania: 7.8 psi rule removed in six counties",
        "This final rule is effective on January 22, 2019."),
    "FR_2019_14258": fr("84 FR 32076", "2019-14258", "2019-07-05", "Pennsylvania: Allegheny County 7.8 psi rule removed",
        "This final rule is effective on July 5, 2019."),
    "FR_2021_04763": fr("86 FR 14000", "2021-04763", "2021-03-12", "Kansas: 7.0 psi rule removed",
        "Kansas revised the rule to seven (7.0) psi RVP limit from June 1 to September 15."),
    "FR_2021_04764": fr("86 FR 14007", "2021-04764", "2021-03-12", "Missouri: 7.0 psi rule removed",
        "revised the rule to seven (7.0) psi RVP limit from June 1 to September 15."),

    # --- Federal Register: winter oxygenates ------------------------------------------
    "FR_2022_10550": fr("87 FR 30423", "2022-10550", "2022-05-19", "Clark County, Nevada: Section 53, Oxygenated Gasoline Program", None,
        "Revised entry for Section 53"),
    "FR_2010_2792": fr("75 FR 6813", "2010-2792", "2010-02-11", "Albuquerque and Bernalillo County, New Mexico: oxygenated fuels", None,
        "Approved revisions to 20.11.102 NMAC; the rule does not reach Indian lands"),
    "FR_2025_00380": fr("90 FR 4655", "2025-00380", "2025-01-16", "Missoula, Montana: oxygenated fuel becomes a contingency measure",
        "converting the oxygenated gasoline program from a control measure to a contingency measure"),
}

E15_LETTER_REF = "Operative paragraphs: which limit is waived, where, and for how long"

SOURCES |= {
    # --- 2026 waiver letters ----------------------------------------------------------
    "LTR_2026_03_25": letter("2026-03-25", "2026-03/national-fuel-waiver-governors-3-25-26.pdf",
        "National Fuel Waiver to Create Single National Gasoline Pool",
        "EPA is allowing gasoline to be distributed and sold nationwide with an RVP of 9.0 psi (10 psi when blended with 9-15% ethanol)"),
    "LTR_2026_04_13": letter("2026-04-13", "2026-04/national-emergency-fuel-waiver-governors-4-13-2026.pdf",
        "National Fuel Waiver to Create Single National Gasoline Pool, first renewal",
        "allow distributors to redesignate CBOB to RBOB so that there is fuel fungibility between conventional gasoline and RFG covered areas"),
    "LTR_2026_04_30": letter("2026-04-30", "2026-04/national-fuel-waiver-governors-4-30-2026.pdf",
        "National Fuel Waiver to Create Single National Gasoline Pool, second renewal",
        "to allow the delivery of wintertime gasoline with RVP up to 13.5 psi through May 5, 2026",
        "State fuel rules from May 4, 2026 for 20 days; Cheboygan County, Michigan, element"),
    "LTR_2026_05_19": letter("2026-05-19", "2026-05/national-fuel-waiver-governors-5-19-2026.pdf",
        "National Fuel Waiver to Create Single National Gasoline Pool, third renewal", None,
        "The PDF has no readable text layer; the window comes from EPA's Fuel Waivers page"),
    "LTR_2026_06_09": letter("2026-06-09", "2026-06/national-fuel-waiver-ltr-governors-2026-0609.pdf",
        "National Fuel Waiver to Create Single National Gasoline Pool, fourth renewal",
        "is effective on June 10, 2026, and will continue for 20 days"),
    "LTR_2026_06_29": letter("2026-06-29", "2026-06/national-fuel-waiver-governors-6-29-2026.pdf",
        "National Fuel Waiver to Create Single National Gasoline Pool, fifth renewal",
        "is effective on June 30, 2026, and will continue for 20 days"),
    "LTR_2026_07_17": letter("2026-07-17", "2026-07/national-fuel-waiver-governors-7-17-2026.pdf",
        "National Fuel Waiver to Create Single National Gasoline Pool, sixth renewal",
        "is effective on July 20, 2026, and will continue for 20 days"),
    "LTR_2026_07_30": letter("2026-07-30", "2026-07/national-fuel-waiver-governors-7-30-2026.pdf",
        "National Fuel Waiver to Create Single National Gasoline Pool, seventh renewal",
        "is effective on August 9, 2026, and will continue for 20 days"),
    "LTR_2026_08_20": letter("2026-08-20", "2026-08/national-fuel-waiver-governors-8-20-2026.pdf",
        "National Fuel Waiver to Bring Forward Wintertime Gasoline",
        "EPA is waiving the federal volatility limit to the location specific limit listed in ASTM D-4814 for September 16",
        "Footnote 2 restates the ASTM D439-89 limits for Arizona and Texas in September"),
    "LTR_2026_09_08": letter("2026-09-08", "2026-09/fuel-waiver-state-boutique-governors-2026-0908.pdf",
        "State Boutique Fuel Waiver to Bring Forward Wintertime Gasoline",
        "specifies for the month of September in Arizona a 9 psi limit for E0", "Footnote 2 and the operative paragraph",
        "The letter misprints one end date as October 1, 2006. EPA's page confirms October 1, 2026."),
    "LTR_2026_09_29": letter("2026-09-29", "2026-09/fuel-waiver-state-boutique-governors-2026-0929.pdf",
        "State Boutique Fuel Waiver to Bring Forward Wintertime Gasoline, first renewal",
        "effective October 8, 2026, through October 27, 2026", "Opening paragraph",
        "A later paragraph gives September 18 as the start. The opening paragraph and EPA's page agree on October 8."),
    "LTR_2026_10_20": letter("2026-10-20", "2026-10/fuel-waiver-state-boutique-governors-2026-1020.pdf",
        "State Boutique Fuel Waiver to Bring Forward Wintertime Gasoline, second renewal",
        "effective October 28, 2026, through the end of the summer control season in California on October 31, 2026"),
    "LTR_2026_11_10": letter("2026-11-10", "2026-11/fuel-waiver-az-2026-0110.pdf",
        "State Boutique Fuel Waiver for Arizona, third renewal", "or through December 6, 2026"),
    "LTR_2026_12_02": letter("2026-12-02", "2026-12/fuel-waiver-az-2026-1202.pdf",
        "State Boutique Fuel Waiver for Arizona, fourth renewal", "or through December 26, 2026"),
    "LTR_2026_12_21": letter("2026-12-21", "2026-12/fuel-waiver-az-2026-1221.pdf",
        "State Boutique Fuel Waiver for Arizona, fifth renewal",
        "effective December 27, 2026, for the full 20 days allowed under the CAA, or through January 15, 2027", None,
        "The opening paragraph misprints the end date as January 15, 2026."),

    # --- E15 waiver letters -----------------------------------------------------------
    "LTR_2025_04_28": letter("2025-04-28", "2025-04/e15-rvp-fuel-waiver-2025-0428.pdf", "May 1, 2025, E15 Reid Vapor Pressure Fuel Waiver",
        "I am also temporarily waiving the RVP condition at 40 C.F.R.", E15_LETTER_REF + "; footnote 8 lists the Midwest states covered",
        "The sentence goes on to name 40 CFR 1090.215(b)(3)(ii), the Midwest opt-out."),
    "LTR_2025_05_19": letter("2025-05-19", "2025-05/e15-rvp-governors-fuel-waiver-2025-0521.pdf", "May 21, 2025, E15 Reid Vapor Pressure Fuel Waiver",
        "This waiver is effective on May 21, 2025, and will continue for 20 days.", E15_LETTER_REF + "; the Midwest states are included"),
    "LTR_2025_06_05": letter("2025-06-05", "2025-06/e15-rvp-governors-fuel-waiver-2025-0605.pdf", "June 10, 2025, E15 Reid Vapor Pressure Fuel Waiver",
        "This waiver is effective on June 10, 2025, and will continue for 20 days.", "Page 4 and footnote 8: the Midwest states are included (read as a page image)"),
    "LTR_2025_06_26": letter("2025-06-26", "2025-06/e15-rvp-governors-fuel-waiver-2025-0626.pdf", "June 30, 2025, E15 Reid Vapor Pressure Fuel Waiver",
        "This waiver is effective on June 30, 2025, and will continue for 20 days.", "Page 4 and footnote 8: the Midwest states are included (read as a page image)"),
    "LTR_2025_07_17": letter("2025-07-17", "2025-07/e15-rvp-governors-fuel-waiver-2025-0722.pdf", "July 20, 2025, E15 Reid Vapor Pressure Fuel Waiver",
        "This waiver is effective on July 20, 2025, and will continue for 20 days.", E15_LETTER_REF + "; the Midwest states are included"),
    "LTR_2025_08_07": letter("2025-08-07", "2025-08/e15-rvp-governors-fuel-waiver-2025-0807.pdf", "August 7, 2025, E15 Reid Vapor Pressure Fuel Waiver", None,
        "Pages 4 and 5, read as page images: effective August 9, 2025, for 20 days; the Midwest states are included"),
    "LTR_2025_08_27": letter("2025-08-27", "2025-08/e15-rvp-governors-fuel-waiver-2025-0827.pdf", "August 29, 2025, E15 Reid Vapor Pressure Fuel Waiver",
        "This waiver is effective on August 29, 2025, and will continue through September 15, 2025", E15_LETTER_REF + "; the Midwest states are included"),
    "LTR_2024_04_19": letter("2024-04-19", "2024-04/e15reidvaporpressure-fuelwaiver050124.pdf", "May 1, 2024, E15 Reid Vapor Pressure Fuel Waiver",
        "this waiver does not apply to reformulated gasoline (RFG) covered areas", E15_LETTER_REF),
    "LTR_2023_04_28": letter("2023-04-28", "2023-04/e15fuelwaiver-governors-042823_2.pdf", "May 1, 2023, E15 Reid Vapor Pressure Fuel Waiver",
        "this waiver does not apply to reformulated gasoline (RFG) covered areas", E15_LETTER_REF),
    "LTR_2022_04_29": letter("2022-04-29", "2022-04/nationwide-fuel-waiver-allowing-e15-gasoline.pdf", "Nationwide Fuel Waiver Allowing E15 Gasoline",
        "in areas within the contiguous United States where the 1 psi waiver applies", E15_LETTER_REF),

    # --- Regional supply waivers ------------------------------------------------------
    "LTR_2022_05_28": letter("2022-05-28", "2022-05/texasfuelwaiver052822.pdf", "Fuel waiver for 34 Texas counties after a Delek Tyler refinery outage",
        "with a Reid vapor pressure of no more than 9 psi (10.0 psi if the gasoline contains between 9% and 15% ethanol)"),
    "LTR_2022_08_27": letter("2022-08-27", "2022-08/fuelwaiver-illinois.pdf", "Fuel waiver for Illinois, Indiana, Michigan and Wisconsin after the bp Whiting fire",
        "with a Reid vapor pressure of no more than 11.5 psi (12.5 psi if the gasoline contains between 9% and 15% ethanol)"),
    "LTR_2023_04_20": letter("2023-04-20", "2023-04/fuelwaiver-florida.pdf", "Fuel waiver for South Florida after flooding in Broward County",
        "does not permit refiners to produce gasoline after May 1, 2023, that exceeds the applicable summer gasoline volatility standards"),
    "LTR_2023_08_28": letter("2023-08-28", "2023-08/elpasotx-fuelwaiver082823.pdf", "Fuel waiver for El Paso County, Texas, after two refinery outages",
        "in El Paso County with an RVP of no more than 9.0 psi (10.0 psi if the gasoline contains between 9% and 15% ethanol)"),
    "LTR_2023_08_30": letter("2023-08-30", "2023-08/florida-fuelwaiver083023.pdf", "Fuel waiver for Florida, Hurricane Idalia",
        "in Florida with an RVP of no more than 11.5 psi (12.5 psi if the gasoline contains between 9% and 15% ethanol)"),
    "LTR_2023_09_01": letter("2023-09-01", "2023-09/Fuel%20Waiver%20AZ%20AD.Sig_.9.1.23.pdf", "Fuel waiver for the Arizona CBG area after outages on the eastern supply route",
        "with an RVP of no more than 10 psi (11 psi if the gasoline contains between 9% and 10% ethanol)"),
    "LTR_2023_09_21": letter("2023-09-21", "2023-09/arizonasecondextension-fuelwaiver092123.pdf", "Fuel waiver for the Arizona CBG area, second extension",
        "will continue for 2 days through September 23, 2023"),
    "LTR_2024_04_25": letter("2024-04-25", "2024-04/arizonafuelwaiver-042524.pdf", "Fuel waiver for the Arizona CBG area after a western pipeline delay",
        "may sell and dispense CBG gasoline in the CBG covered area with an RVP of no more than 9.0 psi"),
    "LTR_2024_07_31": letter("2024-07-31", "2024-08/fuelwaiverjoliet_0.pdf", "Fuel waiver for Illinois, Indiana, Michigan and Wisconsin after the ExxonMobil Joliet outage",
        "with a Reid vapor pressure of no more than 9.0 psi (10.0 psi if the gasoline contains from 9% to 15% ethanol)"),
    "LTR_2024_08_13": letter("2024-08-13", "2024-08/jolietwaiverextension081324_0.pdf", "Joliet fuel waiver, first extension",
        "will continue for 20 days through September 1, 2024", "Footnote 1 lists the counties"),
    "LTR_2024_08_28": letter("2024-08-28", "2024-08/extensionofjolietfuelwaiver082824_0.pdf", "Joliet fuel waiver, second extension",
        "will continue through the end of the summer volatility control season on September 15, 2024", "Footnote 1 lists the counties"),
}

LII = "Legal Information Institute, Cornell Law School"
LII_REGS = "https://www.law.cornell.edu/regulations/"
AZ_LIST = "https://groups.google.com/a/azda.gov/g/FuelQuality/c/"
AZDA = "Arizona Department of Agriculture, Weights and Measures Services (public Fuel Quality list)"
AFDC = "U.S. Department of Energy, Alternative Fuels Data Center"
ERB = "https://www.in.gov/idem/legal/files/"
IDEM = "Indiana Department of Environmental Management"
PART_52 = "https://www.ecfr.gov/current/title-40/chapter-I/subchapter-C/part-52"
EMA = "Energy Marketers of America (trade association)"
EMA_PDF = "https://www.energymarketersofamerica.org/pdfs/2026-waivers/"
EMA_COPY = " (copy on the Energy Marketers of America site)"
WISCONSIN = "Wisconsin Department of Agriculture, Trade and Consumer Protection"
NIST = "National Institute of Standards and Technology"

SOURCES |= {
    # --- Texas ------------------------------------------------------------------------
    "TX_114_301": src(LII, "30 Tex. Admin. Code 114.301, Control Requirements for Reid Vapor Pressure", LII_REGS + "texas/30-Tex-Admin-Code-SS-114-301",
        "May 1 through October 1 of each year for all other affected facilities", ref="Subsections (a) and (b): 7.8 psi, from May 1, 2000"),
    "TX_114_309": src(LII, "30 Tex. Admin. Code 114.309, Affected Counties", LII_REGS + "texas/30-Tex-Admin-Code-SS-114-309", None,
        ref="County list as amended by 48 TexReg 7584, effective December 21, 2023: 89 counties"),
    "TX_115_252": src(LII, "30 Tex. Admin. Code 115.252, Control Requirements (El Paso area)", LII_REGS + "texas/30-Tex-Admin-Code-SS-115-252",
        "in the El Paso area with a Reid vapor pressure (RVP) greater than 7.0 pounds per square inch absolute (psia)",
        note="The same sentence also bars gasoline that does not meet EPA's RFG specifications. TCEQ and EPA describe only the 7.0 psi limit."),
    "TX_114_100": src(LII, "30 Tex. Admin. Code 114.100, Oxygenated Fuels", LII_REGS + "texas/30-Tex-Admin-Code-SS-114-100",
        "during the period of October 1 through March 31 of each year, unless the gasoline has a minimum oxygen content of 2.7% by weight"),
    "TCEQ_APR_2026": src("Texas Commission on Environmental Quality", "Enforcement discretion memorandum on low-RVP fuel, April 1, 2026",
        "https://www.tceq.texas.gov/downloads/rules/tceq-fuel-waiver-enforcement-discretion.pdf",
        "in 89 central and eastern Texas counties not exceed a maximum RVP of 7.8 psi from June 1 through October 1 of each year", date="2026-04-01"),
    "TCEQ_AUG_2026": src("Texas Commission on Environmental Quality", "Extension of enforcement discretion on low-RVP fuel, August 25, 2026",
        "https://www.tceq.texas.gov/downloads/rules/tceq-fuel-waiver-enforcement-discretion-august-2026.pdf",
        "for a period of 45 days following the expiration of the Federal Fuel Rule and Enforcement Waiver", date="2026-08-25"),
    "TDLR_AUG_2026": src("Texas Department of Licensing and Regulation", "Notice regarding enforcement discretion on RVP requirements",
        "https://www.tdlr.texas.gov/news/2026/08/28/tdlr-notice-regarding-enforcement-discretion-on-rvp-requirements-2/",
        "up to 10 psi, or 11 psi when blended with 9 to 15 percent ethanol from September 1", date="2026-08-28"),

    # --- New York, Maine, Vermont -----------------------------------------------------
    "NY_225_3": src(LII, "6 NYCRR 225-3.3, Prohibitions and requirements - volatility", LII_REGS + "new-york/6-NYCRR-225-3.3",
        "9.0 pounds per square inch (psi) as sampled and tested by methods acceptable to the commissioner, during the period May 1st through September 15th",
        ref="Subdivision (a): statewide, each year beginning 1989"),
    "NY_2026": src("Empire State Energy Association (trade association)", "NYS Maintaining 9.0psi RVP Summer Fuel Requirement",
        "https://eseany.org/member-letter/nys-maintaining-90psi-rvp-summer-fuel-requirement",
        "DEC will not exercise enforcement discretion at this time", date="2026-04",
        note="Reports guidance from the state environment department. No department page with the text was found."),
    "ME_CH119": src("Maine Department of Environmental Protection", "06-096 CMR Chapter 119, Motor Vehicle Fuel Volatility Limit, as amended September 14, 2023",
        "https://www1.maine.gov/sos/sites/maine.gov.sos/files/content/assets/096c119.docx",
        "no greater than 9.0 psi during the period from May 1 through September 15 of each calendar year", date="2023-09-14"),
    "ME_CH119_SIP": src(EPA, "Maine Chapter 119 as approved in the state plan", "https://www.epa.gov/system/files/documents/2021-12/me-ch119.pdf", None,
        ref="History note: effective September 21, 1988; the 7.8 psi southern limit last applied in the 2014 season"),
    "VT_EO_2026": src("State of Vermont", "Executive Order No. 10-52 (No. 03-26), May 12, 2026",
        "https://legislature.vermont.gov/statutes/section/03APPENDIX/010/00052",
        "limits the RVP of gasoline sold or supplied in Vermont to 9.0 PSI May 1 through September 15 of each year", date="2026-05-12"),
    "EPA_VT_SIP": src(EPA, "EPA Approved Regulations in the Vermont SIP", "https://www.epa.gov/sips-vt/epa-approved-regulations-vermont-sip", None,
        ref="Table of approved sections: section 5-253.6 does not appear", date="as of 2020-07-06"),

    # --- Michigan and Indiana ---------------------------------------------------------
    "MI_EO_2026": src("State of Michigan, Executive Office of the Governor", "Executive Order 2026-4, April 2, 2026",
        "https://www.legislature.mi.gov/documents/2025-2026/executiveorder/pdf/2026-EO-04.pdf",
        "This order temporarily suspends state-level RVP requirements applicable to the sale of gasoline in Michigan", date="2026-04-02"),
    "MI_SJ60": src("Michigan Senate", "Senate Journal No. 60, July 1, 2026 (Senate Concurrent Resolution 14)",
        "https://www.legislature.mi.gov/documents/2025-2026/journal/Senate/htm/2026-SJ-07-01-060.htm", "additional 77 days", date="2026-07-01"),
    "MI_HB6281": src("Michigan House of Representatives", "House Bill 6281, introduced August 27, 2026 (restates MCL 290.650d)",
        "https://www.legislature.mi.gov/documents/2025-2026/billintroduced/House/pdf/2026-HIB-6281.pdf", None,
        ref="Pages 3 to 5: 7.0 psi at dispensing facilities June 1 to September 15; 9.0 psi elsewhere; octane minimums", date="2026-08-27"),
    "IN_13_3_1": src(LII, "326 IAC 13-3-1, Applicability", LII_REGS + "indiana/326-IAC-13-3-1",
        "who supply gasoline for use in the Clark and Floyd Counties between May 1 and September 15 of each calendar year beginning in 1995"),
    "IN_13_3_5": src(LII, "326 IAC 13-3-5, Ethanol blended and reformulated gasoline", LII_REGS + "indiana/326-IAC-13-3-5",
        "Gasoline containing ethanol may exceed the seven and eight-tenths (7.8) RVP limit by no more than one (1) psi"),
    "IN_26_150": src(IDEM, "Interim final rule LSA 26-150, Low Reid Vapor Pressure Requirements", ERB + "rules_erb_20260615_26-150_final_rule.pdf",
        "Temporarily suspends rules at 326 IAC 13-3 concerning low Reid vapor pressure fuel requirements in Clark and Floyd counties.",
        ref="Expires August 14, 2027", date="2026-06-15"),
    "IN_26_150_ANALYSIS": src(IDEM, "Regulatory analysis for LSA 26-150", ERB + "rules_erb_20260615_26-150_reg_analysis.pdf",
        "the lone supplier of LRVP fuel, Marathon Petroleum Corporation", date="2026-06"),
    "IN_26_269": src(IDEM, "Rule information sheet for LSA 26-269, repeal of 326 IAC 13-3", ERB + "rules_erb_20261015_26-269_infosheet.pdf",
        "RFG has historically been the only type of summer fuel distributed to the Louisville, KY-IN area", date="2026-10-15"),
    "IN_26_269_AGENDA": src(IDEM, "Environmental Rules Board agenda, December 17, 2026", ERB + "rules_erb_20261217_agenda.pdf", None,
        ref="Item for LSA 26-269; the result was not posted when read", date="2026-12-17"),

    # --- California -------------------------------------------------------------------
    "CA_2260": src(LII, "13 CCR 2260, Definitions", LII_REGS + "california/13-CCR-2260",
        "petroleum-derived liquid which is intended to be, or is represented as, a product that will constitute California gasoline upon the addition of a specified type",
        ref="Subsections (a)(6.5) CARBOB and (a)(32.5) South Coast Area"),
    "CA_2262": src(LII, "13 CCR 2262, The California Reformulated Gasoline Phase 2 and Phase 3 Standards", LII_REGS + "california/13-CCR-2262", None,
        ref="Standards table and footnotes: flat, averaging and cap limits for Phase 3"),
    "CA_2262_4": src(LII, "13 CCR 2262.4, Compliance with the Standards for Reid Vapor Pressure", LII_REGS + "california/13-CCR-2262.4",
        "which exceeds the applicable cap limit for Reid vapor pressure within each of the air basins during the regulatory period",
        ref="Subsection (a)(2) for all sellers; subsection (b)(2) for producers and importers"),
    "CA_2262_5": src(LII, "13 CCR 2262.5, Compliance with the Standards for Oxygen Content", LII_REGS + "california/13-CCR-2262.5",
        "which has an ethanol content exceeding 10.0 percent by volume", ref="Winter minimum of 1.8 wt% oxygen in the South Coast Area and Imperial County"),
    "CA_2266_5": src(LII, "13 CCR 2266.5, Requirements Pertaining to CARBOB and Downstream Blending", LII_REGS + "california/13-CCR-2266.5", None,
        ref="Table of CARBOB cap limits, CaRFG3 column: RVP 5.99 psi"),
    "CA_BASINS": src(LII, "17 CCR 60100 to 60114, California air basins", LII_REGS + "california/17-CCR-60100", None,
        ref="Definitions of the 15 air basins by county; Kern and Sonoma are split between control-period groups"),
    "CARB_ADV_2026": src("California Air Resources Board (copy on the Monterey Bay Air Resources District site)", "Advisory on Reid vapor pressure, September 28, 2026",
        "https://www.mbard.org/files/28b8ada6e/2026+RVP+Advisory.pdf",
        "the RVP of summertime gasoline is generally restricted to a production or importation limit of about 7.0 pounds per square inch (psi)", date="2026-09-28"),
    "CA_AB30": src("Office of the Governor of California", "Governor signs bill expanding fuel options (AB 30)",
        "https://www.gov.ca.gov/2025/10/02/governor-newsom-signs-bill-expanding-fuel-options-to-cut-gas-prices/", None,
        ref="Announcement of AB 30, which opens the state to E15", date="2025-10-02"),
    "CA_SB795": src("Office of the Governor of California", "Governor signs bill expanding fuel options (SB 795)",
        "https://www.gov.ca.gov/2026/09/19/governor-newsom-signs-bill-expanding-fuel-options-to-help-californians-save-at-the-pump-amid-donald-trumps-gas-price-crisis/",
        None, ref="Announcement of SB 795", date="2026-09-19"),
    "CARB_E15": src("California Air Resources Board", "CARB adopts rules to support the use of E15 in California",
        "https://ww2.arb.ca.gov/news/carb-adopts-rules-support-use-e15-california", None, ref="Board vote of September 24, 2026", date="2026-09-24"),
    "CARB_E15_RULE": src("California Air Resources Board", "2026 California Reformulated Gasoline Regulations, rulemaking page",
        "https://ww2.arb.ca.gov/rulemaking/2026/california-reformulated-gasoline-regulations", None,
        ref="15-day notice of modified text posted December 3, 2026; comments closed December 18, 2026", date="2026-12-03"),

    # --- Arizona ----------------------------------------------------------------------
    "AZ_R3_7_751": src(LII, "Ariz. Admin. Code R3-7-751, Arizona CBG Requirements", LII_REGS + "arizona/Ariz-Admin-Code-SS-R3-7-751",
        "A gasoline-ethanol blend in the CBG-covered area is subject to the 1 psi vapor pressure waiver, as described in R3-7-708(D)(2), during April only.",
        ref="Subsection A.6, maximum vapor pressure by month; amended by 29 A.A.R. 442, effective March 5, 2023"),
    "AZ_R3_7_708": src(LII, "Ariz. Admin. Code R3-7-708, Gasoline-ethanol Blends", LII_REGS + "arizona/Ariz-Admin-Code-SS-R3-7-708",
        "no more than the maximum concentration of ethanol that is allowed for the 1.0 psi waiver to apply under federal law", ref="Subsection D"),
    "AZ_3_3433": src("Arizona State Legislature", "A.R.S. 3-3433, Standards for motor fuel; vapor pressure", "https://www.azleg.gov/ars/3/03433.htm",
        "shall be 7.0 pounds per square inch from and after May 31 through September 30 of each year", ref="Subsections D and F"),
    "AZ_3_3492": src("Arizona State Legislature", "A.R.S. 3-3492, Area A; sale of gasoline; oxygen content", "https://www.azleg.gov/ars/3/03492.htm", None,
        ref="At least 10% ethanol by volume, November 1 to March 31"),
    "AZ_3_3493": src("Arizona State Legislature", "A.R.S. 3-3493, Area A; sale of gasoline; standards", "https://www.azleg.gov/ars/3/03493.htm",
        "A gasoline that meets standards for federal phase II reformulated gasoline", ref="Subsections A and B: the two recipes and the winter rule"),
    "AZ_3_3495": src("Arizona State Legislature", "A.R.S. 3-3495, Area B; sale of gasoline; oxygen content", "https://www.azleg.gov/ars/3/03495.htm",
        "shall contain not less than 1.8 percent by weight of oxygen", ref="Subsection A: after September 30 through March 31"),
    "AZ_49_541": src("Arizona State Legislature", "A.R.S. 49-541, Definitions (Area A and Area B)", "https://www.azleg.gov/ars/49/00541.htm",
        "\"Area A\" means the area delineated as follows", ref="Township lists for Maricopa, Pinal and Yavapai Counties, and Area B in Pima County"),
    "AZDA_2026_03_25": src(AZDA, "Notice of March 25, 2026", AZ_LIST + "WiXWcZWkcZU",
        "conventional gasoline with an RVP of up to 9.0 psi (or 10.0 psi when blended with 9 to 15 percent ethanol)", date="2026-03-25"),
    "AZDA_2026_08_26": src(AZDA, "Notice of August 26, 2026", AZ_LIST + "ZifqXBGqiYg", "RVP) standard of 10.0 psi through September 17, 2026", date="2026-08-26"),
    "AZDA_2026_09_02": src(AZDA, "Notice of September 2, 2026 (second message in the thread)", AZ_LIST + "ZifqXBGqiYg",
        "Arizona has elected not to transition early.", date="2026-09-02"),
    "AZDA_2026_09_11": src(AZDA, "Notice of September 11, 2026 (third message in the thread)", AZ_LIST + "ZifqXBGqiYg",
        "Starting October 1, Arizona transitions to 10 psi for E0 (effectively 11 psi for gasoline blended with ethanol).", date="2026-09-11"),
    "AZDA_LIST": src(AZDA, "Fuel Quality list, index of notices", "https://groups.google.com/a/azda.gov/g/FuelQuality",
        "Arizona Fuel Enforcement Discretion Following EPA Waiver Extension",
        ref="Notices dated May 11, May 20, June 10, June 29, July 17 and August 6, 2026 (titles read, not the full text)"),
    "AZDA_2026_10_02": src(AZDA, "Notice of October 2, 2026", AZ_LIST + "OW6hfz8JEuc", None, ref="October 8 to 27, 2026: 10 psi, 11 psi with ethanol", date="2026-10-02"),
    "AZDA_2026_10_22": src(AZDA, "Notice of October 22, 2026", AZ_LIST + "QWZry53PLwA", None,
        ref="October 28 to 31: 10 (11) psi; November 1 to 16: 11.5 (12.5) psi", date="2026-10-22"),
    "AZDA_2026_11_12": src(AZDA, "Notice of November 12, 2026", AZ_LIST + "UPbA5_R55QU", None,
        ref="November 17 to 30: 11.5 (12.5) psi; December 1 to 6: 13.5 (14.5) psi", date="2026-11-12"),
    "AZDA_2026_12_04": src(AZDA, "Notice of December 4, 2026, with a correction the same week", AZ_LIST + "J4EDfaOTu4A", None,
        ref="December 7 to 26: 13.5 (14.5) psi", date="2026-12-04"),
    "AZDA_2026_12_22": src(AZDA, "Notice of December 22, 2026", AZ_LIST + "MtDhhJo1rAc",
        "Arizona continues to allow gasoline up to 13.5 psi for E0 (effectively 14.5 psi for gasoline blended with ethanol)", date="2026-12-22"),

    # --- Nevada, Georgia, Maryland, Virginia ------------------------------------------
    "NV_590_065": src(LII, "Nev. Admin. Code 590.065, Gasoline and blends: vapor pressure", LII_REGS + "nevada/NAC-590-065",
        "sold in Clark County between October 1 and the following March 31 must not exceed a vapor pressure of 13.5 pounds per square inch."),
    "GA_40_20": src(LII, "Ga. Comp. R. & Regs. 40-20-1-.01, Standards for petroleum products", LII_REGS + "georgia/Ga-Comp-R-Regs-R-40-20-1-.01",
        "Volatility Requirements for Classes", ref="Tables of vapor pressure by class and of classes by month",
        note="The copy read was last amended March 22, 2020. Georgia proposed changes in November 2025; adoption was not confirmed."),
    "GA_NOTICE_2025": src("Georgia Department of Agriculture", "Notice of intent to consider the adoption of amendments: standards for petroleum products",
        "https://agr.georgia.gov/legal/notice-intent-consider-adoption-amendments-rules-relating-standards-petroleum-products-0",
        "permissible vapor pressure increases provided by the U.S. Environmental Protection Agency may be applied",
        ref="Proposed text for rule 40-20-1-.01(b); hearing on December 3, 2025", date="2025-11-05"),
    "GA_AUG_2026": src("Georgia Department of Agriculture", "Acknowledgement of EPA's August 20, 2026 waiver",
        "https://agr.georgia.gov/sites/default/files/documents/commissioner/gda-ackowledgement-8-21-2026.pdf",
        "Georgia waives summer low-volatility fuel requirements to permit the immediate distribution and sale of winter grade gasoline", date="2026-08-25"),
    "MD_COMAR": src(LII, "COMAR 03.03.05.01-1, Specifications for Gasoline", LII_REGS + "maryland/COMAR-03-03-05-01-1",
        "(15.0 psi) during the months of January, February, and December", ref="Vapor pressure and vapor-liquid tables by month; amended effective March 3, 2025"),
    "MD_COMAR_DEF": src(LII, "COMAR 03.03.05.01, Definitions", LII_REGS + "maryland/COMAR-03-03-05-01",
        "means gasoline which contains at least 9 percent by volume ethanol, excluding denaturants", ref="Definition 6, ethanol blend; definitions 28 and 29, the two RFG regions"),
    "VA_425_20": src("Virginia Law, Virginia Administrative Code", "2VAC5-425, Regulations for the Enforcement of the Virginia Gasoline and Motor Fuel Law",
        "https://law.lis.virginia.gov/admincodefull/title2/agency5/chapter425/",
        "for volatility class E, the maximum vapor pressure shall not exceed ASTM D4814-24a limits by more than 0.5 psi", ref="Section 20"),

    # --- State pressure limits that RFG hides in a normal summer ----------------------
    "NJ_25_3": src(LII, "N.J. Admin. Code 7:27-25.3, General provisions (gasoline volatility)", LII_REGS + "new-jersey/N-J-A-C-7-27-25-3",
        "during the RVP control period each year, starting in 1989, gasoline having a RVP greater than 9.0 pounds per square inch",
        ref="Paragraphs (a) to (c): refiners from May 1, 1989; stations are exempt in May"),
    "NJ_25_1": src(LII, "N.J. Admin. Code 7:27-25.1, Definitions", LII_REGS + "new-jersey/N-J-A-C-7-27-25-1",
        "means the period from May 1 through and including September 15 of each year",
        ref="Also: the control area is the whole state, and gasoline includes blends of petroleum distillate and oxygenate"),
    "ECFR_52_NJ": src(GPO, "40 CFR 52.1570, New Jersey plan: Title 7, Chapter 27, Subchapter 25", ECFR_XML, None,
        ref="Table of approved regulations: state date 2008-12-29, approved 2010-12-22 (75 FR 80340)", date=ECFR_DATE, human_url=PART_52),
    "CT_174_20": src(EPA, "Regulations of Connecticut State Agencies 22a-174-20, as approved in the state plan",
        "https://www.epa.gov/system/files/documents/2025-06/22a-174-20.pdf",
        "shall not offer for sale, sell or deliver to any dispensing facility in Connecticut gasoline with a Reid Vapor Pressure in excess of 9.0",
        ref="Subsection (a)(11): gasoline storage tank farms, May 1 to September 15"),
    "ECFR_52_CT": src(GPO, "40 CFR 52.385 and 52.388, Connecticut plan: section 22a-174-20", ECFR_XML,
        "limiting the volatility of gasoline from May 1 through September 15, beginning 1989 and continuing every year thereafter",
        ref="52.388(c)(50): in 1989 the season began on June 30. Latest approval 2024-07-08 (89 FR 55888)", date=ECFR_DATE, human_url=PART_52),
    "CT_2020": src("State of Connecticut, environmental and consumer protection departments", "Joint waiver of Reid vapor pressure rules, March 27, 2020",
        "https://portal.ct.gov/-/media/deep/air/fuel_waivers/deep_rvp_waiver.pdf",
        "we are issuing a waiver from the RVP requirements referenced in Section 22a-174-20(a)(11) until June 1, 2020", date="2020-03-27"),
    "CT_14_327D": src(LII, "Conn. Agencies Regs. 14-327d-2, Standard specifications of motor fuel", LII_REGS + "connecticut/Regs-Conn-State-Agencies-SS-14-327d-2",
        "A vapor pressure test tolerance not exceeding one (1.0) pound per square inch may be allowed for gasoline-oxygenate blends",
        ref="It takes its seasonal limit from the air rule, 22a-174-20"),
    "RI_PART_11": src("Rhode Island Department of State", "250-RICR-120-05-11, Petroleum Liquids Marketing and Storage", "https://rules.sos.ri.gov/regulations/part/250-120-05-11",
        "a gasoline-ethanol blend containing at least nine percent (9%) ethanol which has a Reid Vapor Pressure greater than ten (10.0) pounds per square inch",
        ref="Section 11.9: 9.0 psi, or 10.0 psi with at least 9% ethanol, May 1 to September 15; text in effect from October 14, 2024"),
    "ECFR_52_RI": src(GPO, "40 CFR 52.2070 and 52.2087, Rhode Island plan: Air Pollution Control Regulation 11", ECFR_XML, None,
        ref="Table row approved 2025-11-20 (90 FR 52241); 52.2087(c)(33): a summer limit since June 30, 1989", date=ECFR_DATE, human_url=PART_52),
    "RI_2026": src("Rhode Island Department of Environmental Management" + EMA_COPY, "Order regarding RIGL 31-37-7.1 and 250-RICR-120-05-11, April 28, 2026",
        EMA_PDF + "rhodeisland-waiver.pdf", None, date="2026-04-28",
        ref="Scanned order: the ASTM class D-4 requirement is waived and class E-5 pressure extended for E10 through mid-May; in effect through May 20, 2026"),
    "MA_2015": src("Massachusetts Department of Environmental Protection", "Fact sheet on the revised Stage I and II regulation, January 2015",
        "https://www.mass.gov/doc/fact-sheet-january-2015-revised-stage-i-ii-regulation/download", "deleted regulations regarding gasoline Reid vapor pressure", date="2015-01"),
    "STILLWATER_2026": src("Stillwater Associates (consultant)", "Summertime low-RVP gasoline: has a great idea run its course?",
        "https://stillwaterassociates.com/summertime-low-rvp-gasoline-has-a-great-idea-run-its-course/",
        "New York, New Jersey, and Connecticut kept their own standards in place for the summer of 2026 rather than matching the federal waiver", date="2026-11-16",
        note="The article credits another consultant, whose own page needs a login. It also says that New York City and Hartford did not relax, and that Baltimore and Washington did."),
    "EMA_LIST_2026": src(EMA, "2026 State Fuel Volatility Waivers", "https://www.energymarketersofamerica.org/industry-resources/member-services/2026-state-fuel-volatility-waivers/", None,
        ref="List of state documents, last changed April 30, 2026. It links documents for 11 states and none for New York, New Jersey, Connecticut or Maine", date="2026-04-30"),
    "MD_2026": src("Comptroller of Maryland", "Tax alert: Maryland gasoline volatility requirements, enforcement discretion", "https://www.marylandcomptroller.gov/legal-library/ta-05-06-2026.html",
        "allow the distribution and sale of gasoline with an RVP of 9.0 psi (10.0 psi when blended with 10% ethanol)", date="2026-05-01",
        ref="Also: applies only to blends with 9 to 10% ethanol; some suppliers had stopped serving Maryland customers"),

    # --- State fuel quality rules on ethanol blends -----------------------------------
    "HB130_2016": src(NIST, "Handbook 130, 2016 edition, engine fuels regulation", "https://nvlpubs.nist.gov/nistpubs/hb/2016/NIST.HB.130-2016.pdf",
        "1.0 psi for blends containing 9 to 10 volume percent ethanol from June 1 through September 15", ref="Section 2.1.2, gasoline-ethanol blends"),
    "HB130_2026": src(NIST, "Handbook 130, 2026 edition, engine fuels regulation", "https://nvlpubs.nist.gov/nistpubs/hb/2025/NIST.HB.130-2026.pdf",
        "limits by more than 1.0 psi for blends from June 1 through September 15 as allowed by EPA", ref="Section 2.1.2, which points to 40 CFR 1090.215(b)"),
    "IL_850_60": src(LII, "Ill. Admin. Code tit. 8, 850.60, ASTM Standards", LII_REGS + "illinois/Ill-Admin-Code-tit-8-SS-850.60",
        "the Department expressly rejects the May 1, 2016 expiration of the vapor pressure exceptions in Section 2.1.2 of Handbook 130",
        ref="Paragraph (c): adopts Handbook 130, 2016 edition, and no later one; effective 2016-09-16"),
    "IL_2026": src("Illinois Department of Agriculture" + EMA_COPY, "Memo on EPA's 2026 emergency E15 fuel waiver, March 26, 2026", EMA_PDF + "illinois-waiver.pdf",
        "will honor any future RVP waivers for 2026 authorized by the USEPA", date="2026-03-26"),
    "UT_R70": src(LII, "Utah Admin. Code R70-940-2, Standards", LII_REGS + "utah/Utah-Admin-Code-R70-940-2",
        "gasoline-ethanol blends contain nine to ten volume percent ethanol from June 1st through Sept 15th", ref="Paragraph (b); effective 2018-02-22"),
    "UT_2026": src("Utah Department of Agriculture and Food" + EMA_COPY, "Summer Fuel Volatility Waiver for Utah, April 2, 2026", EMA_PDF + "utah-waiver.pdf", None, date="2026-04-02",
        ref="Scanned letter: EPA's March 25 waiver applies across Utah; classes B, C and D may go to terminals through May 20, 2026, then only class A"),
    "WA_16_662": src(LII, "Wash. Admin. Code 16-662-115, Modifications to NIST Handbook 130", LII_REGS + "washington/WAC-16-662-115",
        "Only 9 to 10 volume percent ethanol blends from June 1 through September 15", ref="Section 2.1.2.1; effective 2016-10-22"),
    "CO_1101": src(LII, "7 CCR 1101-14-1.5-4, Product Quality", LII_REGS + "colorado/7-CCR-1101-14-1.5-4",
        "if the ethanol is blended at nine percent or higher but not exceeding ten percent, the blend may exceed", ref="Paragraph (b); effective 2025-01-01"),
    "AL_80_1_16": src(LII, "Ala. Admin. Code r. 80-1-16-.03, Minimum Standards For Gasoline", LII_REGS + "alabama/Ala-Admin-Code-r-80-1-16-.03",
        "Blends of 9-10% ethanol and gasoline will be granted an additional 1.0 PSI tolerance for vapor pressure", ref="Tables 1 and 2 and the monthly schedule; effective 2008-03-26"),
    "AL_2026": src("Alabama Department of Environmental Management" + EMA_COPY, "Letter on EPA's fuel waivers, April 16, 2026", EMA_PDF + "alabama-waiver.pdf", None, date="2026-04-16",
        ref="Scanned letter: the state has no summer or winter pressure or ethanol requirement of its own and defers to EPA"),
    "MO_90_30": src(LII, "2 CSR 90-30.040, Quality Standards for Motor Fuels", LII_REGS + "missouri/2-CSR-90-30-040",
        "from September 16 through May 31 for retailers and wholesale purchaser-consumers and September 16 through April 30 for refineries, importers, pipelines, and terminals",
        ref="Tolerance for blends of 1 to 15% ethanol; effective 2025-04-30, to match EPA's removal of the summer allowance"),
    "MO_2026": src("Missouri Department of Agriculture", "Weights and Measures alerts, statement of August 24, 2026", "https://agriculture.mo.gov/weights/alerts/",
        "follows EPA vapor pressure control regulations for the period of May 1 through September 15 each year", date="2026-08-24"),
    "IA_214A": src("Iowa Legislature", "Iowa Code 2027, section 214A.2, Tests and standards", "https://www.legis.iowa.gov/docs/code/214A.2.pdf",
        "For the period beginning on September 16 and ending on May 31 of each year, the state grants a waiver of one pound", ref="Subsection 3(b)(3)"),
    "IA_2022_ACT": src("Iowa Legislature", "2022 Iowa Acts, chapter 1152, section 14", "https://www.legis.iowa.gov/docs/publications/iactc/89.2/CH1152.pdf", None, date="2022-06-21",
        ref="Strikes the clause on 9 to 10% ethanol from June 1 to September 15. It is in the 2022 code and gone from the 2023 code"),
    "IA_85_20": src("Iowa Legislature", "Iowa Administrative Code 21, chapter 85, rule 85.20", "https://www.legis.iowa.gov/docs/iac/chapter/21.85.pdf",
        "For the month of March, the volatility class shall be E-5 or D-4 for gasoline or ethanol blended gasoline.", date="2025-02-12"),
    "WI_94_210": src("Wisconsin State Legislature", "Wis. Admin. Code ATCP 94.200 to 94.215, gasoline and E15", "https://docs.legis.wisconsin.gov/code/admin_code/atcp/090/94/II/210",
        "for blends containing one or more percent by volume ethanol for volatility classes A, B, C, D, and E from September 16 through May 31",
        ref="94.210(3) for blends up to 10%, 94.215(2) for E15; effective 2024-03-01"),
    "WI_94_FINAL": src(WISCONSIN, "Final rule and response to comments, ATCP 94", "https://datcp.wi.gov/Documents2/ATCP94FinalRule.pdf", None, date="2023-01",
        ref="Response to comments: the department planned to adopt the summer allowance through NIST Handbook 130 under ATCP 94.200"),
    "WI_2024": src(WISCONSIN, "Guidance on RVP relief for summer-grade fuels, April 23, 2024", "https://datcp.wi.gov/Documents2/2024SummerRVPReliefGuidanceDocument.pdf",
        "Gasoline containing between 9% and 15% denatured anhydrous ethanol may exceed the applicable RVP", date="2024-04-23"),
    "WI_2025": src(WISCONSIN, "Guidance on EPA's fuel waiver, April 28, 2025", "https://datcp.wi.gov/Documents2/2025SummerRVPGuidanceDocument.pdf",
        "Conventional gasoline containing between 9% and 15% denatured anhydrous ethanol may exceed the", date="2025-04-28"),
    "WI_2026_03": src(WISCONSIN, "Guidance on EPA's fuel waiver, March 25, 2026", "https://datcp.wi.gov/Documents2/2026SummerRVPGuidanceDocument.pdf",
        "may exceed the applicable RVP standard by 1 psi, not to exceed 10 psi", date="2026-03-25"),
    "WI_2026_08": src(WISCONSIN, "Guidance on EPA's fuel waiver and winter gasoline, August 25, 2026", "https://datcp.wi.gov/Documents2/2026WinterFuelTransitionGuidanceDocument.pdf",
        "On September 1, 2026, wintertime volatility limits take effect.", date="2026-08-25"),
    "FL_5J21": src(LII, "Fla. Admin. Code R. 5J-21.001, Standards", LII_REGS + "florida/Fla-Admin-Code-Ann-R-5J-21-001",
        "are entitled to the permissible increases provided by the Environmental Protection Agency (EPA) and outlined in ASTM International Designation D4814-24",
        ref="Paragraph (1)(a)1; effective 2024-09-02"),
    "FL_5JER26": src("Florida Department of Agriculture and Consumer Services" + EMA_COPY, "Emergency rule 5JER26-2, Volatility Standards for Gasoline", EMA_PDF + "florida-waiver.pdf",
        "gasoline containing at least nine (9) percent and up to and including fifteen (15) percent ethanol by volume", date="2026-05-01",
        ref="1.0 psi above the ASTM class; for 90 days, or until EPA's waiver ends if that is sooner"),
    "TN_0080": src(LII, "Tenn. Comp. R. & Regs. 0080-05-12-.02, Standard Specifications", LII_REGS + "tennessee/Tenn-Comp-R-Regs-0080-05-12-.02",
        "1.0 psi for blends containing 9 to 10 volume percent ethanol from June 1 through September 15", ref="Paragraph (1)(b), items 1 to 4; effective 2020-06-03"),
    "NC_42_0201": src(LII, "02 N.C. Admin. Code 42 .0201, Standard Specifications", LII_REGS + "north-carolina/02-N-C-Admin-Code-42-0201",
        "a vapor pressure tolerance not exceeding one pound per square inch (1 psi) for ethanol blends of 9 percent to 15 percent by volume", ref="Amended 2021-03-01"),
    "OR_603_027": src(LII, "Or. Admin. Code 603-027-0420, Standard Fuel Specifications", LII_REGS + "oregon/Or-Admin-Code-SS-603-027-0420",
        "Blends of gasoline and ethanol shall not exceed the D4814 vapor pressure standard by more than 1.0 psi.",
        ref="The next paragraph requires 40 CFR 1090.215. The 10% ethanol rule, which 9.2% meets, is in the same section"),
    "SD_20_15": src("South Dakota Legislature", "ARSD 20:15:06:01, Conformity with national standards", "https://sdlegislature.gov/api/Rules/20:15:06:01.html",
        "a vapor pressure waiver not exceeding one pound per square inch is allowed during all months", ref="Also gives the volatility class for September 16 to April; effective 2024-11-11"),
    "MN_239_761": src("Minnesota Office of the Revisor of Statutes", "Minn. Stat. 239.761, petroleum product specifications", "https://www.revisor.mn.gov/statutes/cite/239.761",
        "comply with the volatility requirements in Code of Federal Regulations, title 40, part 1090", ref="Subdivision 4(b)(1), gasoline blended with ethanol"),
    "PA_2026": src("Pennsylvania Department of Agriculture (copy on a Pennsylvania trade association site)", "Temporary enforcement guidance, effective May 1, 2026",
        "https://papetroleum.org/wp-content/uploads/2026/05/PA-RVP-Temporary-Enforcement-Guidance-1-MAY-2026-v1.1.pdf",
        "unless and until the federal waiver is rescinded, discontinued, expires or made inoperative by operation of law", date="2026-05-01",
        ref="It also says that state law makes fuel meet EPA's volatility rules and NIST Handbook 130 (3 Pa.C.S. 4187.4)"),
    "VA_2026": src("Virginia Department of Agriculture and Consumer Services", "Memo on EPA's national fuel waiver and enforcement discretion, April 24, 2026",
        "https://files.constantcontact.com/37bc7407001/6436a9d7-260e-463b-b737-883cdd62d3ec.pdf",
        "to allow the distribution and sale of gasoline in line with the EPA waiver issued on March 25, 2026", date="2026-04-24", ref="In effect to September 15, 2026, or until EPA's waiver ends"),
    "VA_ASSOC_2026": src("Virginia fuel marketers' trade association (VPCMA)", "Member update, August 28, 2026", "https://vpcga.memberclicks.net/assets/Updates/2026/08-28-2026%20Update.pdf",
        "inform us that their April 26, 2026 memorandum found here will remain in force", date="2026-08-28"),

    # --- State ethanol rules ----------------------------------------------------------
    "MN_239_791": src("Minnesota Office of the Revisor of Statutes", "Minn. Stat. 239.791, Oxygenated Gasoline",
        "https://www.revisor.mn.gov/statutes/cite/239.791",
        "not less than 9.2 percent by volume and not more than 10.0 percent by volume", ref="Subdivisions 1 and 2a"),
    "AFDC_6093": src(AFDC, "Minnesota: Biofuel Blend Specifications", "https://afdc.energy.gov/laws/6093",
        "All gasoline sold or offered for sale in Minnesota must contain at least: 10% corn-based ethanol by volume"),
    "AFDC_6083": src(AFDC, "Missouri: Ethanol Blend Requirement", "https://afdc.energy.gov/laws/6083",
        "All gasoline offered for sale at retail stations within the state must contain 10% ethanol (E10)."),
    "AFDC_6274": src(AFDC, "Oregon: Renewable Fuels Mandate", "https://afdc.energy.gov/laws/6274",
        "All gasoline sold in the state must be blended with at least 10% ethanol (E10)."),
    "AFDC_12998": src(AFDC, "Iowa: Retail E15 Access Requirements", "https://afdc.energy.gov/laws/12998",
        "Beginning January 1, 2026, retail gasoline fueling stations must advertise and sell E15 from at least one gasoline dispenser."),
    "AFDC_13279": src(AFDC, "Nebraska: Retail E15 Access Requirements", "https://afdc.energy.gov/laws/13279",
        "must advertise and sell E15 from at least 50% of gasoline dispensers"),
    "AFDC_6168": src(AFDC, "Montana: ethanol blend requirement (repealed)", "https://afdc.energy.gov/laws/6168", None, ref="Repeal note"),
    "AFDC_6080": src(AFDC, "Hawaii: ethanol blend requirement (repealed)", "https://afdc.energy.gov/laws/6080",
        "repealed effective December 31, 2015"),
    "AFDC_6477": src(AFDC, "North Carolina: Ethanol Blend Requirement", "https://afdc.energy.gov/laws/6477",
        "must offer fuel that is not pre-blended with fuel alcohol but that is suitable for future blending"),
    "AFDC_11042": src(AFDC, "Maine: Prohibition of the Sale of Ethanol-Blended Gasoline", "https://afdc.energy.gov/laws/11042",
        "the prohibition does not take effect until at least two of the six New England states have enacted laws"),

    # --- Definitions ------------------------------------------------------------------
    "EIA_GLOSS_R": src("U.S. Energy Information Administration", "Glossary, letter R", "https://www.eia.gov/tools/glossary/index.php?id=R",
        "Motor gasoline blending components intended for blending with oxygenates to produce finished reformulated gasoline.",
        ref="Entries for RBOB, reformulated gasoline and regular gasoline"),
    "EIA_GLOSS_C": src("U.S. Energy Information Administration", "Glossary, letter C", "https://www.eia.gov/tools/glossary/index.php?id=C",
        "Motor gasoline blending components intended for blending with oxygenates to produce finished conventional motor gasoline.",
        ref="Entries for CBOB and conventional gasoline"),
    "EIA_GLOSS_G": src("U.S. Energy Information Administration", "Glossary, letter G", "https://www.eia.gov/tools/glossary/index.php?id=G",
        "Non-certified Foreign Refinery gasoline classified by an importer as blendstock", ref="Entry for GTAB"),
    "EIA_GLOSS_O": src("U.S. Energy Information Administration", "Glossary, letter O", "https://www.eia.gov/tools/glossary/index.php?id=O", None,
        ref="Entry for octane rating, with the classes regular, midgrade and premium"),
    "EIA_GLOSS_M": src("U.S. Energy Information Administration", "Glossary, letter M", "https://www.eia.gov/tools/glossary/index.php?id=M",
        "greater than or equal to 88 and less than or equal to 90", ref="Entry for midgrade gasoline"),
    "EIA_OCTANE": src("U.S. Energy Information Administration", "Gasoline explained: octane in depth",
        "https://www.eia.gov/energyexplained/gasoline/octane-in-depth.php", None, ref="Usual retail grades: regular 87, midgrade 89-90, premium 91-94"),
    "FTC_306": src(LII, "16 CFR 306.0, Definitions (Federal Trade Commission octane rule)", "https://www.law.cornell.edu/cfr/text/16/306.0",
        "dividing by 2 the sum of the research octane number plus the motor octane number"),
    "CENSUS_2020": src("U.S. Census Bureau", "2020 national county file, codes and names", CENSUS_URL, None,
        ref="STATEFP and COUNTYFP columns; the list every FIPS code was checked against",
        note="Connecticut appears with its eight former counties. Its nine planning regions carry other codes."),
}

BPL_DOCS = "https://www.buckeye.com/wp-content/uploads/"
EXPL_DOCS = "https://www.expl.com/wp-content/uploads/"
OKE_DOCS = "https://edge.sitecorecloud.io/oneokinc1-oneok-prod-d654/media/Files/Magellan/Pipeline-Product-Specs/"
KM_SPEC = "https://www.kindermorgan.com/item/Specs/Specification%20Manual/"
BPL_INDEX = "https://www.buckeye.com/customers/shipper-information-notebook"
EXPL_INDEX = "https://www.expl.com/shipping/"
OKE_INDEX = "https://www.oneok.com/customers/rpco/product-specs"
KM_INDEX = "https://www.kindermorgan.com/Operations/Products/Pacific-Ops-Spec-Manual"
BUCKEYE = "Buckeye Partners, L.P."
EXPLORER = "Explorer Pipeline Company"
ONEOK = "ONEOK (former Magellan refined products system)"
KM_PACIFIC = "Kinder Morgan Pacific Region (SFPP and Calnev)"

SOURCES |= {
    # --- Buckeye ----------------------------------------------------------------------
    "BPL_63": src(BUCKEYE, "Shipper Information Notebook, Section 6.3, Fungible Product Grade Specifications, effective September 15, 2026",
        BPL_DOCS + "2026/09/Section-6.3-Fungible-Product-Grade-Specifications-National-Fuel-Waiver-091526.pdf",
        "Temporary change in response to the 2026 National Fuel Waiver. Will revert back to 7.4 upon expiration of the waiver.",
        ref="Tables for CBOB, premium CBOB and RBOB, with notes A, B and 11", date="2026-09-15", human_url=BPL_INDEX),
    "BPL_EAST_2027": src(BUCKEYE, "2027 East RVP Calendars", BPL_DOCS + "2026/11/2027-East-RVP-Calendars-1-1.pdf",
        "Grade 308 and Grade 307 have an 8.8 RVP max for March and April.", ref="One calendar per line segment", human_url=BPL_INDEX),
    "BPL_MIDWEST_2027": src(BUCKEYE, "2027 Midwest RVP Calendars", BPL_DOCS + "2026/11/2027-Midwest-RVP-Calendars.pdf",
        "337/338 destined for Detroit area only", ref="Neat pressure row: 9.0 for grades 307 and 308, 6.8 for grades 337 and 338", human_url=BPL_INDEX),
    "BPL_MIDWEST_2026": src(BUCKEYE, "2026 Midwest RVP Calendars, version 2", BPL_DOCS + "2026/03/2026-Midwest-RVP-Calendars-v2.pdf",
        "Calendar may be revised subsequent to 1 psi RVP waiver removal in IL, IA, MN, MO, NE, OH, SD and WI", date="2026-02-17", human_url=BPL_INDEX),
    "BPL_2025_SLIDES": src(BUCKEYE, "2025 quality conference slides: RVP phase-down", BPL_DOCS + "2025/10/MQC-Conference-Presentation-2025-RVP-Phase-Down.pdf",
        "Midwest 1-psi Waiver Removal", ref="Slide of challenges in the spring 2025 turn: 'more difficult turn to 7.8 vs. 9.0'", human_url=BPL_INDEX),
    "BPL_COLONIAL": src(BUCKEYE, "Colonial to Buckeye Pipe Line Product Compatibility Table, October 15, 2025",
        BPL_DOCS + "2025/10/BPLColGradeCompatibilityTool101525.pdf", "CPL has discontinued A1, D1, M1, V1, and H2 & F2.",
        ref="Whole table, read as a page image; transfers at Linden, Paulsboro and Booth", date="2025-10-15", human_url=BPL_INDEX,
        note="Buckeye's description of Colonial's grades. It is not Colonial's own specification."),

    # --- Explorer ---------------------------------------------------------------------
    "EXPL_RVP": src(EXPLORER, "Fungible Gasoline Vapor Pressure Schedule, revised August 31, 2026", EXPL_DOCS + "2026/08/2026RVPVaporPressureSchedule0831.pdf",
        "Subject to the EPA waiver and extensions", ref="Schedule by cycle for Houston and Dallas, St. Louis, and Hammond and Griffith",
        date="2026-08-31", human_url=EXPL_INDEX),
    "EXPL_CODES": src(EXPLORER, "Product Codes, October 30, 2026", EXPL_DOCS + "2026/10/ProductCodesver103026.pdf",
        "according to EPA waivers issued starting March 25, 2026 and while subsequent waivers are in effect", date="2026-10-30", human_url=EXPL_INDEX),
    "EXPL_SEC3": src(EXPLORER, "Shipper Manual, Section 3, Product Specifications, November 1, 2026", EXPL_DOCS + "2026/10/Sec3ProductSpecificationsVer110126.pdf",
        "DISTILLATION AND VOLATILITY REQUIREMENTS AFTER BLENDING WITH 10% ETHANOL", ref="Section 3.3", date="2026-11-01", human_url=EXPL_INDEX),

    # --- ONEOK ------------------------------------------------------------------------
    "OKE_V78": src(ONEOK, "V78 Grade Seasonal Volatility Schedule, revised February 3, 2026", OKE_DOCS + "V78-Grade-Seasonal-Volatility-Schedule.pdf",
        "All specifications are based on the base or neat gasoline", ref="Neat vapor pressure by origin and month", date="2026-02-03", human_url=OKE_INDEX),
    "OKE_V": src(ONEOK, "V Grade Seasonal Volatility Schedule, revised September 1, 2025", OKE_DOCS + "V-Grade-Seasonal-Volatility-Schedule-09012025v2.pdf?sc_lang=en",
        None, ref="Vapor pressure and class by origin and month", date="2025-09-01", human_url=OKE_INDEX),
    "OKE_V66": src(ONEOK, "V66 Grade Seasonal Volatility Schedule, revised May 1, 2024",
        OKE_DOCS + "05012024-V66-Grade-Seasonal-Volatility-Schedule.pdf?sc_lang=en", None, ref="Texas origin: 6.60 psi, April 1 to September 30",
        date="2024-05-01", human_url=OKE_INDEX),
    "OKE_V3S": src(ONEOK, "V3 and V3S Grade Seasonal Volatility Schedule, revised September 1, 2025",
        OKE_DOCS + "V3-V3S-Grade-Seasonal-Volatility-Schedule-09012025.pdf", None, ref="V3S, El Paso origin: 5.70 psi, March 16 to September 30",
        date="2025-09-01", human_url=OKE_INDEX),
    "OKE_NR": src(ONEOK, "NR Grade Seasonal Volatility Schedule, revised December 15, 2026", OKE_DOCS + "NR-Grade-Seasonal-Volatility-Schedule.pdf",
        "Denotes 10% ethanol blend max and unblended value will be reported", date="2026-12-15", human_url=OKE_INDEX),
    "OKE_VRM": src(ONEOK, "VRM Grade Seasonal Volatility Schedule, revised November 11, 2026", OKE_DOCS + "VRM-Grade-Seasonal-Volatility-Schedule.pdf",
        "Denotes 10% ethanol blend max and unblended value will be reported", ref="85 octane RBOB for the Rocky Mountain system", date="2026-11-11", human_url=OKE_INDEX),
    "OKE_AZ": src(ONEOK, "AZ6, AZ9, NZ6 and NZ9 Grade Seasonal Volatility Schedule, revised March 30, 2026",
        OKE_DOCS + "AZ6-AZ9-NZ6-NZ9-Grade-Seasonal-Volatility-Schedule.pdf",
        "Value is the max vapor pressure on hand blend when blended with 10 percent denatured fuel ethanol.", date="2026-03-30", human_url=OKE_INDEX),
    "OKE_CLASSES": src(ONEOK, "Seasonal Gasoline Volatility Classes, revised November 11, 2024",
        OKE_DOCS + "Product-Volatility/SEASONAL-GASOLINE-VOLATILITY-CLASSES-01182024.pdf", None, ref="Table of vapor pressure, distillation and vapor lock classes",
        date="2024-11-11", human_url=OKE_INDEX),
    "OKE_V1": src(ONEOK, "V1 Grade Seasonal Volatility Schedule, revised November 11, 2026", OKE_DOCS + "V1-Grade-Seasonal-Volatility-Schedule-05012024v3.pdf",
        None, ref="Vapor pressure and class for Colorado, Kansas and Wyoming origins", date="2026-11-11", human_url=OKE_INDEX),
    "OKE_AVAIL": src(ONEOK, "Product Availability, Summer RVP, effective February 25, 2025",
        "https://edge.sitecorecloud.io/oneokinc1-oneok-prod-d654/media/ONEOK/Customers/RPCO/RefinedProducts/Product-Availability---Summer-RVP.pdf",
        "V78 - 87 OCTANE with 10% ETHANOL - low RVP", ref="Terminal table by grade", date="2025-02-25", human_url=OKE_INDEX),

    # --- Kinder Morgan ----------------------------------------------------------------
    "KM_5_1": src(KM_PACIFIC, "Product Specification Manual, Section 5.1, Maximum Terminal RVP Specifications", KM_SPEC + "14",
        "Terminal storage tank values shown.", ref="Both pages: monthly maximum by terminal", date="2025-04-01", human_url=KM_INDEX),
    "KM_3_4": src(KM_PACIFIC, "Product Specification Manual, Section 3.4, CARBOB certification", KM_SPEC + "7",
        "not comply with the standards for California gasoline without the addition of ethanol", date="2025-04-01", human_url=KM_INDEX),
    "KM_3_7": src(KM_PACIFIC, "Product Specification Manual, Section 3.7, AZRBOB certification", KM_SPEC + "32",
        "This product will meet the requirements of AAC R-3-7-751 when blended with 10% ethanol.", date="2025-04-01", human_url=KM_INDEX),
    "KM_CYCLES": src(KM_PACIFIC, "Product Specification Manual, southern and El Paso cycle tables", KM_SPEC + "19",
        "Area \"A\" (Maricopa County) does not receive", ref="Note on every cycle table: no 1.0 psi allowance in Area A", date="2025-04-01", human_url=KM_INDEX),
    "KM_6_3": src(KM_PACIFIC, "Product Specification Manual, product limits", KM_SPEC + "27", None, ref="Limits by product code, including CARBOB and AZRBOB",
        date="2025-04-01", human_url=KM_INDEX),
    "PPL_3": src("Products (SE) Pipe Line Corporation (operated by Kinder Morgan)", "Customer Information Manual, Section 3, Product Specifications, revised January 17, 2026",
        "https://www.kindermorgan.com/item/Tariff/PPL%20Tariffs/301",
        "It is the Carrier's Policy to only receive, transport and distribute products that meet or exceed the local, state or federal requirements",
        ref="Volatility tables for grades F, H, L, U and W", date="2026-01-17"),

    # --- Energy Transfer --------------------------------------------------------------
    "ET_SPECS": src("Energy Transfer (Sunoco Pipeline L.P., Inland Corporation and J.C. Nolan Pipeline)", "Refined Products Pipeline Codes and Specifications, October 1, 2024",
        "https://mo.commoncarrier.energytransfer.com/mo/InfoPost/CommonCarriers/resources/IC/PostedDocuments/ET%20Refined%20Products%20Pipeline%20Codes%20and%20Specifications%2010.01.2024.pdf",
        "Texas SIP-controlled summer 7.8 psi low RVP gasoline applies through October 1.",
        ref="Table 1 (limits by destination) and the CB and RB grade pages", date="2024-10-01"),

    # --- Colonial, through others -----------------------------------------------------
    "OPIS_COLONIAL": src("OPIS", "FERC Rejects Colonial Pipeline's Proposed Tariff Changes on Gasoline Grades",
        "https://www.opis.com/resources/energy-market-news-from-opis/ferc-rejects-colonial-pipelines-proposed-tariff-changes-on-gasoline-grades/",
        "the benefits that Colonial claims these proposals would create are outweighed by the burdens on shippers", date="2025-11-05",
        note="News report. FERC's own site refused automated access."),
}


# --------------------------------------------------------------------------------------
# Programmes: one entry per rule that sets a limit in some part of the country
# --------------------------------------------------------------------------------------

FED_TERMINAL = season("05-01", "09-15")
FED_RETAIL = season("06-01", "09-15")
NO_SEASON = season(None, None)

# What happens to a blend with 10 to 15% ethanol under each rule.
E15_FEDERAL = "FEDERAL_ALLOWANCE"  # same limit as E10 on any day inside e15.allowance_periods
E15_BASE = "BASE_LIMIT"  # no ethanol blend gets extra room, so E15 meets the base limit
E15_E10_ONLY = "E10_ONLY"  # the rule gives the extra 1.0 psi to 9 to 10% ethanol only
E15_UNKNOWN = "UNKNOWN"  # the state rule may have changed and we could not confirm its text


def prog(pid: str, name: str, kind: str, rvp: float | None, *, sources: list[str], notes: str, layer: str = "federal",
         status: str = "in_force", allowance: bool | None = False, e15: str | None = None, terminal: Json = FED_TERMINAL,
         retail: Json = FED_RETAIL, since: str | None = None, until: str | None = None, blendstock: str | None = "CBOB",
         pool: str | None = None, plan: bool | None = None, warning: str | None = None, **extra: Any) -> Json:
    """One programme. Every entry carries the same keys, so the reader never has to guess what is missing.

    `plan` says whether EPA has approved a state rule into a federal plan. If it has, EPA can enforce it, and a federal
    waiver can lift that enforcement. None means that the rule is federal or that we did not confirm it.
    """
    e10 = None if rvp is None or allowance is None else round(rvp + (1.0 if allowance else 0.0), 2)
    entry: Json = {
        "id": pid, "name": name, "kind": kind, "layer": layer, "in_federal_plan": plan, "status": status, "is_default": False,
        "summer_rvp_max_psi": rvp, "summer_rvp_max_psi_e10": e10, "producer_rvp_max_psi": None, "rvp_min_psi": None,
        "rvp_schedule": [], "limit_history": [], "production_season": None, "terminal_season": terminal, "retail_season": retail,
        "ethanol_1psi_allowed": allowance, "e15_rule": e15 or {True: E15_FEDERAL, False: E15_BASE, None: None}[allowance],
        "ethanol_requirement": None, "oxygen_requirement": None, "effective_from": since, "effective_to": until,
        "suspended_from": None, "suspended_to": None, "blendstock": blendstock, "pool_id": pool, "warning": warning,
        "source_ids": sources, "notes": notes,
    }
    unknown = set(extra) - set(entry)
    if unknown:
        raise ValueError(f"{pid}: unknown fields {sorted(unknown)}")
    entry.update(extra)
    return entry


def step(start: str, end: str, rvp: float, e10: float, applies_at: str, note: str | None = None, e15: float | None = None) -> Json:
    """A limit that holds for part of the year. Both dates are inside the step. Give e15 only where the rule itself settles it."""
    return {"start_mmdd": start, "end_mmdd": end, "rvp_max_psi": rvp, "rvp_max_psi_e10": e10, "rvp_max_psi_e15": e15, "applies_at": applies_at, "note": note}


# Iowa, Missouri and Wisconsin: the state text stops the extra pressure in summer.
NO_SUMMER_TEXT = ("The state's own text gives ethanol blends extra pressure only from September 16 to May 31. In summer, E10 at 10.0 psi rests on federal law "
                  "and on ASTM D4814, which we did not read. Check with the state before summer 2027.")
ALL_YEAR = season("01-01", "12-31")

RFG_HISTORY = [
    {"effective_from": "1995-01-01", "effective_to": "2021-01-01", "summer_rvp_max_psi": None,
     "note": "Refiners met a limit on volatile emissions, worked out by a model. There was no direct pressure cap."},
    {"effective_from": "2021-01-01", "effective_to": None, "summer_rvp_max_psi": 7.4,
     "note": "EPA replaced the emissions limit with a flat 7.4 psi cap."},
]

PROGRAMS: list[Json] = [
    # --- Federal volatility -----------------------------------------------------------
    prog("FED_90", "Federal 9.0 psi summer gasoline", "FEDERAL_90", 9.0, allowance=True, since="1992-01-13", pool="CBOB_90",
         is_default=True, sources=["ECFR_1090_215", "ECFR_1090_80", "FR_2019_19986"],
         notes="The default everywhere in the lower 48 states and the District of Columbia. A blend with 9 to 10% ethanol may reach 10.0 psi, "
               "but the base must meet 9.0 psi before the ethanol goes in. It has no county rows: it applies in every county, and a stricter row replaces it."),
    prog("FED_78", "Federal 7.8 psi summer gasoline", "FEDERAL_78", 7.8, allowance=True, since="1992-06-01", pool="CBOB_78_FEDERAL",
         rvp_schedule=[step("05-01", "05-31", 9.0, 10.0, "terminal", "Gasoline designated as 9.0 psi may still be in the area in May."),
                       step("06-01", "09-15", 7.8, 8.8, "all")],
         sources=["ECFR_1090_215", "CFR_80_27_2020", "FR_2024_31218"],
         notes="What is left: Reno, Portland, Salem, Beaumont-Port Arthur and Salt Lake City, plus Denver on paper. In Denver the 7.4 psi RFG limit "
               "is stricter and has governed since summer 2024. The finished blend may reach 8.8 psi, not 9.0."),
    prog("MIDWEST_NO_ALLOWANCE", "Midwest 9.0 psi with no ethanol allowance", "FEDERAL_90", 9.0, status="ended", since="2025-04-28",
         until="2026-12-23", pool="CBOB_78_STATE",
         sources=["ECFR_1090_215", "FR_2024_04023", "FR_2025_04751", "FR_2026_02229", "LTR_2025_04_28", "LTR_2025_08_27", "HR11270_TEXT", "WH_SIGNED"],
         notes="Seven states asked EPA to end the ethanol allowance, so E10 had to meet 9.0 psi. The rule took legal effect on April 28, 2025, but EPA "
               "waived it for the whole summer of 2025 and again in 2026. Congress then reversed it on December 23, 2026. It was never enforced on "
               "a summer day. 40 CFR 1090.215 still prints it."),

    # --- Reformulated gasoline --------------------------------------------------------
    prog("RFG_MANDATORY", "Reformulated gasoline: areas named by the Clean Air Act", "RFG", 7.4, since="1995-01-01", blendstock="RBOB", pool="RBOB_74",
         limit_history=RFG_HISTORY, sources=["ECFR_1090_285", "ECFR_1090_215", "ECFR_1090_220", "FR_2020_23164", "FR_2014_23767", "EPA_RFG"],
         notes="Los Angeles, San Diego, Hartford, New York, Philadelphia, Chicago, Baltimore, Houston and Milwaukee. No ethanol allowance. "
               "In California the state rule is the one that governs in practice. Under the old emissions model, EPA wrote in 2014, Chicago's summer averages ran from 6.7 to 7.2 psi."),
    prog("RFG_SEVERE", "Reformulated gasoline: areas pulled in by a Severe ozone rating", "RFG", 7.4, since="1995-01-01", blendstock="RBOB", pool="RBOB_74",
         limit_history=RFG_HISTORY, sources=["ECFR_1090_285", "ECFR_1090_290", "FR_2022_20458", "FR_2023_22532", "FR_02_13976"],
         notes="An area joins one year after EPA rates it Severe. Six more counties around Dallas and Fort Worth, and the Denver area, joined on "
               "November 7, 2023, with 7.4 psi gasoline from summer 2024. Four Dallas-Fort Worth counties had opted in long before. Each row carries its own dates."),
    prog("RFG_OPTIN", "Reformulated gasoline: areas that chose to join", "RFG", 7.4, since="1995-01-01", blendstock="RBOB", pool="RBOB_74",
         limit_history=RFG_HISTORY, sources=["ECFR_1090_285", "EPA_RFG", "CFR_80_70_2019", "FR_2026_04127"],
         notes="A governor asked for the programme. Rows with an end date have left it: Phoenix, Northern Kentucky, Southern Maine (twice) and, "
               "on May 27, 2026, Louisville. Kentucky has no reformulated gasoline now."),

    # --- State low-pressure gasoline still in the rules --------------------------------
    prog("TX_EAST_78", "Texas low-RVP gasoline, east and central counties", "STATE_LOW_RVP", 7.8, layer="state", plan=True, since="2000-05-01",
         terminal=season("05-01", "10-01"), retail=season("06-01", "10-01"), pool="CBOB_66_EAST_TEXAS",
         sources=["TX_114_301", "TX_114_309", "EPA_STATE_FUELS", "EPA_RVP", "FR_01_10251", "OKE_V66", "ET_SPECS"],
         notes="No ethanol allowance, so the pipeline grade is 6.6 psi before ethanol. The season runs to October 1, two weeks past the federal one. Texas took "
               "six Dallas counties off its list on December 21, 2023, because RFG covers them: 89 counties remain. EPA's list still shows 95."),
    prog("TX_ELPASO_70", "El Paso 7.0 psi gasoline", "STATE_LOW_RVP", 7.0, layer="state", plan=True, since="1994-05-27",
         terminal=season("05-01", "09-16"), retail=season("06-01", "09-16"), pool="CBOB_57_EL_PASO",
         sources=["TX_115_252", "EPA_STATE_FUELS", "FR_2024_31218", "OKE_V3S", "EPA_RVP"],
         notes="No ethanol allowance, so the pipeline grade is 5.7 psi before ethanol. The rule text also bars gasoline that does not meet EPA's RFG specifications; "
               "the state agency and EPA describe only the 7.0 psi limit."),
    prog("MI_SE_70", "Southeast Michigan 7.0 psi gasoline", "STATE_LOW_RVP", 7.0, layer="state", plan=True, allowance=True, e15=E15_E10_ONLY, since="2007-03-02",
         terminal=NO_SEASON, pool="CBOB_70_DETROIT",
         sources=["FR_E7_1421", "EPA_STATE_FUELS", "MI_EO_2026", "MI_HB6281", "LTR_2024_04_19", "BPL_63", "BPL_MIDWEST_2027"],
         notes="Eight counties around Detroit. E10 may reach 8.0 psi; E15 gets no extra room. First season: June 1, 2007. The state rule sets dates at the pump. "
               "We found no state terminal date; the federal season starts at terminals on May 1."),
    prog("IN_CLARK_FLOYD_78", "Southern Indiana 7.8 psi gasoline (Louisville suburbs)", "STATE_LOW_RVP", 7.8, layer="state", plan=True, status="suspended",
         allowance=True, e15=E15_E10_ONLY, since="1995-05-01", suspended_from="2026-06-15", suspended_to="2027-08-15", pool="CBOB_78_FEDERAL",
         warning="Indiana does not enforce this limit from June 15, 2026 to August 14, 2027, but the federal plan still holds it.",
         sources=["IN_13_3_1", "IN_13_3_5", "IN_26_150", "IN_26_150_ANALYSIS", "IN_26_269", "IN_26_269_AGENDA", "EPA_STATE_FUELS", "ECFR_52_IN"],
         notes="Clark and Floyd Counties. RFG also met the rule and was the usual fuel until Louisville left RFG. Indiana suspended the rule through "
               "August 14, 2027 and plans to repeal it. Our reading: the limit stays in the state plan that EPA enforces, so it could still bind in summer "
               "2027 unless EPA approves the repeal or waives it."),
    prog("NY_90", "New York 9.0 psi with no ethanol allowance", "STATE_LOW_RVP", 9.0, layer="state", plan=True, since="1989-05-01", retail=NO_SEASON,
         pool="CBOB_78_STATE", sources=["NY_225_3", "ECFR_52_NY", "EPA_RVP", "NY_2026", "BPL_EAST_2027", "ET_SPECS"],
         notes="Statewide. The rule binds sales and supply to stations from May 1 to September 15. It gives no extra room for ethanol, so upstate New York takes "
               "a 7.8 psi blendstock. New York kept the limit through the 2026 federal waivers. RFG counties face the stricter 7.4 psi."),
    prog("ME_90", "Maine 9.0 psi with no ethanol allowance", "STATE_LOW_RVP", 9.0, layer="state", plan=True, since="1988-09-21", retail=NO_SEASON,
         pool="CBOB_78_STATE", sources=["ME_CH119", "ME_CH119_SIP", "EPA_RVP", "BPL_EAST_2027"],
         notes="Statewide, at bulk terminals and on deliveries to stations, May 1 to September 15. No ethanol exception. "
               "We found no statement of what Maine did during the 2026 waivers."),
    prog("VT_90", "Vermont 9.0 psi with no ethanol allowance", "STATE_LOW_RVP", 9.0, layer="state", since=None,
         terminal=FED_TERMINAL, retail=season("05-01", "09-15"), pool="CBOB_78_STATE", sources=["VT_EO_2026", "EPA_RVP", "EPA_VT_SIP"],
         notes="Statewide, for gasoline sold or supplied in the state. The start date was not found. EPA names Vermont among states whose federal plan "
               "bars the allowance, yet the rule is not in the plan list we read."),

    # --- State limits that RFG hides in a normal summer -------------------------------
    prog("NJ_90", "New Jersey 9.0 psi with no ethanol allowance", "STATE_LOW_RVP", 9.0, layer="state", plan=True, since="1989-05-01", pool="CBOB_78_STATE",
         sources=["NJ_25_3", "NJ_25_1", "ECFR_52_NJ", "STILLWATER_2026", "EMA_LIST_2026"],
         notes="Statewide. The rule covers ethanol blends and gives them no extra room. RFG is stricter, so this limit shows only when EPA lifts RFG. That happened in 2026, and "
               "New Jersey kept its own limit. We found no state notice, so the 2026 answer rests on a consultant's article."),
    prog("CT_90", "Connecticut 9.0 psi with no ethanol allowance", "STATE_LOW_RVP", 9.0, layer="state", plan=True, since="1989-06-30", retail=NO_SEASON, pool="CBOB_78_STATE",
         sources=["CT_174_20", "ECFR_52_CT", "CT_14_327D", "CT_2020", "STILLWATER_2026", "EMA_LIST_2026"],
         notes="Statewide, on what storage terminals sell or deliver to stations. The air rule has no ethanol exception. A separate fuel quality rule allows 1.0 psi for blends, but the air rule "
               "is stricter. RFG hides the limit in a normal summer. Connecticut kept it in 2026, on the same evidence as New Jersey."),
    prog("RI_90", "Rhode Island 9.0 psi, or 10.0 psi with ethanol", "STATE_LOW_RVP", 9.0, layer="state", plan=True, allowance=True, since="1989-06-30", retail=NO_SEASON, pool="CBOB_90",
         rvp_schedule=[step("05-01", "09-15", 9.0, 10.0, "all", "10.0 psi for a blend with at least 9% ethanol, so E15 gets it by the state's own words.", e15=10.0)],
         sources=["RI_PART_11", "ECFR_52_RI", "RI_2026"],
         notes="Statewide, at terminals, on deliveries and on what stations receive. RFG hides it in a normal summer. When EPA lifted RFG in 2026, the state's own limit allowed the same 10.0 psi."),
    *[prog(pid, name, "STATE_LOW_RVP", rvp, layer="state", plan=False, blendstock="RBOB", pool="RBOB_74",
           rvp_schedule=[step("05-01", "05-31", 9.0, 9.0, "terminal", "Stations may still sell April gasoline in May."), step("06-01", "09-15", rvp, rvp, "all")],
           sources=["MD_COMAR", "MD_COMAR_DEF", "MD_2026"], notes=text)
      for pid, name, rvp, text in [
          ("MD_RFG_74", "Maryland 7.4 psi in RFG region 1", 7.4,
           "Baltimore city and 12 counties. A state fuel quality rule that repeats the RFG limit, with no ethanol allowance. It is not in the federal plan, so EPA's 2026 waiver did not lift it: "
           "the state had to do so itself, on May 1, 2026, and only for 9 to 10% ethanol. The start date was not found."),
          ("MD_CECIL_83", "Maryland 8.3 psi in RFG region 2", 8.3,
           "Cecil County. RFG's 7.4 psi is stricter. The state's 2026 notice gives 7.4 for both regions; the rule says 8.3 here. The start date was not found.")]],

    # --- California -------------------------------------------------------------------
    *[prog(f"CARB_{group}", f"California reformulated gasoline, control period {group}", "CARB", 7.2, layer="state", plan=True, since="1996-03-01",
           terminal=basic, retail=basic, production_season=produce, producer_rvp_max_psi=7.0, rvp_min_psi=6.4, blendstock="CARBOB", pool="CARBOB_599",
           oxygen_requirement=oxygen, sources=["CA_2262", "CA_2262_4", "CA_2262_5", "CA_2266_5", "CA_BASINS", "CARB_ADV_2026"], notes=text)
      for group, basic, produce, oxygen, text in [
          ("A", season("04-01", "10-31"), season("03-01", "10-31"),
           {"min_oxygen_wt_pct": 1.8, "min_ethanol_vol_pct": None, "season": season("11-01", "02-29"),
            "where": "Los Angeles, Orange, Riverside, San Bernardino, Ventura and Imperial Counties, not San Diego or eastern Kern"},
           "Southern California. The 7.20 psi cap binds every seller. Producers and importers meet a flat 7.00 psi (6.90 with no ethanol) or an approved "
           "alternative recipe, one month earlier. Gasoline made in California and shipped by sea to Los Angeles, Ventura or San Diego follows the same early dates. "
           "Pressure must also stay at or above 6.40 psi. No ethanol allowance."),
          ("B", season("05-01", "09-30"), season("04-01", "09-30"), None, "Great Basin: Alpine, Mono and Inyo Counties. Same limits as period A, shorter season."),
          ("C", season("05-01", "10-31"), season("04-01", "10-31"), None,
           "San Francisco Bay, Central Valley and the Sierra foothills. Same limits as period A, one month later in spring."),
          ("D", season("06-01", "09-30"), season("05-01", "09-30"), None, "Far north and north coast. Same limits as period A, shortest season."),
          ("E", season("06-01", "10-31"), season("05-01", "10-31"), None, "Central coast from Santa Cruz to Santa Barbara. Same limits as period A."),
      ]],

    # --- Arizona and Nevada -----------------------------------------------------------
    prog("AZ_CBG", "Arizona cleaner burning gasoline (Phoenix)", "AZ_CBG", 7.0, layer="state", plan=True, since="1998-06-10", blendstock="AZRBOB", pool="AZRBOB_57",
         terminal=NO_SEASON, retail=season("06-01", "09-30"),
         rvp_schedule=[step("04-01", "04-30", 10.0, 11.0, "pump", "The only month with the ethanol allowance. The rule names no range, so E15 gets it too.", e15=11.0),
                       step("05-01", "05-31", 9.0, 9.0, "pump"), step("06-01", "09-30", 7.0, 7.0, "pump"),
                       step("10-01", "10-31", 9.0, 9.0, "pump"), step("11-01", "03-31", 9.0, 9.0, "pump")],
         ethanol_requirement={"min_ethanol_vol_pct": 10.0, "alternative": "12.5 vol% isobutanol", "season": season("11-01", "03-31")},
         sources=["AZ_R3_7_751", "AZ_R3_7_708", "AZ_3_3433", "AZ_3_3492", "AZ_3_3493", "AZ_49_541", "EPA_STATE_FUELS", "EPA_RFG", "FR_2026_21268", "KM_3_7", "KM_5_1"],
         notes="All of Maricopa County and parts of Pinal and Yavapai, except tribal lands. A limit applies all year. The dates bind the pump; the operator "
               "holds terminal tanks to 5.7 psi blendstock from May 15. From November to March only the stricter Type 2 or Predictive Model recipe is legal. "
               "State law says 'after May 31' and EPA's page says May 31, one day apart. Federal and state enforcement is waived through January 15, 2027."),
    prog("NV_CBG", "Las Vegas winter cleaner burning gasoline", "NV_CBG", None, layer="state", plan=True, status="contingency_only", allowance=None,
         terminal=NO_SEASON, retail=NO_SEASON, until="2010-09-27", blendstock=None, sources=["FR_2010_24135", "EPA_STATE_FUELS"],
         notes="Winter limits on aromatics and sulfur in Clark County. Suspended; it can return only as a back-up measure. The start date was not found."),
    prog("NV_CLARK_WINTER_RVP", "Las Vegas winter pressure cap", "OTHER", None, layer="state", plan=True, allowance=None, e15=E15_BASE, since="2010-09-27",
         terminal=NO_SEASON, retail=NO_SEASON, blendstock=None,
         rvp_schedule=[step("10-01", "03-31", 13.5, 13.5, "all", "The cap covers blends too, so ethanol gets no extra room.")],
         sources=["NV_590_065", "FR_2010_24135"],
         notes="Clark County, October to March. State rule from January 28, 2010; in the federal plan from September 27, 2010. It was 9.0 psi before."),
    prog("NV_E10_ONLY", "Nevada: ethanol allowance for E10 only", "OTHER", None, layer="state", plan=True, allowance=True, e15=E15_E10_ONLY,
         terminal=FED_RETAIL, retail=FED_RETAIL, blendstock=None, sources=["NV_590_065", "LTR_2024_04_19"],
         notes="Statewide. The federal 9.0 or 7.8 psi limit applies as usual. From June 1 to September 15 the state gives the extra 1.0 psi to "
               "9 to 10% ethanol only, so E15 must meet the base limit. EPA left Nevada out of its E15 waivers of 2022 to 2025 for that reason. The start date was not found."),
    prog("VA_E10_ONLY", "Virginia: ethanol allowance for E10 only", "OTHER", None, layer="state", plan=False, allowance=True, e15=E15_E10_ONLY, since="2017-08-24",
         terminal=FED_RETAIL, retail=FED_RETAIL, blendstock=None, sources=["VA_425_20", "LTR_2026_03_25", "VA_2026"],
         notes="Statewide fuel quality rule, not an air quality rule. From June 1 to September 15 it gives the extra 1.0 psi to 9 to 10% ethanol only, so E15 must meet the base "
               "limit. The state amended the rule on February 26, 2026 and the text we read keeps that range. Virginia let E15 use EPA's waiver in summer 2026."),
    prog("GA_ETHANOL_RULE", "Georgia: ethanol allowance under the state rule", "OTHER", None, layer="state", plan=False, allowance=True, e15=E15_UNKNOWN,
         terminal=FED_TERMINAL, retail=FED_RETAIL, blendstock=None, sources=["GA_40_20", "GA_NOTICE_2025", "GA_AUG_2026", "LTR_2026_03_25"],
         warning="E15 is unknown: the 2020 text gives extra pressure to 9 to 10% ethanol only, and we could not confirm a change proposed in 2025.",
         notes="Statewide fuel quality rule. The 2020 text gives the extra 1.0 psi to 9 to 10% ethanol only, all year. A change proposed in November 2025 would follow EPA's allowance in "
               "summer, so E15 would get it too. We could not confirm that Georgia adopted it, so E15 is unknown. The start date was not found."),
    # The same kind of rule in more states. Each start date is that of the text we read; older texts may have said the same.
    *[prog(pid, name, "OTHER", None, layer="state", plan=False, allowance=allowance, e15=e15, since=since, terminal=terminal, retail=retail, blendstock=None,
           warning=warning, sources=sources, notes="Statewide fuel quality rule. " + text)
      for pid, name, allowance, e15, since, terminal, retail, warning, sources, text in [
          ("IL_E10_ONLY", "Illinois: ethanol allowance for E10 only", True, E15_E10_ONLY, "2016-09-16", FED_RETAIL, FED_RETAIL, None, ["IL_850_60", "HB130_2016", "IL_2026"],
           "It adopts the 2016 edition of NIST Handbook 130 and no later one, so from June 1 to September 15 the extra 1.0 psi goes to 9 to 10% ethanol only. "
           "Illinois said that it would honor EPA's 2026 waivers, E15 included."),
          ("UT_E10_ONLY", "Utah: ethanol allowance for E10 only", True, E15_E10_ONLY, "2018-02-22", FED_RETAIL, FED_RETAIL, None, ["UT_R70", "UT_2026"],
           "From June 1 to September 15 the extra 1.0 psi goes to 9 to 10% ethanol only. For the rest of the year blends of up to 15% get it."),
          ("WA_E10_ONLY", "Washington: ethanol allowance for E10 only", True, E15_E10_ONLY, "2016-10-22", ALL_YEAR, ALL_YEAR, None, ["WA_16_662"],
           "The extra 1.0 psi goes to 9 to 10% ethanol from June 1 to September 15 and to blends of 1 to 10% for the rest of the year. E15 never gets it."),
          ("CO_E10_ONLY", "Colorado: ethanol allowance for E10 only", True, E15_E10_ONLY, "2025-01-01", ALL_YEAR, ALL_YEAR, None, ["CO_1101"],
           "Only 9 to 10% ethanol gets the extra 1.0 psi, in every month. RFG sold at stations from June 1 to September 15 gets none."),
          ("AL_E10_ONLY", "Alabama: ethanol allowance for E10 only", True, E15_E10_ONLY, "2008-03-26", ALL_YEAR, ALL_YEAR, None, ["AL_80_1_16", "AL_2026"],
           "Only 9 to 10% ethanol gets the extra 1.0 psi, in every month. The state's environment department wrote in April 2026 that Alabama has no such rule and defers to EPA; the agriculture rule says otherwise."),
          ("FL_ETHANOL_RULE", "Florida: ethanol allowance as EPA and ASTM give it", True, E15_UNKNOWN, "2024-09-02", FED_TERMINAL, FED_RETAIL,
           "E15 is unknown: the state follows EPA, but through the 2024 edition of ASTM D4814, which is older than the new law.", ["FL_5J21", "FL_5JER26"],
           "In summer, blends get the increase that EPA allows and ASTM D4814-24 sets out. In 2026 the state needed an emergency rule before E15 could use the extra 1.0 psi."),
          ("TN_ETHANOL_RULE", "Tennessee: ethanol allowance with a federal override", True, E15_UNKNOWN, "2020-06-03", FED_RETAIL, FED_RETAIL,
           "E15 is unknown: the rule names 9 to 10% ethanol, but it also yields to federal law.", ["TN_0080"],
           "It names 9 to 10% ethanol for the extra 1.0 psi from June 1 to September 15. It also adopts federal law wherever that conflicts with an ASTM standard, so E15 may qualify."),
          ("WI_ETHANOL_RULE", "Wisconsin: no summer allowance in the state text", None, E15_UNKNOWN, "2024-03-01", FED_RETAIL, FED_RETAIL, NO_SUMMER_TEXT,
           ["WI_94_210", "WI_94_FINAL", "WI_2024", "WI_2025", "WI_2026_03"],
           "It gives blends the extra 1.0 psi from September 16 to May 31 and says nothing about summer. The state planned to allow the summer figure through NIST Handbook 130, but the text in "
           "force does not name the handbook. It suspended enforcement each summer from 2024 to 2026 while EPA's waivers ran."),
          ("MO_ETHANOL_RULE", "Missouri: no summer allowance in the state text", None, E15_UNKNOWN, "2025-04-30", FED_TERMINAL, FED_RETAIL, NO_SUMMER_TEXT, ["MO_90_30", "MO_2026"],
           "Missouri changed it on April 30, 2025 to match EPA's removal of the allowance. Blends of 1 to 15% ethanol get extra pressure only from September 16 to May 31, or to April 30 at terminals. "
           "The state said in August 2026 that it follows EPA's pressure rules from May 1 to September 15."),
          ("IA_ETHANOL_RULE", "Iowa: no summer allowance in the state text", None, E15_UNKNOWN, None, FED_RETAIL, FED_RETAIL, NO_SUMMER_TEXT, ["IA_214A", "IA_2022_ACT", "IA_85_20"],
           "It is set by state law. Blends with at least 9% ethanol get the extra 1.0 psi from September 16 to May 31. An act of June 2022 struck the summer clause. We did not find the day on which that took effect."),
      ]],

    # --- Winter oxygenated gasoline ---------------------------------------------------
    *[prog(pid, name, "OTHER", None, layer="state", allowance=None, terminal=NO_SEASON, retail=NO_SEASON, blendstock=None, since=since,
           oxygen_requirement={"min_oxygen_wt_pct": oxygen, "min_ethanol_vol_pct": None, "season": when}, sources=sources, notes=text)
      for pid, name, oxygen, when, since, sources, text in [
          ("OXY_TUCSON", "Tucson winter oxygenated gasoline", 1.8, season("10-01", "03-31"), None, ["EPA_OXY", "AZ_3_3495", "AZ_49_541", "FR_2026_21268"],
           "Area B, part of Pima County."),
          ("OXY_LAS_VEGAS", "Las Vegas winter oxygenated gasoline", 3.5, season("10-01", "03-31"), None, ["EPA_OXY", "FR_2022_10550"],
           "Part of Clark County. We did not open the local rule that draws the line."),
          ("OXY_ALBUQUERQUE", "Albuquerque winter oxygenated gasoline", 2.7, season("11-01", "02-29"), None, ["EPA_OXY", "FR_2010_2792"],
           "Bernalillo County, not Indian lands."),
          ("OXY_EL_PASO", "El Paso winter oxygenated gasoline", 2.7, season("10-01", "03-31"), "1992-10-01", ["EPA_OXY", "TX_114_100"], "El Paso County."),
          ("OXY_LOS_ANGELES", "Los Angeles winter oxygenated gasoline", 1.8, season("11-01", "02-29"), None, ["EPA_OXY", "CA_2262_5"],
           "The South Coast Area and Imperial County. California allows ethanol only."),
      ]],

    # --- Ended state programmes, kept so that a past date shows the right rule ---------
    prog("AL_BIRMINGHAM_70", "Birmingham 7.0 psi gasoline", "STATE_LOW_RVP", 7.0, layer="state", plan=True, status="contingency_only", allowance=True, e15=E15_E10_ONLY,
         since="1999-06-01", until="2012-04-20", terminal=NO_SEASON, sources=["FR_01_22735", "FR_01_27828", "FR_2012_9446", "EPA_STATE_FUELS"],
         notes="Also a 150 ppm summer sulfur limit through 2003. The state season ran from June 1 to September 15; the notices give no separate terminal date. "
               "Kept only as a back-up measure since 2012. EPA approved it into the plan in December 2001."),
    prog("IL_METRO_EAST_72", "Illinois side of St. Louis 7.2 psi gasoline", "STATE_LOW_RVP", 7.2, layer="state", plan=True, status="ended", allowance=True, e15=E15_E10_ONLY,
         since="1995-03-23", until="2014-12-05", terminal=season("06-01", "09-15"), sources=["FR_2014_23767", "EPA_STATE_FUELS"],
         notes="The start date is EPA's approval. The season bound every seller. It began on May 1 until EPA approved June 1 in August 1997. RFG has covered these counties since July 2007. EPA's State Fuels page says eight counties; the notice names four."),
    prog("GA_ATLANTA_70", "Atlanta 7.0 psi low-sulfur gasoline", "STATE_LOW_RVP", 7.0, layer="state", plan=True, status="ended", allowance=None, e15=E15_BASE,
         since="2004-07-19", until="2015-10-01", terminal=NO_SEASON, retail=NO_SEASON, sources=["FR_04_13683", "FR_2015_21536", "EPA_STATE_FUELS"],
         notes="45 counties. The start date is EPA's approval. The federal 7.8 psi limit then held in 13 of them until October 21, 2019. "
               "The notices we read give neither the season dates nor the treatment of ethanol blends."),
    prog("OH_78", "Cincinnati and Dayton 7.8 psi gasoline", "STATE_LOW_RVP", 7.8, layer="state", plan=True, status="ended", allowance=None, e15=E15_BASE,
         since="2007-05-25", until="2017-04-07", terminal=NO_SEASON, retail=NO_SEASON, sources=["FR_2017_06889", "FR_2017_03082", "EPA_STATE_FUELS"],
         notes="Eight counties. The start date is EPA's approval. The notices we read give neither the season dates nor the treatment of ethanol blends."),
    prog("ME_SOUTH_78", "Southern Maine 7.8 psi gasoline", "STATE_LOW_RVP", 7.8, layer="state", plan=True, status="ended", allowance=None, e15=E15_BASE,
         since="2000-06-01", until="2015-05-01", retail=NO_SEASON, sources=["ECFR_52_ME", "ME_CH119_SIP", "FR_2017_15049", "FR_2015_02185"],
         notes="Seven southern counties, May 1 to September 15. RFG replaced it in 2015. EPA removed it from the plan in August 2017."),
    prog("PA_PITTSBURGH_78", "Pittsburgh 7.8 psi gasoline", "STATE_LOW_RVP", 7.8, layer="state", plan=True, status="ended", allowance=False,
         since="1997-11-01", until="2019-07-05", sources=["FR_2018_27481", "FR_2019_14258", "EPA_STATE_FUELS"],
         notes="Six counties left on January 22, 2019; Allegheny County, which had its own rule from May 15, 1998, left on July 5, 2019. EPA wrote that the ethanol "
               "allowance would apply once the rule was gone."),
    prog("KS_KC_70", "Kansas City 7.0 psi gasoline, Kansas side", "STATE_LOW_RVP", 7.0, layer="state", plan=True, status="ended", allowance=True, e15=E15_E10_ONLY,
         since="1997-05-02", until="2021-04-12", sources=["FR_2021_04763", "EPA_RVP"],
         limit_history=[{"effective_from": "1997-05-02", "effective_to": "2001-04-03", "summer_rvp_max_psi": 7.2, "note": "First state limit."},
                        {"effective_from": "2001-04-03", "effective_to": "2021-04-12", "summer_rvp_max_psi": 7.0, "note": "Tightened by the state."}],
         terminal=NO_SEASON, notes="Johnson and Wyandotte Counties. The rule gave 9 to 10% ethanol one extra psi. EPA's RVP page calls the old limit 7.8 psi; the notice says 7.0."),
    prog("MO_KC_70", "Kansas City 7.0 psi gasoline, Missouri side", "STATE_LOW_RVP", 7.0, layer="state", plan=True, status="ended", allowance=True, e15=E15_E10_ONLY,
         since="1997-01-01", until="2021-04-12", sources=["FR_2021_04764", "EPA_RVP"],
         limit_history=[{"effective_from": "1997-01-01", "effective_to": "2001-04-03", "summer_rvp_max_psi": 7.2, "note": "First state limit."},
                        {"effective_from": "2001-04-03", "effective_to": "2021-04-12", "summer_rvp_max_psi": 7.0, "note": "Tightened by the state."}],
         terminal=NO_SEASON, notes="Clay, Jackson and Platte Counties. The rule gave 9 to 10% ethanol one extra psi. EPA's RVP page calls the old limit 7.8 psi; the notice says 7.0."),
]
PROGRAM_IDS = {p["id"] for p in PROGRAMS}


# --------------------------------------------------------------------------------------
# Areas: which counties each programme covers, and when
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Area:
    """Counties of one state under one programme. `counties` is a comma-separated list, or "*" for every county."""
    program: str
    state: str
    counties: str
    source: str
    since: str | None
    until: str | None = None
    partial: bool = False
    area: str = ""
    note: str = ""
    exclude: str = ""


DAY_ONE = "1995-01-01"  # first day of the reformulated gasoline programme
SUMMER_92 = "1992-06-01"  # first season of the federal 7.8 psi table
DFW_CORE = "Collin, Dallas, Denton, Tarrant"
DFW_RING = "Ellis, Johnson, Kaufman, Parker, Rockwall, Wise"
SD_NINE = "Butte, Custer, Fall River, Harding, Lawrence, Meade, Oglala Lakota, Pennington, Perkins"
ME_SEVEN = "Androscoggin, Cumberland, Kennebec, Knox, Lincoln, Sagadahoc, York"
ATLANTA_13 = "Cherokee, Clayton, Cobb, Coweta, DeKalb, Douglas, Fayette, Forsyth, Fulton, Gwinnett, Henry, Paulding, Rockdale"
MW_NOTE = "Waived by EPA in summer 2025 and summer 2026, then reversed by the law of December 23, 2026."
CARB_NOTE = "California's own rule governs here in practice."
DENVER_NOTE = "The 7.4 psi RFG limit is stricter and has governed since summer 2024."
TX_EAST_89 = (
    "Anderson, Angelina, Aransas, Atascosa, Austin, Bastrop, Bee, Bell, Bexar, Bosque, Bowie, Brazos, Burleson, Caldwell, Calhoun, Camp, Cass, "
    "Cherokee, Colorado, Comal, Cooke, Coryell, DeWitt, Delta, Falls, Fannin, Fayette, Franklin, Freestone, Goliad, Gonzales, Grayson, Gregg, Grimes, "
    "Guadalupe, Harrison, Hays, Henderson, Hill, Hood, Hopkins, Houston, Hunt, Jackson, Jasper, Karnes, Lamar, Lavaca, Lee, Leon, Limestone, "
    "Live Oak, Madison, Marion, Matagorda, McLennan, Milam, Morris, Nacogdoches, Navarro, Newton, Nueces, Panola, Polk, Rains, Red River, Refugio, "
    "Robertson, Rusk, Sabine, San Augustine, San Jacinto, San Patricio, Shelby, Smith, Somervell, Titus, Travis, Trinity, Tyler, Upshur, Van Zandt, "
    "Victoria, Walker, Washington, Wharton, Williamson, Wilson, Wood")
GA_45 = (
    "Banks, Barrow, Bartow, Butts, Carroll, Chattooga, Cherokee, Clarke, Clayton, Cobb, Coweta, Dawson, DeKalb, Douglas, Fayette, Floyd, Forsyth, "
    "Fulton, Gordon, Gwinnett, Hall, Haralson, Heard, Henry, Jackson, Jasper, Jones, Lamar, Lumpkin, Madison, Meriwether, Monroe, Morgan, Newton, "
    "Oconee, Paulding, Pickens, Pike, Polk, Putnam, Rockdale, Spalding, Troup, Upson, Walton")

AREAS: list[Area] = [
    # --- Federal 7.8 psi, in force ----------------------------------------------------
    Area("FED_78", "CO", "Denver, Douglas, Jefferson", "CFR_80_27_2004", "2004-06-01", area="Denver", note=DENVER_NOTE),
    Area("FED_78", "CO", "Adams, Arapahoe, Boulder, Broomfield", "CFR_80_27_2004", "2004-06-01", "2010-06-01", partial=True, area="Denver"),
    Area("FED_78", "CO", "Adams, Arapahoe, Boulder, Broomfield", "FR_2010_4085", "2010-06-01", area="Denver", note=DENVER_NOTE),
    Area("FED_78", "CO", "Larimer, Weld", "FR_2010_4085", "2010-06-01", partial=True, area="Denver", note="Southern part. " + DENVER_NOTE),
    Area("FED_78", "NV", "Washoe", "ECFR_1090_215", SUMMER_92, area="Reno"),
    Area("FED_78", "OR", "Clackamas, Multnomah, Washington", "ECFR_1090_215", SUMMER_92, partial=True, area="Portland",
         note="Only the Air Quality Maintenance Area."),
    Area("FED_78", "OR", "Marion, Polk", "ECFR_1090_215", SUMMER_92, partial=True, area="Salem", note="Only the Salem Area Transportation Study area."),
    Area("FED_78", "TX", "Hardin, Jefferson, Orange", "ECFR_1090_215", SUMMER_92, area="Beaumont-Port Arthur"),
    Area("FED_78", "UT", "Davis, Salt Lake", "ECFR_1090_215", SUMMER_92, area="Salt Lake City"),

    # --- Federal 7.8 psi, relaxed to 9.0 psi ------------------------------------------
    Area("FED_78", "NC", "Davidson, Forsyth, Guilford", "FR_2014_11911", SUMMER_92, "2014-05-30", area="Greensboro and Winston-Salem"),
    Area("FED_78", "NC", "Davie", "FR_2014_11911", SUMMER_92, "2014-05-30", partial=True, area="Greensboro and Winston-Salem"),
    Area("FED_78", "NC", "Durham, Wake", "FR_2014_11911", SUMMER_92, "2014-05-30", area="Raleigh and Durham"),
    Area("FED_78", "NC", "Granville", "FR_2014_11911", SUMMER_92, "2014-05-30", partial=True, area="Raleigh and Durham", note="Dutchville Township only."),
    Area("FED_78", "NC", "Gaston, Mecklenburg", "FR_2015_20243", SUMMER_92, "2015-10-16", area="Charlotte"),
    Area("FED_78", "FL", "Broward, Miami-Dade, Palm Beach", "FR_2014_11911", SUMMER_92, "2014-05-30", area="Miami"),
    Area("FED_78", "FL", "Hillsborough, Pinellas", "FR_2014_11911", SUMMER_92, "2014-05-30", area="Tampa"),
    Area("FED_78", "FL", "Duval", "FR_2014_11911", SUMMER_92, "2014-05-30", area="Jacksonville"),
    Area("FED_78", "AL", "Jefferson, Shelby", "FR_2015_16392", SUMMER_92, "2015-07-02", area="Birmingham",
         note="The state's 7.0 psi limit was stricter from June 1999 to April 2012."),
    Area("FED_78", "GA", ATLANTA_13, "FR_2019_19986", SUMMER_92, "2019-10-21", area="Atlanta",
         note="The state's 7.0 psi limit was stricter from July 2004 to October 2015."),
    Area("FED_78", "TN", "Davidson, Rutherford, Sumner, Williamson, Wilson", "FR_2017_11700", SUMMER_92, "2017-06-07", area="Nashville"),
    Area("FED_78", "TN", "Shelby", "FR_2017_27630", SUMMER_92, "2018-01-22", area="Memphis"),
    Area("FED_78", "LA", "Beauregard, Calcasieu, Jefferson, Lafayette, Lafourche, Orleans, Pointe Coupee, St. Bernard, St. Charles, St. James, St. Mary",
         "FR_2017_27628", SUMMER_92, "2018-01-25", area="New Orleans, Lake Charles, Lafayette and nearby parishes"),
    Area("FED_78", "LA", "Ascension, East Baton Rouge, Iberville, Livingston, West Baton Rouge", "FR_2018_23247", SUMMER_92, "2018-11-23", area="Baton Rouge"),

    # --- Midwest states that gave up the ethanol allowance ----------------------------
    *[Area("MIDWEST_NO_ALLOWANCE", state, "*", "ECFR_1090_215", "2025-04-28", "2026-12-23", note=MW_NOTE) for state in ("IL", "IA", "MN", "MO", "NE", "WI")],
    Area("MIDWEST_NO_ALLOWANCE", "SD", "*", "ECFR_1090_215", "2025-04-28", "2026-12-23", note=MW_NOTE, exclude=SD_NINE),
    Area("MIDWEST_NO_ALLOWANCE", "SD", SD_NINE, "ECFR_1090_215", "2026-04-28", "2026-12-23", note="Start delayed one year. Waived in 2026, then reversed by law."),

    # --- RFG: areas named by the Clean Air Act ----------------------------------------
    Area("RFG_MANDATORY", "CA", "Los Angeles, Orange, Ventura", "ECFR_1090_285", DAY_ONE, area="Los Angeles", note=CARB_NOTE),
    Area("RFG_MANDATORY", "CA", "Riverside, San Bernardino", "ECFR_1090_285", DAY_ONE, partial=True, area="Los Angeles", note="Western parts. " + CARB_NOTE),
    Area("RFG_MANDATORY", "CA", "San Diego", "ECFR_1090_285", DAY_ONE, area="San Diego", note=CARB_NOTE),
    Area("RFG_MANDATORY", "CT", "Hartford, Middlesex, New Haven, New London, Tolland, Windham", "ECFR_1090_285", DAY_ONE, area="Greater Connecticut"),
    Area("RFG_MANDATORY", "CT", "Fairfield, Litchfield", "ECFR_1090_285", DAY_ONE, area="New York and Greater Connecticut",
         note="The county is split between two RFG areas, so all of it is covered."),
    Area("RFG_MANDATORY", "NY", "Bronx, Kings, Nassau, New York, Orange, Putnam, Queens, Richmond, Rockland, Suffolk, Westchester", "ECFR_1090_285", DAY_ONE, area="New York"),
    Area("RFG_MANDATORY", "NJ", "Bergen, Essex, Hudson, Hunterdon, Middlesex, Monmouth, Morris, Ocean, Passaic, Somerset, Sussex, Union", "ECFR_1090_285", DAY_ONE, area="New York"),
    Area("RFG_MANDATORY", "NJ", "Burlington, Camden, Cumberland, Gloucester, Mercer, Salem", "ECFR_1090_285", DAY_ONE, area="Philadelphia"),
    Area("RFG_MANDATORY", "PA", "Bucks, Chester, Delaware, Montgomery, Philadelphia", "ECFR_1090_285", DAY_ONE, area="Philadelphia"),
    Area("RFG_MANDATORY", "DE", "Kent, New Castle", "ECFR_1090_285", DAY_ONE, area="Philadelphia"),
    Area("RFG_MANDATORY", "MD", "Cecil", "ECFR_1090_285", DAY_ONE, area="Philadelphia"),
    Area("RFG_MANDATORY", "MD", "Anne Arundel, Baltimore, Baltimore city, Carroll, Harford, Howard", "ECFR_1090_285", DAY_ONE, area="Baltimore"),
    Area("RFG_MANDATORY", "IL", "Cook, DuPage, Kane, Lake, McHenry, Will", "ECFR_1090_285", DAY_ONE, area="Chicago"),
    Area("RFG_MANDATORY", "IL", "Grundy", "ECFR_1090_285", DAY_ONE, partial=True, area="Chicago", note="Aux Sable and Goose Lake Townships only."),
    Area("RFG_MANDATORY", "IL", "Kendall", "ECFR_1090_285", DAY_ONE, partial=True, area="Chicago", note="Oswego Township only."),
    Area("RFG_MANDATORY", "IN", "Lake, Porter", "ECFR_1090_285", DAY_ONE, area="Chicago"),
    Area("RFG_MANDATORY", "TX", "Brazoria, Chambers, Fort Bend, Galveston, Harris, Liberty, Montgomery, Waller", "ECFR_1090_285", DAY_ONE, area="Houston"),
    Area("RFG_MANDATORY", "WI", "Kenosha, Milwaukee, Ozaukee, Racine, Washington, Waukesha", "ECFR_1090_285", DAY_ONE, area="Milwaukee"),

    # --- RFG: Severe ozone areas ------------------------------------------------------
    *[Area("RFG_SEVERE", state, names, "ECFR_1090_285", DAY_ONE, area="Washington",
           note="Joined by choice in 1995. The rule now lists it as a Severe area; the date of that change was not found.")
      for state, names in [("DC", "District of Columbia"), ("MD", "Calvert, Charles, Frederick, Montgomery, Prince George's"),
                           ("VA", "Alexandria city, Arlington, Fairfax, Fairfax city, Falls Church city, Loudoun, Manassas city, Manassas Park city, Prince William, Stafford")]],
    Area("RFG_SEVERE", "CA", "Sacramento, Yolo", "FR_02_13976", "1996-06-01", area="Sacramento", note=CARB_NOTE),
    Area("RFG_SEVERE", "CA", "El Dorado, Placer, Solano, Sutter", "FR_02_13976", "1996-06-01", partial=True, area="Sacramento", note=CARB_NOTE),
    Area("RFG_SEVERE", "CA", "Fresno, Kings, Madera, Merced, San Joaquin, Stanislaus, Tulare", "FR_02_13976", "2002-12-10", area="San Joaquin Valley", note=CARB_NOTE),
    Area("RFG_SEVERE", "CA", "Kern", "FR_02_13976", "2002-12-10", partial=True, area="San Joaquin Valley", note="Western part. " + CARB_NOTE),
    Area("RFG_SEVERE", "CA", "Kern", "FR_2023_22532", "2022-07-07", partial=True, area="Eastern Kern", note="Eastern part, except Indian Wells Valley. " + CARB_NOTE),
    Area("RFG_SEVERE", "TX", DFW_CORE, "FR_2023_22532", "2023-11-07", area="Dallas-Fort Worth", note="Opted in from 1995; mandatory since 2023."),
    Area("RFG_SEVERE", "TX", DFW_RING, "FR_2023_22532", "2023-11-07", area="Dallas-Fort Worth", note="7.4 psi gasoline from summer 2024."),
    Area("RFG_SEVERE", "CO", "Adams, Arapahoe, Boulder, Broomfield, Denver, Douglas, Jefferson", "FR_2023_22532", "2023-11-07", area="Denver", note="7.4 psi gasoline from summer 2024."),
    Area("RFG_SEVERE", "CO", "Larimer, Weld", "FR_2023_22532", "2023-11-07", partial=True, area="Denver", note="Southern part. 7.4 psi gasoline from summer 2024."),

    # --- RFG: areas that opted in -----------------------------------------------------
    Area("RFG_OPTIN", "TX", DFW_CORE, "CFR_80_70_2019", DAY_ONE, "2023-11-07", area="Dallas-Fort Worth", note="Continues under RFG_SEVERE."),
    Area("RFG_OPTIN", "DE", "Sussex", "ECFR_1090_285", DAY_ONE, area="Sussex County"),
    Area("RFG_OPTIN", "MO", "Franklin, Jefferson, St. Charles, St. Louis, St. Louis city", "CFR_80_70_2019", "1999-06-01", area="St. Louis", note="May 1, 1999 for terminals."),
    Area("RFG_OPTIN", "IL", "Jersey, Madison, Monroe, St. Clair", "CFR_80_70_2019", "2007-07-01", area="St. Louis", note="June 1, 2007 for terminals."),
    Area("RFG_OPTIN", "KY", "Jefferson", "FR_2026_04127", DAY_ONE, "2026-05-27", area="Louisville", note="40 CFR 1090.285 still lists it."),
    Area("RFG_OPTIN", "KY", "Bullitt, Oldham", "FR_2026_04127", DAY_ONE, "2026-05-27", partial=True, area="Louisville", note="40 CFR 1090.285 still lists it."),
    Area("RFG_OPTIN", "MD", "Kent, Queen Anne's", "ECFR_1090_285", DAY_ONE, area="Kent and Queen Anne's Counties"),
    Area("RFG_OPTIN", "MA", "*", "ECFR_1090_285", DAY_ONE, area="Massachusetts"),
    Area("RFG_OPTIN", "RI", "*", "ECFR_1090_285", DAY_ONE, area="Rhode Island"),
    Area("RFG_OPTIN", "NH", "Hillsborough, Merrimack, Rockingham, Strafford", "ECFR_1090_285", DAY_ONE, area="Southern New Hampshire"),
    Area("RFG_OPTIN", "NJ", "Atlantic, Cape May, Warren", "ECFR_1090_285", DAY_ONE, area="Rest of New Jersey"),
    Area("RFG_OPTIN", "NY", "Dutchess", "ECFR_1090_285", DAY_ONE, area="Dutchess County"),
    Area("RFG_OPTIN", "NY", "Essex", "ECFR_1090_285", DAY_ONE, partial=True, area="Essex County", note="Only Whiteface Mountain above 4,500 feet. No market effect."),
    Area("RFG_OPTIN", "VA", "Chesapeake city, Hampton city, James City, Newport News city, Norfolk city, Poquoson city, Portsmouth city, Suffolk city, "
         "Virginia Beach city, Williamsburg city, York", "ECFR_1090_285", DAY_ONE, area="Norfolk and Hampton Roads"),
    Area("RFG_OPTIN", "VA", "Charles City, Chesterfield, Colonial Heights city, Hanover, Henrico, Hopewell city, Richmond city", "ECFR_1090_285", DAY_ONE, area="Richmond"),
    Area("RFG_OPTIN", "AZ", "Maricopa", "EPA_RFG", "1997-07-03", "1998-06-10", partial=True, area="Phoenix", note="Arizona's own programme replaced it."),
    Area("RFG_OPTIN", "KY", "Boone, Campbell, Kenton", "FR_2019_01320", DAY_ONE, "2018-07-01", area="Northern Kentucky"),
    Area("RFG_OPTIN", "ME", ME_SEVEN, "EPA_RFG", DAY_ONE, "1999-03-10", area="Southern Maine"),
    Area("RFG_OPTIN", "ME", ME_SEVEN, "FR_2022_18320", "2015-05-01", "2021-09-30", area="Southern Maine"),

    # --- State low-pressure programmes ------------------------------------------------
    Area("TX_EAST_78", "TX", TX_EAST_89, "TX_114_309", "2000-05-01", area="East and central Texas"),
    Area("TX_EAST_78", "TX", DFW_RING, "TX_114_309", "2000-05-01", "2023-12-21", area="East and central Texas",
         note="Dropped by Texas because RFG covers it. EPA's list still shows it."),
    Area("TX_ELPASO_70", "TX", "El Paso", "TX_115_252", "1994-05-27", area="El Paso"),
    Area("MI_SE_70", "MI", "Lenawee, Livingston, Macomb, Monroe, Oakland, St. Clair, Washtenaw, Wayne", "FR_E7_1421", "2007-03-02", area="Detroit"),
    Area("IN_CLARK_FLOYD_78", "IN", "Clark, Floyd", "IN_13_3_1", "1995-05-01", area="Louisville suburbs", note="Suspended by Indiana from June 15, 2026 to August 14, 2027."),
    Area("NY_90", "NY", "*", "NY_225_3", "1989-05-01", area="New York State"),
    Area("ME_90", "ME", "*", "ME_CH119", "1988-09-21", area="Maine"),
    Area("VT_90", "VT", "*", "VT_EO_2026", None, area="Vermont", note="Start date not found."),
    Area("NJ_90", "NJ", "*", "NJ_25_3", "1989-05-01", area="New Jersey", note="RFG's 7.4 psi hides it in a normal summer."),
    Area("CT_90", "CT", "*", "CT_174_20", "1989-06-30", area="Connecticut", note="RFG's 7.4 psi hides it in a normal summer."),
    Area("RI_90", "RI", "*", "RI_PART_11", "1989-06-30", area="Rhode Island", note="RFG's 7.4 psi hides it in a normal summer."),
    Area("MD_RFG_74", "MD", "Anne Arundel, Baltimore, Baltimore city, Calvert, Carroll, Charles, Frederick, Harford, Howard, Kent, Montgomery, Prince George's, Queen Anne's",
         "MD_COMAR_DEF", None, area="Maryland RFG region 1", note="State rule only. Start date not found."),
    Area("MD_CECIL_83", "MD", "Cecil", "MD_COMAR_DEF", None, area="Maryland RFG region 2", note="State rule only. Start date not found."),
    Area("AL_BIRMINGHAM_70", "AL", "Jefferson, Shelby", "FR_2012_9446", "1999-06-01", "2012-04-20", area="Birmingham"),
    Area("IL_METRO_EAST_72", "IL", "Jersey, Madison, Monroe, St. Clair", "FR_2014_23767", "1995-03-23", "2014-12-05", area="St. Louis", note="RFG has applied since July 2007."),
    Area("GA_ATLANTA_70", "GA", GA_45, "FR_2015_21536", "2004-07-19", "2015-10-01", area="Atlanta"),
    Area("OH_78", "OH", "Butler, Clermont, Hamilton, Warren", "FR_2017_06889", "2007-05-25", "2017-04-07", area="Cincinnati"),
    Area("OH_78", "OH", "Clark, Greene, Miami, Montgomery", "FR_2017_06889", "2007-05-25", "2017-04-07", area="Dayton"),
    Area("ME_SOUTH_78", "ME", ME_SEVEN, "FR_2017_15049", "2000-06-01", "2015-05-01", area="Southern Maine", note="RFG replaced it in 2015."),
    Area("PA_PITTSBURGH_78", "PA", "Armstrong, Beaver, Butler, Fayette, Washington, Westmoreland", "FR_2018_27481", "1997-11-01", "2019-01-22", area="Pittsburgh"),
    Area("PA_PITTSBURGH_78", "PA", "Allegheny", "FR_2019_14258", "1997-11-01", "2019-07-05", area="Pittsburgh", note="Also under its own county rule from May 15, 1998."),
    Area("KS_KC_70", "KS", "Johnson, Wyandotte", "FR_2021_04763", "1997-05-02", "2021-04-12", area="Kansas City"),
    Area("MO_KC_70", "MO", "Clay, Jackson, Platte", "FR_2021_04764", "1997-01-01", "2021-04-12", area="Kansas City"),

    # --- California control periods (13 CCR 2262.4) -----------------------------------
    Area("CARB_A", "CA", "Imperial, Los Angeles, Orange, Riverside, San Bernardino, San Diego, Ventura", "CA_2262_4", "1996-03-01", area="Southern California"),
    Area("CARB_A", "CA", "Kern", "CA_2262_4", "1996-03-01", partial=True, area="Southern California", note="Eastern part."),
    Area("CARB_B", "CA", "Alpine, Inyo, Mono", "CA_2262_4", "1996-03-01", area="Great Basin"),
    Area("CARB_C", "CA", "Alameda, Amador, Butte, Calaveras, Colusa, Contra Costa, El Dorado, Fresno, Glenn, Kings, Madera, Marin, Mariposa, Merced, Napa, "
         "Nevada, Placer, Plumas, Sacramento, San Francisco, San Joaquin, San Mateo, Santa Clara, Shasta, Sierra, Solano, Stanislaus, Sutter, Tehama, "
         "Tulare, Tuolumne, Yolo, Yuba", "CA_2262_4", "1996-03-01", area="Bay Area, Central Valley and foothills"),
    Area("CARB_C", "CA", "Kern", "CA_2262_4", "1996-03-01", partial=True, area="Bay Area, Central Valley and foothills", note="Western part."),
    Area("CARB_C", "CA", "Sonoma", "CA_2262_4", "1996-03-01", partial=True, area="Bay Area, Central Valley and foothills", note="Southern part."),
    Area("CARB_D", "CA", "Del Norte, Humboldt, Lake, Lassen, Mendocino, Modoc, Siskiyou, Trinity", "CA_2262_4", "1996-03-01", area="Far north and north coast"),
    Area("CARB_D", "CA", "Sonoma", "CA_2262_4", "1996-03-01", partial=True, area="Far north and north coast", note="Northern part."),
    Area("CARB_E", "CA", "Monterey, San Benito, San Luis Obispo, Santa Barbara, Santa Cruz", "CA_2262_4", "1996-03-01", area="Central coast"),

    # --- Arizona and Nevada -----------------------------------------------------------
    Area("AZ_CBG", "AZ", "Maricopa", "AZ_49_541", "1998-06-10", area="Phoenix (Area A)", note="All of the county except tribal lands."),
    Area("AZ_CBG", "AZ", "Pinal, Yavapai", "AZ_49_541", None, partial=True, area="Phoenix (Area A)", note="Listed townships only, except tribal lands. Start date not found."),
    Area("NV_CBG", "NV", "Clark", "FR_2010_24135", None, "2010-09-27", area="Las Vegas", note="Start date not found."),
    Area("NV_CLARK_WINTER_RVP", "NV", "Clark", "NV_590_065", "2010-09-27", area="Las Vegas", note="October 1 to March 31."),
    Area("NV_E10_ONLY", "NV", "*", "NV_590_065", None, area="Nevada", note="Start date not found."),

    # --- State fuel quality rules that shape the ethanol allowance --------------------
    Area("VA_E10_ONLY", "VA", "*", "VA_425_20", "2017-08-24", area="Virginia"),
    Area("GA_ETHANOL_RULE", "GA", "*", "GA_40_20", None, area="Georgia", note="Start date not found."),
    *[Area(program, state, "*", source, since, area=name, note="Date of the text we read." if since else "Start date not found.")
      for program, state, source, since, name in [
          ("IL_E10_ONLY", "IL", "IL_850_60", "2016-09-16", "Illinois"), ("UT_E10_ONLY", "UT", "UT_R70", "2018-02-22", "Utah"),
          ("WA_E10_ONLY", "WA", "WA_16_662", "2016-10-22", "Washington"), ("CO_E10_ONLY", "CO", "CO_1101", "2025-01-01", "Colorado"),
          ("AL_E10_ONLY", "AL", "AL_80_1_16", "2008-03-26", "Alabama"), ("FL_ETHANOL_RULE", "FL", "FL_5J21", "2024-09-02", "Florida"),
          ("TN_ETHANOL_RULE", "TN", "TN_0080", "2020-06-03", "Tennessee"), ("WI_ETHANOL_RULE", "WI", "WI_94_210", "2024-03-01", "Wisconsin"),
          ("MO_ETHANOL_RULE", "MO", "MO_90_30", "2025-04-30", "Missouri"), ("IA_ETHANOL_RULE", "IA", "IA_214A", None, "Iowa")]],

    # --- Winter oxygenated gasoline ---------------------------------------------------
    Area("OXY_TUCSON", "AZ", "Pima", "AZ_49_541", None, partial=True, area="Tucson (Area B)", note="Start date not found."),
    Area("OXY_LAS_VEGAS", "NV", "Clark", "EPA_OXY", None, partial=True, area="Las Vegas", note="Start date and exact line not found."),
    Area("OXY_ALBUQUERQUE", "NM", "Bernalillo", "EPA_OXY", None, area="Albuquerque", note="Not Indian lands. Start date not found."),
    Area("OXY_EL_PASO", "TX", "El Paso", "TX_114_100", "1992-10-01", area="El Paso"),
    Area("OXY_LOS_ANGELES", "CA", "Imperial, Los Angeles, Orange, Riverside, San Bernardino, Ventura", "CA_2262_5", None, area="Los Angeles and Imperial", note="Start date not found."),
]


# --------------------------------------------------------------------------------------
# Waivers: dated periods in which a limit was lifted or changed
# --------------------------------------------------------------------------------------

RFG_ALL = ["RFG_MANDATORY", "RFG_SEVERE", "RFG_OPTIN"]
CARB_ALL = [f"CARB_{group}" for group in "ABCDE"]
FEDERAL_ALL = ["FED_90", "FED_78", "MIDWEST_NO_ALLOWANCE", *RFG_ALL]
NORTHEAST_90 = ["NY_90", "NJ_90", "CT_90", "RI_90", "ME_90", "VT_90"]
STATE_PLAN_ALL = ["TX_EAST_78", "TX_ELPASO_70", "MI_SE_70", "IN_CLARK_FLOYD_78", *NORTHEAST_90, "AZ_CBG", *CARB_ALL]
# State rules that EPA's E15 letters of 2022 to 2025 name as outside the waiver.
E15_LEFT_OUT = ["NY_90", "VT_90", "ME_90", "TX_EAST_78", "TX_ELPASO_70", "AZ_CBG", "NV_E10_ONLY", "IN_CLARK_FLOYD_78", "MI_SE_70"]
LOWER_48 = ["US48"]  # the lower 48 states and the District of Columbia


def override(programs: list[str], e0: float | None, e10: float | None, e15: float | None) -> Json:
    """Temporary limits for some programmes. Null means that the letter gives no number we could read."""
    return {"program_ids": programs, "rvp_max_psi": e0, "rvp_max_psi_e10": e10, "rvp_max_psi_e15": e15}


def waiver(wid: str, name: str, effect: str, issued: str, start: str, end: str, states: list[str], overrides: list[Json],
           sources: list[str], notes: str, counties: Json | None = None, left_out: list[str] | None = None) -> Json:
    """One waiver window. `counties` maps a state to county names; the build step adds FIPS codes. `left_out` lists state rules that the letter says it does not reach."""
    return {"id": wid, "name": name, "effect": effect, "issued": issued, "start": start, "end": end, "states": states,
            "counties": counties, "county_fips": None, "overrides": overrides, "left_out_program_ids": left_out or [], "source_ids": sources, "notes": notes}


# E15 windows: issued, first day, last day, letter opened (or None: dates from EPA's page only).
E15_WINDOWS: dict[int, list[tuple[str, str, str, str | None]]] = {
    2022: [("04-29", "05-01", "05-20", "LTR_2022_04_29"), ("05-19", "05-21", "06-10", None), ("06-09", "06-11", "06-30", None),
           ("06-29", "07-01", "07-20", None), ("07-19", "07-21", "08-09", None), ("08-08", "08-10", "08-29", None), ("08-26", "08-30", "09-15", None)],
    2023: [("04-28", "05-01", "05-20", "LTR_2023_04_28"), ("05-19", "05-21", "06-10", None), ("06-08", "06-11", "06-30", None),
           ("06-28", "07-01", "07-20", None), ("07-19", "07-21", "08-09", None), ("08-08", "08-10", "08-29", None), ("08-28", "08-30", "09-15", None)],
    2024: [("04-19", "05-01", "05-20", "LTR_2024_04_19"), ("05-17", "05-21", "06-09", None), ("06-06", "06-10", "06-29", None),
           ("06-26", "06-30", "07-19", None), ("07-18", "07-20", "08-08", None), ("08-07", "08-09", "08-29", None), ("08-27", "08-30", "09-15", None)],
    2025: [("04-28", "05-01", "05-20", "LTR_2025_04_28"), ("05-19", "05-21", "06-09", "LTR_2025_05_19"), ("06-05", "06-10", "06-29", "LTR_2025_06_05"),
           ("06-26", "06-30", "07-19", "LTR_2025_06_26"), ("07-17", "07-20", "08-08", "LTR_2025_07_17"), ("08-07", "08-09", "08-28", "LTR_2025_08_07"),
           ("08-27", "08-29", "09-15", "LTR_2025_08_27")],
}


def e15_waivers() -> list[Json]:
    """The summer E15 waivers of 2022 to 2025, one entry per 20-day window."""
    rows = []
    for year, windows in E15_WINDOWS.items():
        for number, (issued, start, end, opened) in enumerate(windows, 1):
            overrides = [override(["FED_90"], 9.0, 10.0, 10.0), override(["FED_78"], 7.8, 8.8, 8.8)]
            notes = "E15 gets the same extra 1.0 psi as E10. RFG areas and states that bar or narrow the allowance are not covered."
            if year == 2025:
                overrides.append(override(["MIDWEST_NO_ALLOWANCE"], 9.0, 10.0, 10.0))
                notes += " It also gave the seven Midwest states their E10 allowance back for the window."
            rows.append(waiver(f"E15_{year}_{number}", f"E15 summer waiver {year}, window {number}", "E15_GETS_E10_LIMIT", f"{year}-{issued}",
                               f"{year}-{start}", f"{year}-{end}", LOWER_48, overrides, [s for s in (opened, "EPA_WAIVERS") if s], notes, left_out=E15_LEFT_OUT))
    return rows


SINGLE_POOL = (9.0, 10.0, 10.0)
POOL_NOTE = "One national gasoline: 9.0 psi, or 10.0 psi with 9 to 15% ethanol, RFG areas included. State rules still bind unless the state followed."
STATE_NOTE = "Federal enforcement of state plan limits only. Each state decides about its own rule: see state_responses."


def national_2026() -> list[Json]:
    """The 2026 emergency waivers: first one national pool, then an early switch to winter gasoline, then Arizona alone."""
    pool = [override(FEDERAL_ALL + STATE_PLAN_ALL, *SINGLE_POOL)]
    rows = [
        waiver("NAT_2026_01A", "Single national pool: state plan limits", "STATE_FUEL_NOT_ENFORCED", "2026-03-25", "2026-03-25", "2026-04-13", LOWER_48,
               [override(STATE_PLAN_ALL, *SINGLE_POOL)], ["LTR_2026_03_25", "EPA_WAIVERS"], STATE_NOTE),
        waiver("NAT_2026_01B", "Single national pool: federal limits", "SINGLE_POOL_10PSI", "2026-03-25", "2026-05-01", "2026-05-20", LOWER_48,
               [override(FEDERAL_ALL, *SINGLE_POOL)], ["LTR_2026_03_25", "EPA_WAIVERS"], POOL_NOTE),
        waiver("NAT_2026_02", "Single national pool: state plan limits, renewal 1", "STATE_FUEL_NOT_ENFORCED", "2026-04-13", "2026-04-14", "2026-05-03", LOWER_48,
               [override(STATE_PLAN_ALL, *SINGLE_POOL)], ["LTR_2026_04_13"],
               STATE_NOTE + " Also lets blenders add butane to RBOB and lets CBOB be renamed RBOB if it meets the waiver limit."),
        waiver("NAT_2026_03", "Single national pool: state plan limits, renewal 2", "STATE_FUEL_NOT_ENFORCED", "2026-04-30", "2026-05-04", "2026-05-23", LOWER_48,
               [override(STATE_PLAN_ALL, *SINGLE_POOL)], ["LTR_2026_04_30"], STATE_NOTE),
        waiver("NAT_2026_03M", "Northern Michigan flood relief", "REGIONAL_RVP_RELIEF", "2026-04-30", "2026-04-30", "2026-05-05", ["MI"],
               [override(["FED_90"], 13.5, None, None)], ["LTR_2026_04_30"],
               "Winter gasoline up to 13.5 psi already on its way could still be delivered. The letter does not split the limit by ethanol content.",
               counties={"MI": "Cheboygan"}),
    ]
    for number, (issued, start, end, source) in enumerate([
            ("2026-05-19", "2026-05-21", "2026-06-09", "LTR_2026_05_19"), ("2026-06-09", "2026-06-10", "2026-06-29", "LTR_2026_06_09"),
            ("2026-06-29", "2026-06-30", "2026-07-19", "LTR_2026_06_29"), ("2026-07-17", "2026-07-20", "2026-08-08", "LTR_2026_07_17"),
            ("2026-07-30", "2026-08-09", "2026-08-28", "LTR_2026_07_30")], 3):
        rows.append(waiver(f"NAT_2026_{number + 1:02d}", f"Single national pool, renewal {number}", "SINGLE_POOL_10PSI", issued, start, end, LOWER_48,
                           pool, [source, "EPA_WAIVERS"], POOL_NOTE))
    rows += [
        waiver("NAT_2026_09A", "Single national pool, last days", "SINGLE_POOL_10PSI", "2026-08-20", "2026-08-29", "2026-08-31", LOWER_48, pool,
               ["LTR_2026_08_20", "EPA_WAIVERS"], POOL_NOTE),
        waiver("NAT_2026_09B", "Early winter gasoline", "EARLY_WINTER", "2026-08-20", "2026-09-01", "2026-09-15", LOWER_48,
               [override([*FEDERAL_ALL, "MI_SE_70", "IN_CLARK_FLOYD_78", *NORTHEAST_90], None, None, None)], ["LTR_2026_08_20", "EPA_WAIVERS"],
               "The limit became the ASTM D4814 class for September 16 in each place. ASTM's table by state is not public, so no number is given."),
        waiver("NAT_2026_09C", "Early winter gasoline: Texas", "EARLY_WINTER", "2026-08-20", "2026-09-01", "2026-09-17", ["TX"],
               [override(["TX_EAST_78", "TX_ELPASO_70"], 10.0, 11.0, 11.0)], ["LTR_2026_08_20", "TDLR_AUG_2026"], "ASTM D439-89 limit for September, as EPA restates it."),
        waiver("NAT_2026_09D", "Early winter gasoline: Arizona", "EARLY_WINTER", "2026-08-20", "2026-09-01", "2026-09-17", ["AZ"],
               [override(["AZ_CBG"], 9.0, 10.0, 10.0)], ["LTR_2026_08_20", "AZDA_2026_09_02"], "ASTM D439-89 limit for September. Arizona chose not to move early to winter gasoline."),
        waiver("STATE_2026_10T", "State plan limits: Texas to the end of its season", "STATE_FUEL_NOT_ENFORCED", "2026-09-08", "2026-09-18", "2026-10-01", ["TX"],
               [override(["TX_EAST_78"], 10.0, 11.0, 11.0)], ["LTR_2026_09_08", "EPA_WAIVERS"], "The letter misprints the last day as October 1, 2006."),
        waiver("STATE_2026_10C", "State plan limits: California", "STATE_FUEL_NOT_ENFORCED", "2026-09-08", "2026-09-18", "2026-10-07", ["CA"],
               [override(CARB_ALL, None, None, None)], ["LTR_2026_09_08"], "Moved to the ASTM D439-89 limits, which the letter does not give for California. " + STATE_NOTE),
        waiver("STATE_2026_10A1", "State plan limits: Arizona, September", "STATE_FUEL_NOT_ENFORCED", "2026-09-08", "2026-09-18", "2026-09-30", ["AZ"],
               [override(["AZ_CBG"], 9.0, 10.0, 10.0)], ["LTR_2026_09_08", "AZDA_2026_09_11"], "ASTM D439-89 limit for September."),
        waiver("STATE_2026_10A2", "State plan limits: Arizona, early October", "STATE_FUEL_NOT_ENFORCED", "2026-09-08", "2026-10-01", "2026-10-07", ["AZ"],
               [override(["AZ_CBG"], 10.0, 11.0, 11.0)], ["LTR_2026_09_08", "AZDA_2026_09_11"], "ASTM D439-89 limit for October."),
        waiver("STATE_2026_11C", "State plan limits: California", "STATE_FUEL_NOT_ENFORCED", "2026-09-29", "2026-10-08", "2026-10-27", ["CA"],
               [override(CARB_ALL, None, None, None)], ["LTR_2026_09_29", "CARB_ADV_2026"], "California lifted its own limits on September 28, 2026."),
        waiver("STATE_2026_11A", "State plan limits: Arizona", "STATE_FUEL_NOT_ENFORCED", "2026-09-29", "2026-10-08", "2026-10-27", ["AZ"],
               [override(["AZ_CBG"], 10.0, 11.0, 11.0)], ["LTR_2026_09_29", "AZDA_2026_10_02"], "ASTM D439-89 limit for October."),
        waiver("STATE_2026_12C", "State plan limits: California to the end of its season", "STATE_FUEL_NOT_ENFORCED", "2026-10-20", "2026-10-28", "2026-10-31", ["CA"],
               [override(CARB_ALL, None, None, None)], ["LTR_2026_10_20", "CARB_ADV_2026"], "California lifted its own limits on September 28, 2026."),
        waiver("STATE_2026_12A1", "State plan limits: Arizona, late October", "STATE_FUEL_NOT_ENFORCED", "2026-10-20", "2026-10-28", "2026-10-31", ["AZ"],
               [override(["AZ_CBG"], 10.0, 11.0, 11.0)], ["LTR_2026_10_20", "AZDA_2026_10_22"], "ASTM D439-89 limit for October."),
        waiver("STATE_2026_12A2", "State plan limits: Arizona, November", "STATE_FUEL_NOT_ENFORCED", "2026-10-20", "2026-11-01", "2026-11-16", ["AZ"],
               [override(["AZ_CBG"], 11.5, 12.5, 12.5)], ["LTR_2026_10_20", "AZDA_2026_10_22"], "ASTM D439-89 limit for November."),
        waiver("STATE_2026_13A1", "State plan limits: Arizona, late November", "STATE_FUEL_NOT_ENFORCED", "2026-11-10", "2026-11-17", "2026-11-30", ["AZ"],
               [override(["AZ_CBG"], 11.5, 12.5, 12.5)], ["LTR_2026_11_10", "AZDA_2026_11_12"], "ASTM D439-89 limit for November."),
        waiver("STATE_2026_13A2", "State plan limits: Arizona, early December", "STATE_FUEL_NOT_ENFORCED", "2026-11-10", "2026-12-01", "2026-12-06", ["AZ"],
               [override(["AZ_CBG"], 13.5, 14.5, 14.5)], ["LTR_2026_11_10", "AZDA_2026_11_12"], "ASTM D439-89 limit for December."),
        waiver("STATE_2026_14A", "State plan limits: Arizona, December", "STATE_FUEL_NOT_ENFORCED", "2026-12-02", "2026-12-07", "2026-12-26", ["AZ"],
               [override(["AZ_CBG"], 13.5, 14.5, 14.5)], ["LTR_2026_12_02", "AZDA_2026_12_04"], "ASTM D439-89 limit for December."),
        waiver("STATE_2026_15A", "State plan limits: Arizona, in force on the file date", "STATE_FUEL_NOT_ENFORCED", "2026-12-21", "2026-12-27", "2027-01-15", ["AZ"],
               [override(["AZ_CBG"], 13.5, 14.5, 14.5)], ["LTR_2026_12_21", "AZDA_2026_12_22"],
               "Conventional winter gasoline may be sold in Phoenix. Barrels in pipelines or certified by January 15, 2027 may be sold until used up."),
    ]
    return rows


TYLER_34 = ("Anderson, Angelina, Bowie, Cass, Cherokee, Fannin, Franklin, Freestone, Gregg, Harrison, Henderson, Hopkins, Houston, Hunt, Kaufman, Lamar, Leon, "
            "Limestone, Marion, Morris, Nacogdoches, Navarro, Panola, Rains, Red River, Robertson, Rusk, Sabine, San Augustine, Smith, Titus, Upshur, Van Zandt, Wood")
JOLIET_COUNTIES = {
    "IL": "Cook, DuPage, Grundy, Kane, Kendall, Lake, McHenry, Will", "IN": "Lake, Porter",
    "WI": "Kenosha, Milwaukee, Ozaukee, Racine, Washington, Waukesha",
    "MI": "Lenawee, Livingston, Macomb, Monroe, Oakland, St. Clair, Washtenaw, Wayne"}
PAGE_ONLY = "Dates and places from EPA's page. We did not open the letter, so the temporary limits are not given."


def regional_waivers() -> list[Json]:
    """Supply waivers after outages and storms: the record of what EPA has allowed when a region ran short."""
    relief = "REGIONAL_RVP_RELIEF"
    joliet = [override([*RFG_ALL, "MI_SE_70", "IN_CLARK_FLOYD_78"], 9.0, 10.0, 10.0)]
    joliet_later = [override([*RFG_ALL, "MI_SE_70"], 9.0, 10.0, 10.0)]
    return [
        waiver("REG_2014_MEMPHIS", "Memphis supply waiver", relief, "2014-06-06", "2014-06-06", "2014-06-26", ["TN"], [override(["FED_78"], None, None, None)],
               ["EPA_WAIVERS"], PAGE_ONLY, counties={"TN": "Shelby"}),
        waiver("REG_2016_GATN", "Atlanta and Nashville supply waiver", relief, "2016-09-14", "2016-09-14", "2016-09-15", ["GA", "TN"], [override(["FED_78"], None, None, None)],
               ["EPA_WAIVERS"], PAGE_ONLY, counties={"GA": ATLANTA_13, "TN": "Davidson, Rutherford, Sumner, Williamson, Wilson"}),
        waiver("REG_2017_PADD123", "PADDs 1, 2 and 3, September 2017", relief, "2017-08-31", "2017-08-31", "2017-09-15", ["PADD1", "PADD2", "PADD3"],
               [override(["FED_90", "FED_78", *RFG_ALL], None, None, None)], ["EPA_WAIVERS"], PAGE_ONLY + " Earlier letters covered Texas from August 25. Texas relief ran to October 1."),
        waiver("REG_2018_CAROLINAS", "North and South Carolina, September 2018", relief, "2018-09-11", "2018-09-11", "2018-09-15", ["NC", "SC"],
               [override(["FED_90"], None, None, None)], ["EPA_WAIVERS"], PAGE_ONLY),
        waiver("REG_2018_GA_VA", "Georgia and Virginia, September 2018", relief, "2018-09-12", "2018-09-12", "2018-09-15", ["GA", "VA"],
               [override(["FED_90", "FED_78", "RFG_OPTIN"], None, None, None)], ["EPA_WAIVERS"], PAGE_ONLY + " RFG relief in Richmond and Hampton Roads ran to September 30."),
        waiver("REG_2019_ALLEGHENY", "Allegheny County, Pennsylvania", relief, "2019-05-29", "2019-05-29", "2019-07-15", ["PA"], [override(["PA_PITTSBURGH_78"], None, None, None)],
               ["EPA_WAIVERS"], PAGE_ONLY + " Three letters in a row.", counties={"PA": "Allegheny"}),
        waiver("REG_2019_FL", "Florida, September 2019", relief, "2019-08-30", "2019-08-30", "2019-09-15", ["FL"], [override(["FED_90"], None, None, None)], ["EPA_WAIVERS"], PAGE_ONLY),
        waiver("REG_2020_COVID", "Pandemic: winter gasoline allowed for longer, nationwide", relief, "2020-03-27", "2020-05-01", "2020-05-20", LOWER_48,
               [override(["FED_90", "FED_78", *RFG_ALL], None, None, None)], ["EPA_WAIVERS"], PAGE_ONLY),
        waiver("REG_2021_COLONIAL_RFG", "Colonial Pipeline shutdown: RFG areas", relief, "2021-05-11", "2021-05-11", "2021-05-18", ["DC", "MD", "PA", "VA"],
               [override(RFG_ALL, None, None, None)], ["EPA_WAIVERS"], PAGE_ONLY),
        waiver("REG_2021_COLONIAL", "Colonial Pipeline shutdown: Southeast and Mid-Atlantic", relief, "2021-05-11", "2021-05-11", "2021-06-06",
               ["AL", "DE", "DC", "GA", "FL", "LA", "MD", "MS", "NC", "PA", "SC", "TN", "VA"], [override(["FED_90", *RFG_ALL], None, None, None)], ["EPA_WAIVERS"],
               PAGE_ONLY + " Two letters: May 11 and May 28. Only some Florida counties were covered."),
        waiver("REG_2021_IDA", "Hurricane Ida: Louisiana and Mississippi", relief, "2021-08-30", "2021-08-30", "2021-09-16", ["LA", "MS"], [override(["FED_90"], None, None, None)],
               ["EPA_WAIVERS"], PAGE_ONLY),
        waiver("REG_2022_TYLER", "Delek Tyler refinery outage: 34 Texas counties", relief, "2022-05-28", "2022-05-28", "2022-06-06", ["TX"],
               [override(["TX_EAST_78"], 9.0, 10.0, 10.0)], ["LTR_2022_05_28"], "Ten days while the refinery was down.", counties={"TX": TYLER_34}),
        waiver("REG_2022_WHITING", "bp Whiting refinery fire: four Midwest states", relief, "2022-08-27", "2022-08-27", "2022-09-15", ["IL", "IN", "MI", "WI"],
               [override(["FED_90", *RFG_ALL, "MI_SE_70", "IN_CLARK_FLOYD_78"], 11.5, 12.5, 12.5)], ["LTR_2022_08_27"], "Statewide, RFG areas and both state plans included."),
        waiver("REG_2023_BROWARD", "Broward County flooding: South Florida", relief, "2023-04-20", "2023-05-01", "2023-05-20", ["FL"],
               [override(["FED_90"], None, None, None)], ["LTR_2023_04_20"], "Tanks could turn over from winter gasoline more slowly. Refiners could not make more of it.",
               counties={"FL": "Broward, Miami-Dade, Palm Beach"}),
        waiver("REG_2023_EL_PASO", "Big Spring and El Paso refinery outages", relief, "2023-08-28", "2023-08-28", "2023-09-16", ["TX"], [override(["TX_ELPASO_70"], 9.0, 10.0, 10.0)],
               ["LTR_2023_08_28"], "Ran to the end of the El Paso season.", counties={"TX": "El Paso"}),
        waiver("REG_2023_IDALIA", "Hurricane Idalia: Florida", relief, "2023-08-30", "2023-08-30", "2023-09-15", ["FL"], [override(["FED_90"], 11.5, 12.5, 12.5)], ["LTR_2023_08_30"], "Statewide."),
        waiver("REG_2023_AZ_1", "Phoenix: refinery outages on the eastern supply route", relief, "2023-09-01", "2023-09-02", "2023-09-21", ["AZ"], [override(["AZ_CBG"], 10.0, 11.0, None)],
               ["LTR_2023_09_01"], "The extra 1.0 psi was for 9 to 10% ethanol. The cause was refineries that supply Phoenix through the pipeline from Texas."),
        waiver("REG_2023_AZ_2", "Phoenix: trouble on the western supply route", relief, "2023-09-21", "2023-09-22", "2023-09-23", ["AZ"], [override(["AZ_CBG"], 10.0, 11.0, None)],
               ["LTR_2023_09_21"], "Two more days. The cause was supply from California refineries through the western pipeline."),
        waiver("REG_2024_AZ", "Phoenix: western pipeline delay", relief, "2024-04-25", "2024-05-31", "2024-06-14", ["AZ"], [override(["AZ_CBG"], 9.0, 9.0, 9.0)],
               ["LTR_2024_04_25"], "At retail only: stations got two more weeks to sell 9.0 psi gasoline."),
        waiver("REG_2024_JOLIET_1", "ExxonMobil Joliet refinery outage: RFG and state plans", relief, "2024-07-31", "2024-08-01", "2024-08-20", ["IL", "IN", "MI", "WI"], joliet,
               ["LTR_2024_07_31"], "RFG areas in Illinois, Indiana and Wisconsin, and the Indiana and Michigan state plans. The refinery lost power on July 15, 2024."),
        waiver("REG_2024_JOLIET_2", "ExxonMobil Joliet refinery outage, extension 1", relief, "2024-08-13", "2024-08-13", "2024-09-01", ["IL", "IN", "MI", "WI"], joliet_later,
               ["LTR_2024_08_13"], "Chicago and Milwaukee RFG areas and the Michigan plan only. In Grundy and Kendall Counties, only the RFG townships.", counties=JOLIET_COUNTIES),
        waiver("REG_2024_JOLIET_3", "ExxonMobil Joliet refinery outage, extension 2", relief, "2024-08-28", "2024-08-28", "2024-09-15", ["IL", "IN", "MI", "WI"], joliet_later,
               ["LTR_2024_08_28"], "Same places, to the end of the season.", counties=JOLIET_COUNTIES),
    ]


def respond(state: str, programs: list[str], response: str, start: str | None, end: str | None, e0: float | None, e10: float | None, e15: float | None,
            sources: list[str], notes: str) -> Json:
    """What a state did with its own rule while a federal waiver ran. A state with no programme here has an empty list and is kept for information."""
    return {"state": state, "program_ids": programs, "response": response, "start": start, "end": end, "rvp_max_psi": e0, "rvp_max_psi_e10": e10,
            "rvp_max_psi_e15": e15, "source_ids": sources, "notes": notes}


STATE_RESPONSES: list[Json] = [
    respond("NY", ["NY_90"], "KEPT", "2026-05-01", "2026-09-15", 9.0, 9.0, 9.0, ["NY_2026"],
            "New York held its 9.0 psi limit. The source is a trade association letter that quotes the department. We found no later change."),
    respond("CA", CARB_ALL, "KEPT", "2026-03-25", "2026-09-27", 7.2, 7.2, 7.2, ["CARB_ADV_2026"], "California kept its limits until the Governor's letter of September 28, 2026."),
    respond("CA", CARB_ALL, "LIFTED", "2026-09-28", "2026-10-31", None, None, None, ["CARB_ADV_2026"], "Winter blend allowed until midnight on October 31, 2026. The advisory gives no number."),
    respond("TX", ["TX_EAST_78", "TX_ELPASO_70"], "LIFTED", "2026-04-01", "2026-08-31", 9.0, 10.0, 10.0, ["TCEQ_APR_2026", "TCEQ_AUG_2026", "TDLR_AUG_2026"],
            "Relief lasts 45 days beyond the end of the federal waiver."),
    respond("TX", ["TX_EAST_78", "TX_ELPASO_70"], "LIFTED", "2026-09-01", "2026-10-01", 10.0, 11.0, 11.0, ["TDLR_AUG_2026", "TCEQ_AUG_2026"], "To the end of the Texas season."),
    respond("MI", ["MI_SE_70"], "LIFTED", "2026-04-02", "2026-09-16", 9.0, 10.0, 10.0, ["MI_EO_2026", "MI_SJ60"],
            "The order matched the federal waiver. The legislature added 77 days after July 1; September 16 is our count."),
    respond("IN", ["IN_CLARK_FLOYD_78"], "LIFTED", "2026-04-13", "2027-08-14", 9.0, 10.0, 10.0, ["IN_26_150", "IN_26_150_ANALYSIS"],
            "An executive order stopped state enforcement on April 13, 2026, and an interim rule suspended the limit from June 15, 2026. The federal plan still holds the limit, "
            "so EPA can enforce it whenever no federal waiver runs."),
    respond("VT", ["VT_90"], "KEPT", "2026-05-01", "2026-05-11", 9.0, 9.0, 9.0, ["VT_EO_2026"], "The state rule stood until the executive order."),
    respond("VT", ["VT_90"], "LIFTED", "2026-05-12", "2026-09-15", 9.0, 10.0, None, ["VT_EO_2026"], "The order allows E10 up to 10.0 psi while federal waivers run."),
    respond("ME", ["ME_90"], "UNKNOWN", "2026-05-01", "2026-09-15", None, None, None, ["VT_EO_2026"],
            "No Maine statement was found. Vermont's order says some suppliers in Maine sold above 9.0 psi."),
    respond("GA", ["GA_ETHANOL_RULE"], "LIFTED", "2026-08-29", "2026-08-31", 9.0, 10.0, 10.0, ["GA_AUG_2026"], "Georgia adopted the federal limit, E15 included. We found no letter for the earlier waivers."),
    respond("GA", ["GA_ETHANOL_RULE"], "LIFTED", "2026-09-01", "2026-09-15", None, None, None, ["GA_AUG_2026"], "Winter gasoline allowed early."),
    respond("NV", ["NV_E10_ONLY"], "FOLLOWS_BY_RULE", "2026-03-25", "2026-09-15", None, None, None, ["NV_590_065", "LTR_2026_03_25"],
            "Nevada's rule gives way to a federal fuel waiver by its own words, so E15 got the federal figure. The 13.5 psi winter cap in Clark County does not give way."),
    respond("AZ", ["AZ_CBG"], "LIFTED", "2026-03-25", "2026-09-30", 9.0, 10.0, 10.0, ["AZDA_2026_03_25", "AZDA_LIST", "AZDA_2026_08_26", "AZDA_2026_09_02", "AZDA_2026_09_11"],
            "Arizona matched each federal renewal but did not move to winter gasoline early."),
    respond("AZ", ["AZ_CBG"], "LIFTED", "2026-10-01", "2026-10-31", 10.0, 11.0, 11.0, ["AZDA_2026_09_11", "AZDA_2026_10_02", "AZDA_2026_10_22"], "All of Arizona."),
    respond("AZ", ["AZ_CBG"], "LIFTED", "2026-11-01", "2026-11-30", 11.5, 12.5, 12.5, ["AZDA_2026_10_22", "AZDA_2026_11_12"], "All of Arizona."),
    respond("AZ", ["AZ_CBG"], "LIFTED", "2026-12-01", "2027-01-15", 13.5, 14.5, 14.5, ["AZDA_2026_11_12", "AZDA_2026_12_04", "AZDA_2026_12_22"],
            "In force on the file date. Suppliers of cleaner burning gasoline must still certify it."),

    # State limits that showed once EPA had lifted RFG.
    respond("NJ", ["NJ_90"], "KEPT", "2026-05-01", "2026-09-15", 9.0, 9.0, 9.0, ["STILLWATER_2026", "EMA_LIST_2026"],
            "New Jersey kept its 9.0 psi limit, with no room for ethanol. A consultant says so, and a national list of state waivers shows none for New Jersey. We found no state notice."),
    respond("CT", ["CT_90"], "KEPT", "2026-05-01", "2026-09-15", 9.0, 9.0, 9.0, ["STILLWATER_2026", "EMA_LIST_2026", "CT_2020"],
            "Connecticut kept its 9.0 psi limit, on the same evidence. In 2020 the state lifted the limit with a notice of its own. We found none for 2026."),
    respond("RI", ["RI_90"], "KEPT", "2026-05-01", "2026-08-31", 9.0, 10.0, 10.0, ["RI_PART_11", "RI_2026"],
            "The state's own limit already allows 10.0 psi with 9% ethanol or more, as the federal waiver did. An order of April 28, 2026 eased only the spring change of class, to May 20."),
    respond("RI", ["RI_90"], "UNKNOWN", "2026-09-01", "2026-09-15", None, None, None, ["RI_PART_11", "EMA_LIST_2026"], "We found no state order for the early switch to winter gasoline."),
    respond("MD", ["MD_RFG_74"], "LIFTED", "2026-05-01", "2026-09-15", 9.0, 10.0, 7.4, ["MD_2026"],
            "Maryland lifted its limit for blends with 9 to 10% ethanol, but not for E15. Its notice says that some suppliers had stopped serving the state."),
    respond("MD", ["MD_CECIL_83"], "LIFTED", "2026-05-01", "2026-09-15", 9.0, 10.0, 8.3, ["MD_2026", "MD_COMAR"], "The same notice. E15 stays at the limit in the rule."),

    # State fuel quality rules, which decide whether E15 could use the federal waiver.
    respond("VA", ["VA_E10_ONLY"], "LIFTED", "2026-04-24", "2026-08-31", 9.0, 10.0, 10.0, ["VA_2026"], "Virginia followed EPA's waiver, E15 included."),
    respond("VA", ["VA_E10_ONLY"], "LIFTED", "2026-09-01", "2026-09-15", None, None, None, ["VA_2026", "VA_ASSOC_2026"], "The memo followed EPA's waiver, so winter gasoline was allowed early."),
    respond("IL", ["IL_E10_ONLY"], "LIFTED", "2026-05-01", "2026-08-31", 9.0, 10.0, 10.0, ["IL_2026"], "Illinois said on March 26 that it would honor every EPA pressure waiver of 2026."),
    respond("IL", ["IL_E10_ONLY"], "LIFTED", "2026-09-01", "2026-09-15", None, None, None, ["IL_2026"], "Winter gasoline allowed early, on the same promise."),
    respond("MO", ["MO_ETHANOL_RULE"], "LIFTED", "2026-05-01", "2026-08-31", 9.0, 10.0, 10.0, ["MO_2026"], "Missouri applied EPA's waived limits to the whole state."),
    respond("MO", ["MO_ETHANOL_RULE"], "LIFTED", "2026-09-01", "2026-09-15", None, None, None, ["MO_2026"], "Winter gasoline allowed early."),
    *[respond("WI", ["WI_ETHANOL_RULE"], "LIFTED", f"{year}-05-01", f"{year}-09-15", 9.0, 10.0, 10.0, [source], "Wisconsin let blends of 9 to 15% ethanol use EPA's waiver. RFG was not covered.")
      for year, source in ((2024, "WI_2024"), (2025, "WI_2025"))],
    respond("WI", ["WI_ETHANOL_RULE"], "LIFTED", "2026-05-01", "2026-08-31", 9.0, 10.0, 10.0, ["WI_2026_03", "WI_2026_08"], "The same for 2026, RFG included, up to 10.0 psi."),
    respond("WI", ["WI_ETHANOL_RULE"], "LIFTED", "2026-09-01", "2026-09-15", None, None, None, ["WI_2026_08"], "Winter limits from September 1, with 1.0 psi more for blends of up to 15%."),
    respond("UT", ["UT_E10_ONLY"], "LIFTED", "2026-05-01", "2026-05-20", 9.0, 10.0, 10.0, ["UT_2026"], "Utah applied EPA's letter of March 25 across the state."),
    respond("UT", ["UT_E10_ONLY"], "UNKNOWN", "2026-05-21", "2026-09-15", None, None, None, ["UT_2026"], "We found no letter for EPA's later renewals."),
    respond("FL", ["FL_ETHANOL_RULE"], "LIFTED", "2026-05-01", "2026-07-29", 9.0, 10.0, 10.0, ["FL_5JER26"], "An emergency rule let E15 use the extra 1.0 psi for 90 days. July 29 is our count."),
    respond("FL", ["FL_ETHANOL_RULE"], "UNKNOWN", "2026-07-30", "2026-09-15", None, None, None, ["FL_5JER26"], "We found no second emergency rule for 2026."),
    respond("AL", ["AL_E10_ONLY"], "UNKNOWN", "2026-05-01", "2026-09-15", None, None, None, ["AL_2026"],
            "The environment department deferred to EPA. The rule belongs to the agriculture department, and we found nothing from it."),
    *[respond(state, [program], "UNKNOWN", "2026-05-01", "2026-09-15", None, None, None, ["EMA_LIST_2026"], "We found no state statement.")
      for state, program in (("CO", "CO_E10_ONLY"), ("WA", "WA_E10_ONLY"), ("TN", "TN_ETHANOL_RULE"), ("IA", "IA_ETHANOL_RULE"))],
    respond("PA", [], "LIFTED", "2026-05-01", "2026-08-31", 9.0, 10.0, 10.0, ["PA_2026"],
            "Pennsylvania stopped enforcing the ASTM pressure limit while EPA's waiver ran. State law follows EPA there, so no programme is needed."),
]


# --------------------------------------------------------------------------------------
# Federal rules, definitions, pools and blendstocks
# --------------------------------------------------------------------------------------

EXEMPT = ["AK", "HI", "PR", "VI", "GU", "AS", "MP"]

FEDERAL: Json = {
    "summary": "One 9.0 psi limit covers the lower 48 states in summer. Lower limits replace it in some areas, and the strictest limit in a place wins.",
    "summer_season": {
        "terminals_and_everyone_upstream": season("05-01", "09-15"), "stations_and_large_fleet_tanks": season("06-01", "09-15"),
        "note": "A longer season in a state plan replaces these dates. A large fleet tank is one of at least 550 gallons.", "source_ids": ["ECFR_1090_80"]},
    "limits": [
        {"id": "FED_90", "rvp_max_psi": 9.0, "rvp_max_psi_e10": 10.0, "where": "Everywhere else in the lower 48 states and the District of Columbia", "source_ids": ["ECFR_1090_215"]},
        {"id": "FED_78", "rvp_max_psi": 7.8, "rvp_max_psi_e10": 8.8, "where": "Table 1 areas; 9.0 psi gasoline may still be there in May", "source_ids": ["ECFR_1090_215", "FR_2024_31218"]},
        {"id": "RFG", "rvp_max_psi": 7.4, "rvp_max_psi_e10": 7.4, "where": "RFG covered areas. Programmes RFG_MANDATORY, RFG_SEVERE and RFG_OPTIN", "source_ids": ["ECFR_1090_215", "ECFR_1090_285"]}],
    "ethanol_allowance": {
        "extra_psi": 1.0, "min_ethanol_vol_pct": 9.0, "max_ethanol_vol_pct_in_cfr": 10.0, "max_ethanol_vol_pct_in_statute": 15.0,
        "rule": "The base gasoline must meet the 9.0 or 7.8 psi limit before the ethanol goes in. Then the blend may be 1.0 psi higher.",
        "not_allowed_for": "RFG, and gasoline under a state plan that bars the allowance.",
        "source_ids": ["ECFR_1090_215", "HR11270_TEXT"],
        "note": "The law of December 23, 2026 raised the upper bound to 15% ethanol. The CFR text we read still says 10%."},
    "exemptions": [
        {"states": ["AK", "HI", "PR", "VI"], "from": "Summer pressure limits, if the gasoline is marked and kept apart", "source_ids": ["ECFR_1090_620", "EPA_RVP"]},
        {"states": ["GU", "AS", "MP"], "from": "The gasoline standards of 40 CFR part 1090, subparts C and D", "source_ids": ["ECFR_1090_620"]},
        {"states": ["CA"], "from": "The rest of 40 CFR part 1090, because the state's own rules apply", "source_ids": ["ECFR_1090_625", "ECFR_1090_215"]}],
    "exempt_state_codes": EXEMPT,
    "outside_summer": {"rule": "EPA sets no pressure limit outside the summer season. State rules, mostly ASTM D4814 by reference, fill the gap.",
                       "source_ids": ["FR_2025_04751", "MD_COMAR", "GA_40_20", "VA_425_20", "NV_590_065"]},
    "sulfur": {"average_ppm": 10.0, "refinery_gate_cap_ppm": 80.0, "downstream_cap_ppm": 95.0, "effective_year": 2017,
               "note": "The 10 ppm figure is a yearly average for each manufacturer, not a cap on each gallon. A batch at 80 ppm can be legal.",
               "source_ids": ["ECFR_1090_205", "EPA_SULFUR"]},
    "benzene": {"average_vol_pct": 0.62, "max_average_without_credits_vol_pct": 1.3, "source_ids": ["ECFR_1090_210"]},
    "reformulated_gasoline": {
        "summer_rvp_max_psi": 7.4, "rvp_cap_since": "2021-01-01", "programme_start": "1995-01-01", "butane_blending_in_summer": False,
        "share_of_us_gasoline_pct": 25, "states_with_some_rfg": 17,
        "how_an_area_joins": "The Clean Air Act named it, EPA rated it Severe for ozone (it joins one year later), or a governor asked.",
        "note": "RFG and ordinary gasoline now differ in law only in summer: the 7.4 psi cap, no ethanol allowance and no butane or pentane blending.",
        "source_ids": ["EPA_RFG", "FR_2020_23164", "ECFR_1090_220", "ECFR_1090_290"]},
    "moving_barrels_between_grades": [
        {"rule": "In winter, RFG and conventional gasoline swap freely, and so do RBOB and CBOB.", "source_ids": ["ECFR_1090_1010"]},
        {"rule": "In summer, a grade may move without a new certificate only to an area with a looser limit, or to winter use.", "source_ids": ["ECFR_1090_1010"]},
        {"rule": "Summer conventional gasoline, summer CBOB or any winter gasoline can become summer RFG or RBOB only if it is tested at 7.4 psi or less.", "source_ids": ["ECFR_1090_1010"]},
        {"rule": "California gasoline must be kept apart from other gasoline. It may leave the state if the seller recertifies it or renames it as RFG or conventional gasoline.", "source_ids": ["ECFR_1090_625", "ECFR_1090_1010"]},
        {"rule": "Finished gasoline may not be renamed as a blendstock.", "source_ids": ["ECFR_1090_1010"]},
        {"rule": "Low-pressure state gasoline may be sold in an RFG area if it meets 7.4 psi.", "source_ids": ["FR_2020_23164"]}],
    "labels_on_transfer_documents": {
        "rule": "Each transfer document above the station must carry the federal name of the grade. A trader can read the pool from it.",
        "labels": [
            {"label": "9.0 psi CBOB", "used_for": "Ordinary areas, with the ethanol allowance"},
            {"label": "7.8 psi CBOB", "used_for": "Federal 7.8 psi areas, with the ethanol allowance"},
            {"label": "Low-RVP CBOB", "used_for": "Areas that lost the ethanol allowance under 40 CFR 1090.215(b)(3)(ii): the seven Midwest states until December 2026"},
            {"label": "SIP-controlled summer CBOB", "used_for": "Areas with a limit in a state plan, such as Detroit, East Texas and El Paso. The document must show the state limit"},
            {"label": "RBOB", "used_for": "RFG areas. It may also go to conventional areas"},
            {"label": "California gasoline", "used_for": "California only, unless it is recertified or renamed"}],
        "source_ids": ["ECFR_1090_1010", "ECFR_1090_1110"]},
    "e15_vehicle_limit": {"rule": "Blends above 10% ethanol are barred in model year 2000 and older cars, motorcycles, heavy-duty gasoline engines and nonroad equipment.",
                          "source_ids": ["ECFR_1090_230"]},
}

DEFINITIONS: list[Json] = [
    {"term": "RBOB", "name": "Reformulated blendstock for oxygenate blending", "barrel_product_id": "RBOB",
     "definition": "Gasoline base made for reformulated gasoline areas. It becomes finished gasoline when ethanol is added.", "source_ids": ["ECFR_1090_80", "EIA_GLOSS_R"]},
    {"term": "CBOB", "name": "Conventional blendstock for oxygenate blending", "barrel_product_id": "CBOB",
     "definition": "Gasoline base made for every area outside the reformulated programme. It becomes finished gasoline when ethanol is added.", "source_ids": ["ECFR_1090_80", "EIA_GLOSS_C"]},
    {"term": "CARBOB", "name": "California reformulated blendstock for oxygenate blending", "barrel_product_id": "GASOLINE_BC",
     "definition": "A petroleum base that becomes legal California gasoline once a stated type and share of oxygenate is added.",
     "note": "The EIA pages we read do not say how EIA files it, so BARREL uses the general blending-component id.", "source_ids": ["CA_2260", "CA_2266_5"]},
    {"term": "AZRBOB", "name": "Arizona reformulated blendstock for oxygenate blending", "barrel_product_id": "GASOLINE_BC",
     "definition": "The base for Phoenix's cleaner burning gasoline, made to be mixed with 10% ethanol.", "source_ids": ["KM_3_7", "AZ_R3_7_708"]},
    {"term": "GTAB", "name": "Gasoline treated as blendstock", "barrel_product_id": "GASOLINE_BC",
     "definition": "Imported gasoline that the importer treats as a component. The importer keeps title, blends it at or beside the import terminal, and certifies the result.",
     "source_ids": ["ECFR_1090_80", "ECFR_1090_1615", "EIA_GLOSS_G"]},
    {"term": "Conventional gasoline", "name": "Conventional gasoline (CG)", "barrel_product_id": "GASOLINE_CONV",
     "definition": "Gasoline that is not certified as reformulated.", "source_ids": ["ECFR_1090_80", "EIA_GLOSS_C"]},
    {"term": "Reformulated gasoline", "name": "Reformulated gasoline (RFG)", "barrel_product_id": "GASOLINE_RFG",
     "definition": "Gasoline certified to the RFG standards. In summer that means 7.4 psi at most, with or without ethanol.", "source_ids": ["ECFR_1090_80", "ECFR_1090_215"]},
    {"term": "RVP", "name": "Reid vapor pressure", "barrel_product_id": None,
     "definition": "How readily gasoline evaporates, in pounds per square inch at 100 F. Lower means less smog and less butane in the blend.",
     "source_ids": ["EPA_RVP", "ME_CH119"]},
    {"term": "Regular", "name": "Regular gasoline", "barrel_product_id": "GASOLINE", "definition": "Octane (AKI) of at least 85 and below 88 in EIA data. Stations usually sell 87.",
     "octane_aki_min": 85.0, "octane_aki_max_below": 88.0, "source_ids": ["EIA_GLOSS_R", "EIA_OCTANE"]},
    {"term": "Midgrade", "name": "Midgrade gasoline", "barrel_product_id": "GASOLINE", "definition": "Octane (AKI) from 88 to 90 in EIA data. Stations usually sell 89 or 90.",
     "octane_aki_min": 88.0, "octane_aki_max": 90.0, "source_ids": ["EIA_GLOSS_M", "EIA_OCTANE"]},
    {"term": "Premium", "name": "Premium gasoline", "barrel_product_id": "GASOLINE", "definition": "Octane (AKI) above 90 in EIA data. Stations usually sell 91 to 94.",
     "octane_aki_min_above": 90.0, "source_ids": ["EIA_GLOSS_O", "EIA_OCTANE"]},
    {"term": "AKI", "name": "Anti-knock index, (R+M)/2", "barrel_product_id": None, "definition": "The average of research octane and motor octane. It is the number on the pump.", "source_ids": ["FTC_306"]},
    {"term": "E0", "name": "Gasoline without ethanol", "barrel_product_id": "GASOLINE", "definition": "No ethanol.", "ethanol_vol_pct_max": 0.0, "source_ids": ["ECFR_1090_80"]},
    {"term": "E10", "name": "Ordinary ethanol blend", "barrel_product_id": "GASOLINE_FIN", "definition": "At least 9% and no more than 10% ethanol by volume.",
     "ethanol_vol_pct_min": 9.0, "ethanol_vol_pct_max": 10.0, "source_ids": ["ECFR_1090_80"]},
    {"term": "E15", "name": "Higher ethanol blend", "barrel_product_id": "GASOLINE_FIN", "definition": "More than 10% and no more than 15% ethanol by volume.",
     "ethanol_vol_pct_min_above": 10.0, "ethanol_vol_pct_max": 15.0, "source_ids": ["ECFR_1090_80"]},
    {"term": "Tier 3 sulfur", "name": "Tier 3 gasoline sulfur standard", "barrel_product_id": None,
     "definition": "A yearly average of 10 ppm sulfur for each manufacturer, with caps of 80 ppm leaving the refinery and 95 ppm downstream.", "source_ids": ["ECFR_1090_205", "EPA_SULFUR"]},
]


def pool(pid: str, name: str, neat: float | None, e10: float | None, product: str, where: str, grades: str, sources: list[str], notes: str, basis: str = "operator document") -> Json:
    """One summer blendstock that cannot stand in for another without a change of quality."""
    return {"id": pid, "name": name, "neat_rvp_max_psi": neat, "neat_basis": basis, "finished_rvp_max_psi_e10": e10, "barrel_product_id": product,
            "serves": where, "operator_grades": grades, "source_ids": sources, "notes": notes}


POOLS: list[Json] = [
    pool("CBOB_90", "Ordinary summer CBOB", 9.0, 10.0, "CBOB", "The default pool: most of the Southeast, Midwest, Plains and Mountain states",
         "Buckeye 307/308; Energy Transfer 87CB100; ONEOK V; Explorer 32/42 and 31/41; Products (SE) L2", ["BPL_63", "ET_SPECS", "OKE_V", "EXPL_CODES", "EXPL_RVP", "PPL_3"],
         "The loosest and largest pool. Explorer's 8.8 psi grade (31/41) belongs here: it is 9.0 psi gasoline with a 0.2 psi margin for the spring turn at Chicago."),
    pool("CBOB_78_STATE", "7.8 psi CBOB for areas with no ethanol allowance", 7.8, 9.0, "CBOB", "Upstate New York, Maine and Vermont. Prepared for the Midwest in 2025. In summer 2026 also New Jersey, Connecticut and the rest of New York",
         "Buckeye 327/328; Energy Transfer 87CB90; ONEOK V78; Explorer 38/48", ["BPL_63", "BPL_EAST_2027", "ET_SPECS", "OKE_V78", "EXPL_CODES", "NJ_25_3", "CT_174_20", "STILLWATER_2026"],
         "The limit is on the finished blend, so the base is made about 1.2 psi lower. When EPA lifted RFG in 2026, New York, New Jersey and Connecticut kept their own 9.0 psi limits, so all three needed this quality."),
    pool("CBOB_78_FEDERAL", "7.8 psi CBOB for federal 7.8 psi areas", 7.8, 8.8, "CBOB", "Reno, Portland, Salem, Beaumont-Port Arthur, Salt Lake City; southern Indiana before its suspension",
         "Energy Transfer 87CB90 on its Hebert system, near Beaumont; Kinder Morgan tanks at Reno and Portland", ["ET_SPECS", "KM_5_1", "EXPL_SEC3", "ECFR_1090_215"],
         "The base must meet 7.8 psi and the blend 8.8 psi. Ethanol can add more than 1.0 psi, so a barrel that ends at 9.0 fits New York but not Reno."),
    pool("CBOB_70_DETROIT", "Detroit CBOB", 7.0, 8.0, "CBOB", "Eight counties of Southeast Michigan", "Buckeye 337/338; Energy Transfer 87CB80",
         ["BPL_63", "BPL_MIDWEST_2027", "ET_SPECS"], "Buckeye's 2027 calendar shows 6.8 psi, a 0.2 psi safety margin."),
    pool("CBOB_66_EAST_TEXAS", "East Texas CBOB", 6.6, 7.8, "CBOB", "89 counties of east and central Texas", "ONEOK V66; Energy Transfer 87CB78; Explorer 30/40",
         ["OKE_V66", "ET_SPECS", "EXPL_CODES"], "Austin, San Antonio, Corpus Christi and Waco draw from this pool, not Houston or Dallas."),
    pool("RBOB_74", "Summer RBOB", 6.4, 7.4, "RBOB", "RFG areas outside California", "Buckeye 532/535; Explorer 3C/4C; ONEOK NR and VRM; Products (SE) F1; Energy Transfer 87RB74",
         ["FR_2024_04023", "BPL_63", "EXPL_SEC3", "OKE_NR", "OKE_VRM", "PPL_3", "ET_SPECS"],
         "Operators test the finished blend and give no neat limit. The 6.4 psi figure is EPA's own round number. RBOB can go anywhere outside California and Phoenix, at a cost.", basis="EPA estimate"),
    pool("CARBOB_599", "Summer CARBOB", 5.99, 7.2, "GASOLINE_BC", "All of California", "Kinder Morgan A1/B1", ["CA_2266_5", "KM_3_4", "KM_5_1", "CA_2262"],
         "Also limits aromatics, olefins, benzene, sulfur and distillation, so ordinary gasoline cannot be trimmed to fit. The finished cap is 7.20 psi; producers aim at 7.00.", basis="state rule"),
    pool("AZRBOB_57", "Summer AZRBOB", 5.7, 7.0, "GASOLINE_BC", "Phoenix", "Kinder Morgan X9/Z9; ONEOK AZ9", ["KM_3_7", "KM_5_1", "OKE_AZ", "AZ_R3_7_751"],
         "The lowest pressure of any large market. It also has to pass Arizona's recipe tests."),
    pool("CBOB_57_EL_PASO", "El Paso CBOB", 5.7, 7.0, "CBOB", "El Paso", "ONEOK V3S", ["OKE_V3S", "TX_115_252"], "Same pressure as Phoenix but no recipe rules."),
]
POOL_IDS = {p["id"] for p in POOLS}

BLENDSTOCKS: list[Json] = [
    {"id": "CBOB", "barrel_product_id": "CBOB", "pool_ids": ["CBOB_90", "CBOB_78_STATE", "CBOB_78_FEDERAL", "CBOB_70_DETROIT", "CBOB_66_EAST_TEXAS", "CBOB_57_EL_PASO"],
     "notes": "One name, six summer pressures. A CBOB price or stock figure does not say which.", "source_ids": ["ECFR_1090_80", "ET_SPECS"]},
    {"id": "RBOB", "barrel_product_id": "RBOB", "pool_ids": ["RBOB_74"], "notes": "The strictest of the federal grades. It can always replace a looser one outside California and Phoenix.",
     "source_ids": ["ECFR_1090_80", "ECFR_1090_1010"]},
    {"id": "CARBOB", "barrel_product_id": "GASOLINE_BC", "pool_ids": ["CARBOB_599"],
     "limits": {"rvp_max_psi": 5.99, "sulfur_max_ppm": 21.0, "benzene_max_vol_pct": 1.22, "aromatics_max_vol_pct": 38.7, "olefins_max_vol_pct": 11.1, "t50_max_f": 232.0, "t90_max_f": 335.0},
     "notes": "These are the caps on the base before ethanol. The T50 cap is 237 F outside summer.", "source_ids": ["CA_2266_5", "KM_3_4"]},
    {"id": "AZRBOB", "barrel_product_id": "GASOLINE_BC", "pool_ids": ["AZRBOB_57"],
     "limits": {"rvp_max_psi": 5.7, "sulfur_max_ppm": 89.0, "aromatics_max_vol_pct": 55.0, "olefins_max_vol_pct": 27.5},
     "winter_limits": {"rvp_max_psi": 8.0, "sulfur_max_ppm": 89.0, "aromatics_max_vol_pct": 33.1, "olefins_max_vol_pct": 11.1, "t50_max_f": 237.0, "t90_max_f": 335.0},
     "notes": "Winter is the tighter recipe and summer the tighter pressure.", "source_ids": ["KM_3_7"]},
    {"id": "GTAB", "barrel_product_id": "GASOLINE_BC", "pool_ids": [], "notes": "A way to bring in off-specification gasoline and fix it at the import terminal.", "source_ids": ["ECFR_1090_1615"]},
    {"id": "ETHANOL", "barrel_product_id": "ETHANOL", "pool_ids": [], "limits": {"denaturant_max_vol_pct": 3.0}, "notes": "Mixed into the blendstock near the point of sale, usually at 10%.",
     "source_ids": ["ECFR_1090_270", "KM_3_4"]},
]

CARFG3: Json = {
    "summary": "California Phase 3 limits. Producers meet the flat limits, the averages with caps, or an approved alternative recipe. The caps bind everyone downstream.",
    "limits": [
        {"property": "RVP", "unit": "psi", "flat": 7.0, "flat_without_ethanol": 6.9, "average": None, "cap_low": 6.4, "cap_high": 7.2, "when": "Regional control period only"},
        {"property": "Sulfur", "unit": "ppm", "flat": 20.0, "average": 15.0, "cap_high": 20.0},
        {"property": "Benzene", "unit": "vol%", "flat": 0.8, "average": 0.7, "cap_high": 1.1},
        {"property": "Aromatics", "unit": "vol%", "flat": 25.0, "average": 22.0, "cap_high": 35.0},
        {"property": "Olefins", "unit": "vol%", "flat": 6.0, "average": 4.0, "cap_high": 10.0},
        {"property": "T50", "unit": "F", "flat": 213.0, "average": 203.0, "cap_high": 220.0},
        {"property": "T90", "unit": "F", "flat": 305.0, "average": 295.0, "cap_high": 330.0},
        {"property": "Oxygen", "unit": "wt%", "flat_low": 1.8, "flat_high": 2.2, "average": None, "cap_low": 0.0, "cap_high": 3.5,
         "note": "The cap is 3.7 for blends with up to 10% ethanol. A 1.8 minimum applies in winter in the Los Angeles area and Imperial County."}],
    "ethanol_max_vol_pct": 10.0, "mtbe": "banned",
    "e15": "A 2025 state law (AB 30) authorised E15. CARB adopted E15 rules on September 24, 2026; a revised text was out for comment until December 18, 2026, "
           "so the final rule text is pending. The draft gives E15 no extra pressure.",
    "source_ids": ["CA_2262", "CA_2262_5", "CA_AB30", "CA_SB795", "CARB_E15", "CARB_E15_RULE"],
}

AZ_RECIPES: Json = {
    "summary": "Arizona cleaner burning gasoline follows one of two recipes.",
    "type_1": "Federal model test, May 1 to September 15: at least 27.5% lower volatile emissions and 5.5% lower nitrogen oxides.",
    "type_2": {"sulfur_max_ppm": 40.0, "aromatics_max_vol_pct": 25.0, "olefins_max_vol_pct": 6.0, "t90_max_f": 300.0, "t50_max_f": 210.0,
               "note": "Or an alternative recipe that passes the state's predictive model. Only this type is legal from November 1 to March 31."},
    "oxygen_max_wt_pct": 5.8, "source_ids": ["AZ_R3_7_751", "AZ_3_3493"],
}

# --------------------------------------------------------------------------------------
# E15 and the Midwest
# --------------------------------------------------------------------------------------

QUALITY_RULE, IN_PLAN, STATE_LAW = "State fuel quality rule", "Rule in the federal plan", "State law"
WINTER_1_TO_ANY = "Blends with 1% ethanol or more: 1.0 psi in classes A to D and 0.5 psi in class E"

# What each kind of summer rule means for the e15_rule of its programme. The build checks that the two agree.
SUMMER_RULES = {
    "E10_ONLY": ("E10_ONLY", "Only 9 to 10% ethanol gets the extra 1.0 psi. E15 must meet the base limit."),
    "FOLLOWS_EPA": ("FEDERAL_ALLOWANCE", "The state takes EPA's range, or covers 15% ethanol by its own words. E15 gets the extra 1.0 psi from summer 2027."),
    "NOT_IN_STATE_TEXT": ("UNKNOWN", "The state gives blends extra pressure only outside summer. In summer, E10 at 10.0 psi rests on federal law and ASTM D4814, and E15 is unknown."),
    "UNCLEAR": ("UNKNOWN", "The state's words do not settle whether E15 gets the extra 1.0 psi."),
}


def state_rule(state: str, program: str | None, where: str, summer: str, kind: str, detail: str, winter: str | None, sources: list[str]) -> Json:
    """How much extra pressure one state's own rule gives to ethanol blends, in summer and outside it."""
    return {"state": state, "program_id": program, "where": where, "summer_rule": summer, "summer_detail": detail, "winter_rule": winter, "kind_of_rule": kind, "source_ids": sources}


E15: Json = {
    "summary": "E15 could not use the extra 1.0 psi until 2019. Court and waiver decisions kept it alive year by year until Congress made it permanent on December 23, 2026.",
    "allowance_periods": [
        {"start": "2019-05-30", "end": "2021-09-17", "basis": "EPA rule",
         "note": "A court struck the rule down on July 2, 2021; its order took effect on September 17, 2021, after that summer.", "source_ids": ["FR_2019_11653", "FR_2024_04023"]},
        *[{"start": f"{year}-05-01", "end": f"{year}-09-15", "basis": "Emergency waivers", "note": f"Back-to-back EPA waivers for summer {year}.", "source_ids": ids}
          for year, ids in [(2022, ["LTR_2022_04_29", "EPA_WAIVERS"]), (2023, ["LTR_2023_04_28", "EPA_WAIVERS"]), (2024, ["LTR_2024_04_19", "EPA_WAIVERS"]),
                            (2025, ["LTR_2025_04_28", "EPA_WAIVERS"]), (2026, ["LTR_2026_03_25", "EPA_WAIVERS"])]],
        {"start": "2026-12-23", "end": None, "basis": "Statute", "note": "The Clean Air Act now gives the extra 1.0 psi to blends of 10 to 15% ethanol. First summer: 2027.",
         "source_ids": ["HR11270_TEXT", "WH_SIGNED"]}],
    "statute": {
        "name": "Farm, Food, and National Security Act of 2026 (H.R. 11270), section 12808", "signed": "2026-12-23", "public_law_number": None,
        "changes": ["The ethanol allowance now covers 10 to 15% ethanol, not only 10%.",
                    "Pressure limits inside older E15 waivers no longer apply if the blend meets the other pressure rules.",
                    "States that gave up the allowance by a request filed after January 1, 2022 get it back for 10 to 15% ethanol.",
                    "A governor may still opt out, but only with a new request filed after the law."],
        "not_changed": "RFG areas, California, Phoenix and state plan limits that bar the allowance.",
        "status_of_epa_rules": "On the date of this file, 40 CFR 1090.215 did not reflect the law and we found no EPA guidance.",
        "source_ids": ["HR11270_TEXT", "HR11270_STATUS", "WH_SIGNED", "ECFR_1090_215"]},
    "summer_rule_meanings": {name: text for name, (_, text) in SUMMER_RULES.items()},
    "state_rules": [
        state_rule("NV", "NV_E10_ONLY", "Statewide", "E10_ONLY", IN_PLAN, "June 1 to September 15.", "Blends of up to 15%: 1.0 psi. Clark County stays at 13.5 psi, blends included.", ["NV_590_065", "LTR_2024_04_19"]),
        state_rule("MI", "MI_SE_70", "Southeast Michigan", "E10_ONLY", IN_PLAN, "June 1 to September 15.", None, ["LTR_2024_04_19", "FR_E7_1421"]),
        state_rule("IN", "IN_CLARK_FLOYD_78", "Clark and Floyd Counties", "E10_ONLY", IN_PLAN, "May 1 to September 15. Suspended by the state until August 14, 2027.", None, ["LTR_2024_04_19", "IN_13_3_5"]),
        state_rule("VA", "VA_E10_ONLY", "Statewide", "E10_ONLY", QUALITY_RULE, "June 1 to September 15.", WINTER_1_TO_ANY + ".", ["VA_425_20"]),
        state_rule("IL", "IL_E10_ONLY", "Statewide", "E10_ONLY", QUALITY_RULE, "June 1 to September 15, through the 2016 edition of NIST Handbook 130.", WINTER_1_TO_ANY + ".", ["IL_850_60", "HB130_2016"]),
        state_rule("UT", "UT_E10_ONLY", "Statewide", "E10_ONLY", QUALITY_RULE, "June 1 to September 15.", "Blends of 1 to 15%: 1.0 psi in classes A to D and 0.5 psi in class E.", ["UT_R70"]),
        state_rule("WA", "WA_E10_ONLY", "Statewide", "E10_ONLY", QUALITY_RULE, "June 1 to September 15.", "Blends of 1 to 10%: 1.0 psi. E15 gets none.", ["WA_16_662"]),
        state_rule("CO", "CO_E10_ONLY", "Statewide", "E10_ONLY", QUALITY_RULE, "All year. RFG at stations gets none from June 1 to September 15.", "Blends of 9 to 10%: 1.0 psi.", ["CO_1101"]),
        state_rule("AL", "AL_E10_ONLY", "Statewide", "E10_ONLY", QUALITY_RULE, "All year.", "Blends of 9 to 10%: 1.0 psi.", ["AL_80_1_16"]),
        state_rule("IA", "IA_ETHANOL_RULE", "Statewide", "NOT_IN_STATE_TEXT", STATE_LAW, "A 2022 act struck the summer clause for 9 to 10% ethanol.", "Blends with at least 9%: 1.0 psi.", ["IA_214A", "IA_2022_ACT"]),
        state_rule("MO", "MO_ETHANOL_RULE", "Statewide", "NOT_IN_STATE_TEXT", QUALITY_RULE, "Changed in April 2025 to match EPA's removal of the allowance. The state says that it follows EPA in summer.",
                   "Blends of 1 to 15%: 1.0 psi in classes A to D and 0.5 psi in class E. At terminals this stops on April 30.", ["MO_90_30", "MO_2026"]),
        state_rule("WI", "WI_ETHANOL_RULE", "Statewide", "NOT_IN_STATE_TEXT", QUALITY_RULE, "The state suspended enforcement while EPA's waivers ran in 2024, 2025 and 2026.", "Blends with 1% or more, E15 included: 1.0 psi in every class.",
                   ["WI_94_210", "WI_94_FINAL", "WI_2024", "WI_2025", "WI_2026_03"]),
        state_rule("GA", "GA_ETHANOL_RULE", "Statewide", "UNCLEAR", QUALITY_RULE, "The 2020 text names 9 to 10% ethanol, all year. A proposal of November 2025 would follow EPA; adoption not confirmed.",
                   "Blends of 9 to 10%: 1.0 psi in the 2020 text.", ["GA_40_20", "GA_NOTICE_2025", "GA_AUG_2026"]),
        state_rule("FL", "FL_ETHANOL_RULE", "Statewide", "UNCLEAR", QUALITY_RULE, "Blends get what EPA allows and ASTM D4814-24 sets out. E15 needed an emergency rule in 2026.",
                   "Blends with 1% or more: 1.0 psi. At terminals this stops on April 30.", ["FL_5J21", "FL_5JER26"]),
        state_rule("TN", "TN_ETHANOL_RULE", "Statewide", "UNCLEAR", QUALITY_RULE, "It names 9 to 10% ethanol from June 1 to September 15, but yields to federal law where that conflicts with an ASTM standard.", WINTER_1_TO_ANY + ".", ["TN_0080"]),
        state_rule("AZ", None, "Outside Phoenix", "FOLLOWS_EPA", QUALITY_RULE, "At least 9% ethanol, and no more than federal law allows.", "The same.", ["AZ_R3_7_708"]),
        state_rule("MD", None, "Outside the RFG counties", "FOLLOWS_EPA", QUALITY_RULE, "Any blend with at least 9% ethanol.", "The same: 1.0 psi.", ["MD_COMAR", "MD_COMAR_DEF"]),
        state_rule("MN", None, "Statewide", "FOLLOWS_EPA", STATE_LAW, "Blends must meet 40 CFR part 1090.", "Either the base or the blend must meet ASTM D4814.", ["MN_239_761"]),
        state_rule("NC", None, "Statewide", "FOLLOWS_EPA", QUALITY_RULE, "Blends of 9 to 15%, all year.", "The same: 1.0 psi.", ["NC_42_0201"]),
        state_rule("OR", None, "Statewide", "FOLLOWS_EPA", QUALITY_RULE, "Any blend, if it also meets 40 CFR 1090.215.", "Any blend: 1.0 psi.", ["OR_603_027"]),
        state_rule("PA", None, "Statewide", "FOLLOWS_EPA", STATE_LAW, "Fuel must meet EPA's volatility rules and NIST Handbook 130, as the state's 2026 guidance describes the law.", "Left to ASTM D4814.", ["PA_2026", "HB130_2026"]),
        state_rule("RI", "RI_90", "Statewide", "FOLLOWS_EPA", IN_PLAN, "10.0 psi for any blend with at least 9% ethanol. RFG is stricter in a normal summer.", None, ["RI_PART_11"]),
        state_rule("SD", None, "Statewide", "FOLLOWS_EPA", QUALITY_RULE, "Any blend, in every month.", "The same: 1.0 psi.", ["SD_20_15"])],
    "no_allowance_for_any_blend": {"program_ids": ["NY_90", "NJ_90", "CT_90", "ME_90", "VT_90", "MD_RFG_74", "MD_CECIL_83", "TX_EAST_78", "TX_ELPASO_70", "AZ_CBG", *CARB_ALL, *RFG_ALL],
                                   "note": "These rules give no ethanol blend extra pressure in summer. The one exception is Phoenix in April.", "source_ids": ["EPA_RVP", "NJ_25_3", "CT_174_20", "MD_COMAR", "ECFR_1090_215"]},
    "states_not_read": {"states": ["AR", "DE", "DC", "ID", "KS", "KY", "LA", "MA", "MS", "MT", "NE", "NH", "NM", "ND", "OH", "OK", "SC", "TX", "WV", "WY"],
                        "note": "We did not read the fuel quality rules of these places, nor those for the rest of Michigan and Indiana. The file gives the federal answer for E15 there. Check the state rule before you rely on it.",
                        "source_ids": ["LTR_2026_03_25"]},
    "states_that_wait_for_the_cfr": "The 2026 edition of NIST Handbook 130 gives blends the extra 1.0 psi 'as allowed by EPA' under 40 CFR 1090.215(b). That text still says 9 to 10% ethanol. In states that point to it, such as Minnesota "
                                    "and Oregon, the printed state answer for E15 changes only when EPA changes the CFR.",
    "states_that_wait_for_the_cfr_source_ids": ["HB130_2026", "ECFR_1090_215", "MN_239_761", "OR_603_027"],
    "open_question": "We found no statement on whether the new federal law overrides these state rules. EPA wrote in March 2026 that several states limit the allowance to E10 for reasons other than clean air. It did not name them.",
    "open_question_source_ids": ["LTR_2026_03_25"],
}

MIDWEST: Json = {
    "summary": "Ten states asked to end the ethanol allowance so that E10 and E15 would face the same limit. Two dropped out early, EPA agreed for eight, and Ohio then took "
               "its request back. EPA waived the result for the other seven in both summers, and Congress reversed it. The stricter limit was never enforced on a summer day.",
    "effect_if_enforced": "E10 at 9.0 psi instead of 10.0, which needs a base of about 7.8 psi instead of 9.0.",
    "timeline": [
        {"date": "2022-04-28", "event": "Governors of Illinois, Iowa, Kansas, Minnesota, Nebraska, North Dakota, South Dakota and Wisconsin file requests.", "source_ids": ["FR_2024_04023"]},
        {"date": "2022-06-10", "event": "Ohio files.", "source_ids": ["FR_2024_04023"]},
        {"date": "2022-07-21", "event": "Kansas withdraws.", "source_ids": ["FR_2024_04023"]},
        {"date": "2022-10-13", "event": "North Dakota withdraws.", "source_ids": ["FR_2024_04023"]},
        {"date": "2022-12-21", "event": "Missouri files.", "source_ids": ["FR_2024_04023"]},
        {"date": "2024-02-29", "event": "EPA's final rule covers eight states from April 28, 2025.", "source_ids": ["FR_2024_04023"]},
        {"date": "2025-03-20", "event": "EPA moves Ohio and nine South Dakota counties to April 28, 2026.", "source_ids": ["FR_2025_04751"]},
        {"date": "2025-04-28", "event": "The change takes legal effect in seven states. The same day EPA signs a waiver that restores the allowance from May 1.", "source_ids": ["ECFR_1090_215", "LTR_2025_04_28"]},
        {"date": "2025-09-15", "event": "The last of seven waivers ends with the season.", "source_ids": ["LTR_2025_08_27"]},
        {"date": "2025-10-31", "event": "Ohio asks EPA to give the allowance back.", "source_ids": ["FR_2026_02229"]},
        {"date": "2026-02-04", "event": "EPA announces its approval for Ohio, effective April 28, 2026: the day the allowance would have ended. Ohio never lost it.", "source_ids": ["FR_2026_02229"]},
        {"date": "2026-04-01", "event": "EPA prints the revised table of states without the allowance. Ohio is gone; the other seven remain.", "source_ids": ["FR_2026_06275"]},
        {"date": "2026-05-01", "event": "The national fuel waiver restores the allowance again, to September 15, 2026.", "source_ids": ["LTR_2026_03_25", "LTR_2026_08_20"]},
        {"date": "2026-12-23", "event": "A new law gives the seven states the allowance back for 10 to 15% ethanol.", "source_ids": ["HR11270_TEXT", "WH_SIGNED"]}],
    "states": [{"state": s, "requested": r, "effective_in_rule": e, "reversed": "2026-12-23", "counties": c}
               for s, r, e, c in [("IL", "2022-04-28", "2025-04-28", "All"), ("IA", "2022-04-28", "2025-04-28", "All"), ("MN", "2022-04-28", "2025-04-28", "All"),
                                  ("MO", "2022-12-21", "2025-04-28", "All"), ("NE", "2022-04-28", "2025-04-28", "All"), ("WI", "2022-04-28", "2025-04-28", "All"),
                                  ("SD", "2022-04-28", "2025-04-28", "57 of 66"), ("SD", "2022-04-28", "2026-04-28", "Nine western counties")]],
    "states_that_withdrew": [{"state": "KS", "date": "2022-07-21"}, {"state": "ND", "date": "2022-10-13"}, {"state": "OH", "date": "2025-10-31"}],
    "epa_estimates": {
        "gasoline_lost_by_removing_1_psi_of_butane_vol_pct": 2.0, "refineries_in_the_states": 11, "refineries_with_bordering_states": 40, "breakout_tank_sites": 110,
        "gulf_to_midwest_gasoline_million_barrels": 64.0, "gulf_to_midwest_share_of_midwest_use_pct": 8.0, "source_ids": ["FR_2024_04023"]},
    "what_pipelines_did": "ONEOK listed a 7.8 psi grade at 27 terminals and Buckeye staff described a harder spring turn in 2025. The grade may still be offered; ONEOK's schedule for it was revised in February 2026.",
    "pipeline_source_ids": ["OKE_V78", "OKE_AVAIL", "BPL_2025_SLIDES", "BPL_MIDWEST_2026"],
    "for_summer_2027": "Our reading of the law: ordinary 9.0 psi CBOB serves these states again, unless a governor files a new request and EPA grants it. Three states are less sure. The fuel rules of Iowa, Missouri and "
                       "Wisconsin give blends extra pressure only from September 16 to May 31 and leave summer to EPA and ASTM D4814. If one of them held to its own words, E10 there would need a base of about 7.8 psi. "
                       "Missouri says that it follows EPA in summer. In Illinois the state rule covers E10 but not E15.",
    "for_summer_2027_source_ids": ["HR11270_TEXT", "IA_214A", "MO_90_30", "MO_2026", "WI_94_210", "IL_850_60", "FR_2024_04023"],
}


# --------------------------------------------------------------------------------------
# Winter, state ethanol rules and the calendar of a normal year
# --------------------------------------------------------------------------------------


def letter_class(name: str, neat: float, e10: float, t10: float, t50_min: float, t50_max: float, t90: float, index: int) -> Json:
    """One ASTM D4814 vapor pressure and distillation class, as a pipeline restates it."""
    return {"class": name, "rvp_max_psi": neat, "rvp_max_psi_e10": e10, "t10_max_f": t10, "t50_min_f": t50_min, "t50_max_f": t50_max,
            "t90_max_f": t90, "driveability_index_max": index}


def month_step(start: str, end: str, rvp: float, e10: float | None, note: str | None = None) -> Json:
    """A state limit for part of the year. Both dates are inside the step."""
    return {"start_mmdd": start, "end_mmdd": end, "rvp_max_psi": rvp, "rvp_max_psi_e10": e10, "note": note}


WINTER: Json = {
    "summary": "EPA sets no pressure limit outside summer. States fill the gap, mostly by adopting the ASTM D4814 standard, and pipelines turn it into grades. "
               "Limits rise to 15.0 psi, or 15.5 psi with ethanol, so refiners can put butane back in and the regional pools merge.",
    "source_ids": ["FR_2025_04751", "EXPL_SEC3", "FR_2024_04023", "ECFR_1090_1010"],
    "federal_rule": {"rule": "No federal pressure limit outside the summer season.", "source_ids": ["FR_2025_04751"]},
    "pools_merge": {"rule": "In winter, reformulated and conventional gasoline swap freely, and so do RBOB and CBOB. California, Phoenix and the oxygenate areas stay apart.",
                    "source_ids": ["ECFR_1090_1010", "FR_2020_23164", "EPA_OXY", "AZ_3_3493"]},
    "standard": {"name": "ASTM D4814", "edition_in_epa_rules": "D4814-25a", "edition_in_virginia_rules": "D4814-24a",
                 "text": "Copyrighted and sold by ASTM. We did not read it. Every number here comes from a state rule or a pipeline document that restates it.",
                 "source_ids": ["ECFR_1090_95", "VA_425_20"]},
    "how_classes_work": [
        "A letter from A to E sets vapor pressure and distillation. A is the summer end of the scale and E the coldest.",
        "A number from 1 to 6 sets the lowest temperature at which the fuel may turn to 20 parts vapor for each part liquid. That test guards against vapor lock.",
        "A place gets one letter and one number for each month, such as A-2, C-3, D-4 or E-5. ASTM's table of places and months is not public.",
        "Ethanol usually gets 1.0 psi more in classes A to D and 0.5 psi more in class E."],
    "how_classes_work_source_ids": ["EXPL_SEC3", "EXPL_RVP", "OKE_CLASSES", "VA_425_20", "GA_40_20"],
    "classes": [letter_class("AA", 7.8, 8.8, 158.0, 150.0, 250.0, 374.0, 1250), letter_class("A", 9.0, 10.0, 158.0, 150.0, 250.0, 374.0, 1250),
                letter_class("B", 10.0, 11.0, 149.0, 150.0, 245.0, 374.0, 1240), letter_class("C", 11.5, 12.5, 140.0, 150.0, 240.0, 365.0, 1230),
                letter_class("D", 13.5, 14.5, 131.0, 145.0, 235.0, 365.0, 1220), letter_class("E", 15.0, 15.5, 122.0, 145.0, 230.0, 365.0, 1200)],
    "classes_basis": "Explorer's limits after blending with 10% ethanol. ONEOK's table agrees for classes A to E on distillation and driveability. End point: 430 F at Explorer, 425 F at ONEOK.",
    "vapor_lock_classes": [{"class": number, "min_temperature_f": f} for number, f in [(1, 129.0), (2, 122.0), (3, 116.0), (4, 107.0), (5, 102.0), (6, 95.0)]],
    "vapor_lock_basis": "Lowest temperature for a vapor to liquid ratio of 20 after blending with 10% ethanol. ONEOK lists classes 1 to 5 only.",
    "classes_source_ids": ["EXPL_SEC3", "OKE_CLASSES"],
    "state_schedules": [
        {"state": "MD", "where": "Statewide", "steps": [
            month_step("12-01", "02-29", 15.0, 16.0), month_step("03-01", "04-30", 13.5, 14.5), month_step("05-01", "05-31", 9.0, 10.0),
            month_step("06-01", "09-15", 9.0, 10.0, "Areas that meet the ozone standard. RFG region 1: 7.4. RFG region 2: 8.3. No ethanol allowance in either region."),
            month_step("09-16", "09-30", 11.5, 12.5, "Not before September 16."), month_step("10-01", "11-30", 13.5, 14.5)],
         "vapor_lock_min_f": [{"months": "December to February", "f": 102.0}, {"months": "March, April, October, November", "f": 107.0}, {"months": "May to September", "f": 116.0}],
         "notes": "The ethanol figures are for blends with at least 9% ethanol, and apply only outside the RFG regions. Region 2 is Cecil County; region 1 is the rest of the RFG area. "
                  "Most changes have a 15-day overlap. Federal RFG limits override the summer figures. Sulfur cap: 95 ppm.",
         "source_ids": ["MD_COMAR", "MD_COMAR_DEF"]},
        {"state": "GA", "where": "Statewide", "steps": [
            month_step("11-01", "03-31", 13.5, 14.5, "Class D-4; C-3 is also allowed in November and March."), month_step("04-01", "04-30", 11.5, 12.5, "Class C-3 or A-3."),
            month_step("05-01", "09-15", 9.0, 10.0, "Class A-3 to July, then A-2. In May, C-3 may still go to end users."), month_step("09-16", "10-31", 11.5, 12.5, "Class C-3.")],
         "vapor_lock_min_f": [{"months": "Class A-2", "f": 133.0}, {"months": "Classes A-3 and C-3", "f": 124.0}, {"months": "Class D-4", "f": 116.0}],
         "notes": "Ethanol figures are for blends with 9 to 10% ethanol. Vapor lock limits are 13, 11 and 9 F lower for those blends. The copy we read dates from 2020. A change proposed in November 2025 would widen the range to 15%.",
         "source_ids": ["GA_40_20", "GA_NOTICE_2025"]},
        {"state": "VA", "where": "Statewide", "steps": [],
         "notes": "Adopts ASTM D4814-24a, whose monthly table is not public. Ethanol allowance: 1.0 psi for 9 to 10% ethanol from June 1 to September 15. From September 16 to May 31, any blend with "
                  "1% ethanol or more gets 1.0 psi in classes A to D and 0.5 psi in class E.",
         "source_ids": ["VA_425_20"]},
        {"state": "NV", "where": "Statewide", "steps": [],
         "notes": "Adopts ASTM D4814 and applies the schedule for northern Nevada to the whole state. Outside June 1 to September 15, blends up to 15% ethanol get 1.0 psi. "
                  "Clark County may not go above 13.5 psi from October 1 to March 31, blends included.",
         "source_ids": ["NV_590_065"]},
        {"state": "AL", "where": "Statewide", "steps": [
            month_step("12-01", "02-29", 13.5, 14.5, "Class D-4."), month_step("03-01", "03-31", 13.5, 14.5, "Class D-4; C-3 is also allowed."),
            month_step("04-01", "04-30", 11.5, 12.5, "Class C-3 or A-3."), month_step("05-01", "07-31", 9.0, 10.0, "Class A-3. In May it binds terminals and everyone upstream; stations follow on June 1."),
            month_step("08-01", "09-15", 9.0, 10.0, "Class A-2."), month_step("09-16", "09-30", 11.5, 12.5, "Class A-2 or C-3."),
            month_step("10-01", "10-31", 11.5, 12.5, "Class C-3."), month_step("11-01", "11-30", 13.5, 14.5, "Class C-3 or D-4.")],
         "vapor_lock_min_f": [{"months": "Class A-2", "f": 133.0}, {"months": "Classes A-3 and C-3", "f": 124.0}, {"months": "Class D-4", "f": 116.0}],
         "notes": "Ethanol figures are for blends with 9 to 10% ethanol. For those blends the vapor lock limits are 120, 113 and 107 F.",
         "source_ids": ["AL_80_1_16"]},
        {"state": "SD", "where": "Statewide", "steps": [
            month_step("09-16", "09-30", 11.5, 12.5, "Class A-3 or C-3."), month_step("10-01", "10-31", 13.5, 14.5, "Class C-3 or D-4."), month_step("11-01", "11-30", 15.0, 16.0, "Class D-4 or E-5."),
            month_step("12-01", "02-29", 15.0, 16.0, "Class E-5."), month_step("03-01", "03-31", 15.0, 16.0, "Class E-5 or D-4."), month_step("04-01", "04-30", 13.5, 14.5, "Class D-4 or A-4.")],
         "notes": "The state names the classes, not the pressures: the figures here come from the class table above. The rule gives blends 1.0 psi in every month, class E included. The federal limit applies in summer.",
         "source_ids": ["SD_20_15", "EXPL_SEC3"]},
        {"state": "IA", "where": "Statewide", "steps": [month_step("03-01", "03-31", 15.0, 16.0, "Class E-5 or D-4.")],
         "notes": "The state names a class for March only. For other months it points to ASTM D4814. The pressures come from the class table above.",
         "source_ids": ["IA_85_20", "IA_214A", "EXPL_SEC3"]}],
    "ethanol_allowance_by_state": "See winter_rule in e15.state_rules.",
    "older_limits_restated_by_epa": {
        "document": "ASTM D439-89, an older gasoline standard that EPA used as the limit when it waived the Arizona and Texas programmes in 2026",
        "limits": [{"state": "TX", "month": "September", "rvp_max_psi": 10.0, "rvp_max_psi_e10": 11.0}, {"state": "AZ", "month": "September", "rvp_max_psi": 9.0, "rvp_max_psi_e10": 10.0},
                   {"state": "AZ", "month": "October", "rvp_max_psi": 10.0, "rvp_max_psi_e10": 11.0}, {"state": "AZ", "month": "November", "rvp_max_psi": 11.5, "rvp_max_psi_e10": 12.5},
                   {"state": "AZ", "month": "December", "rvp_max_psi": 13.5, "rvp_max_psi_e10": 14.5}, {"state": "AZ", "month": "January", "rvp_max_psi": 13.5, "rvp_max_psi_e10": 14.5}],
        "source_ids": ["LTR_2026_08_20", "LTR_2026_09_08", "LTR_2026_09_29", "LTR_2026_10_20", "LTR_2026_11_10", "LTR_2026_12_02", "LTR_2026_12_21"]},
    "oxygenate_areas": {
        "program_ids": ["AZ_CBG", "OXY_TUCSON", "OXY_LOS_ANGELES", "OXY_LAS_VEGAS", "OXY_ALBUQUERQUE", "OXY_EL_PASO"],
        "summary": "Six areas still require oxygen in winter gasoline. Ordinary E10 holds 3.1 to 3.7 wt% oxygen, so it already meets the 1.8 and 2.7 wt% rules. Las Vegas asks for 3.5. Phoenix also has a stricter winter recipe.",
        "ended": "EPA lists 40 other areas whose programmes ended, never began or survive only as a back-up. Missoula, Montana was the latest to end.",
        "minnesota": "Minnesota has required oxygen all year across the state since 1997.", "source_ids": ["EPA_OXY", "FR_2025_00380", "GA_40_20", "AZ_3_3493", "MN_239_791"]},
    "unavailable": ["ASTM's own table of volatility classes by state and month", "Winter limits by month for states that only point to ASTM D4814", "The ASTM D439-89 limits for California in autumn 2026"],
}

STATE_ETHANOL_RULES: list[Json] = [
    {"state": "MN", "rule": "All gasoline must hold at least 10% conventional biofuel, or 10% of another approved biofuel.", "in_force": True, "min_ethanol_vol_pct": 10.0, "effective_from": None,
     "exemptions": "Premium without ethanol for collector cars, boats, small engines, aircraft and off-road use; racing fuel; marinas and resorts.", "source_ids": ["MN_239_791", "AFDC_6093", "EPA_OXY"],
     "notes": "A blend of 9.2 to 10.0% counts. The minimum rises only if EPA allows a higher blend in vehicles of every model year. E15 is barred in older cars, so we read the minimum as still 10%."},
    {"state": "MO", "rule": "Gasoline at stations must hold 10% ethanol.", "in_force": True, "min_ethanol_vol_pct": 10.0, "effective_from": None,
     "exemptions": "Premium, and any time ethanol costs more than gasoline.", "source_ids": ["AFDC_6083"], "notes": "The price test makes this rule weak when ethanol is dear."},
    {"state": "OR", "rule": "Gasoline must hold at least 10% ethanol.", "in_force": True, "min_ethanol_vol_pct": 10.0, "effective_from": None,
     "exemptions": "91 octane and above; some non-road uses.", "source_ids": ["AFDC_6274", "OR_603_027"], "notes": "A blend of 9.2% or more counts. The governor may suspend the rule if ethanol runs short."},
    {"state": "IA", "rule": "Each station must sell E15 from at least one dispenser.", "in_force": True, "min_ethanol_vol_pct": None, "effective_from": "2026-01-01",
     "exemptions": "Some stations are exempt.", "source_ids": ["AFDC_12998"], "notes": "A rule on what stations offer, not on the blend."},
    {"state": "NE", "rule": "New or rebuilt stations must sell E15 from at least half of their dispensers.", "in_force": True, "min_ethanol_vol_pct": None, "effective_from": "2024-01-01",
     "exemptions": "Existing stations, and others.", "source_ids": ["AFDC_13279"], "notes": "A rule on what stations offer, not on the blend."},
    {"state": "NC", "rule": "Suppliers that import gasoline into the state must offer it without ethanol already mixed in.", "in_force": True, "min_ethanol_vol_pct": None, "effective_from": None,
     "exemptions": None, "source_ids": ["AFDC_6477"], "notes": "The base must still be fit for blending. This protects local ethanol blenders."},
    {"state": "ME", "rule": "Bars gasoline with more than 10% ethanol, but only once enough other states do the same.", "in_force": False, "min_ethanol_vol_pct": None, "effective_from": None,
     "exemptions": None, "source_ids": ["AFDC_11042"], "notes": "Passed in 2013. It waits for two New England states, or for ten states or 30 million people for distributors. We found no sign that the test was met."},
    {"state": "MT", "rule": "A 10% ethanol rule that would have started once local output grew.", "in_force": False, "min_ethanol_vol_pct": None, "effective_from": None, "exemptions": None,
     "source_ids": ["AFDC_6168"], "notes": "Repealed February 13, 2017."},
    {"state": "HI", "rule": "At least 85% of gasoline had to hold 10% ethanol.", "in_force": False, "min_ethanol_vol_pct": None, "effective_from": None, "exemptions": None,
     "source_ids": ["AFDC_6080"], "notes": "Repealed December 31, 2015."},
]


def turn(tid: str, day: str, who: list[str], where: str, programs: list[str], layer: str, change: str, effect: str, sources: list[str], until: str | None = None, estimated: bool = False) -> Json:
    """One date in a normal year. With `until`, the change falls between the two dates. `estimated` marks dates worked out from cycle numbers."""
    return {"id": tid, "start_mmdd": day, "end_mmdd": until, "precision": "period" if until else "day", "basis": "assumption" if estimated else "source", "who": who, "where": where, "program_ids": programs,
            "layer": layer, "change": change, "effect": effect, "source_ids": sources}


MAKERS, PIPES, TANKS, PUMPS = "refiners and importers", "pipelines", "terminals", "stations"
EVERYONE = [MAKERS, PIPES, TANKS, PUMPS]
RFG_IDS = ["RFG_MANDATORY", "RFG_SEVERE", "RFG_OPTIN"]

TRANSITIONS: list[Json] = [
    turn("EXPLORER_CHICAGO_SPRING", "02-20", [MAKERS, PIPES], "Gulf Coast barrels for the Chicago area", ["RFG_MANDATORY", "FED_90"], "operator", "tighter",
         "Explorer's first low-pressure cycles for Hammond and Griffith: 8.8 psi CBOB from cycle 11, then 7.2 psi RBOB from cycle 15. We estimated the dates: 72 cycles a year, six a month.", ["EXPL_RVP"], "03-15", True),
    turn("OXY_END_FEB", "02-29", [TANKS, PUMPS], "Los Angeles, Imperial County and Albuquerque", ["OXY_LOS_ANGELES", "OXY_ALBUQUERQUE"], "state", "recipe",
         "Last day of the winter oxygen rule. The date is the last day of February.", ["EPA_OXY", "CA_2262_5"]),
    turn("CA_A_MAKERS", "03-01", [MAKERS], "Southern California", ["CARB_A"], "state", "tighter",
         "Refiners and importers must supply summer gasoline: CARBOB at 5.99 psi.", ["CA_2262_4", "CA_2266_5"]),
    turn("ONEOK_SPRING", "03-01", [MAKERS, PIPES], "ONEOK system, Texas to the northern Plains, and El Paso", ["FED_90", "TX_EAST_78", "TX_ELPASO_70", "RFG_SEVERE"], "operator", "tighter",
         "Most origins turn between March 1 and March 26: ordinary CBOB to 8.5 or 9.0 psi, RBOB to 7.4 blended, El Paso to 5.70 on March 16. East Texas goes to 6.60 on April 1.",
         ["OKE_V", "OKE_NR", "OKE_V3S", "OKE_V66"], "04-01"),
    turn("EXPLORER_SPRING", "03-01", [MAKERS, PIPES], "Gulf Coast barrels for Dallas and St. Louis", ["RFG_SEVERE", "RFG_OPTIN", "FED_90"], "operator", "tighter",
         "Explorer's CBOB falls to 9.0 psi and its RBOB to 7.4 blended, between cycles 13 and 17. We estimated the dates from cycle numbers.", ["EXPL_RVP"], "03-25", True),
    turn("BUCKEYE_BUFFER", "03-01", [MAKERS, PIPES], "Buckeye system, New York Harbor to the Midwest", ["FED_90", "NY_90", "ME_90", *RFG_IDS], "operator", "tighter",
         "Barrels received in March and April must sit 0.2 psi under the summer grade: 8.8 for 9.0, 7.6 for 7.8 and 7.2 for RBOB.", ["BPL_63", "BPL_EAST_2027"], "04-30"),
    turn("KM_SOCAL", "03-15", [TANKS], "Southern California", ["CARB_A"], "operator", "tighter", "Kinder Morgan holds its tanks to 5.99 psi CARBOB.", ["KM_5_1"]),
    turn("WINTER_RECIPES_END", "03-31", [TANKS, PUMPS], "Phoenix, Tucson, Las Vegas and El Paso", ["AZ_CBG", "OXY_TUCSON", "OXY_LAS_VEGAS", "OXY_EL_PASO", "NV_CLARK_WINTER_RVP"], "state", "recipe",
         "Last day of the winter oxygen rules, the Phoenix winter recipe and the 13.5 psi cap in Las Vegas.", ["EPA_OXY", "AZ_3_3493", "NV_590_065", "TX_114_100"]),
    turn("CA_A_ALL", "04-01", EVERYONE, "Southern California", ["CARB_A"], "state", "tighter", "The 7.20 psi cap binds everyone, stations included.", ["CA_2262_4"]),
    turn("CA_BC_MAKERS", "04-01", [MAKERS], "Northern and central California", ["CARB_B", "CARB_C"], "state", "tighter", "Refiners and importers must supply summer gasoline.", ["CA_2262_4"]),
    turn("AZ_APRIL", "04-01", EVERYONE, "Phoenix", ["AZ_CBG"], "state", "looser",
         "The pump limit goes from 9.0 to 10.0 psi, or 11.0 with ethanol, for April only. It is the one month with an ethanol allowance.", ["AZ_3_3433", "AZ_R3_7_751"]),
    turn("KM_NORCAL", "04-15", [TANKS], "Northern California", ["CARB_C"], "operator", "tighter", "Kinder Morgan holds its tanks to 5.99 psi CARBOB.", ["KM_5_1"]),
    turn("FED_TERMINALS", "05-01", [MAKERS, PIPES, TANKS], "Lower 48 states", ["FED_90", "FED_78", *RFG_IDS], "federal", "tighter",
         "The federal season starts everywhere above the station: 9.0 psi, or 7.4 in RFG areas. In 7.8 psi areas, 9.0 psi gasoline may stay through May.", ["ECFR_1090_80", "ECFR_1090_215", "FR_2024_31218"]),
    turn("STATE_TERMINALS", "05-01", [MAKERS, PIPES, TANKS], "New York, New Jersey, Connecticut, Rhode Island, Maine, Vermont, East Texas, El Paso and southern Indiana",
         [*NORTHEAST_90, "TX_EAST_78", "TX_ELPASO_70", "IN_CLARK_FLOYD_78"], "state", "tighter",
         "State limits start. In Vermont they bind stations on the same day. In New Jersey, Connecticut and Rhode Island RFG is stricter, so the state limit shows only if EPA lifts RFG.",
         ["NY_225_3", "NJ_25_3", "CT_174_20", "RI_PART_11", "ME_CH119", "VT_EO_2026", "TX_114_301", "TX_115_252", "IN_13_3_5"]),
    turn("CA_BC_ALL", "05-01", EVERYONE, "Northern and central California", ["CARB_B", "CARB_C"], "state", "tighter", "The 7.20 psi cap binds everyone.", ["CA_2262_4"]),
    turn("CA_DE_MAKERS", "05-01", [MAKERS], "Far north, north coast and central coast of California", ["CARB_D", "CARB_E"], "state", "tighter", "Refiners and importers must supply summer gasoline.", ["CA_2262_4"]),
    turn("AZ_MAY", "05-01", EVERYONE, "Phoenix", ["AZ_CBG"], "state", "tighter", "The pump limit falls to 9.0 psi and the ethanol allowance ends.", ["AZ_3_3433", "AZ_R3_7_751"]),
    turn("KM_PHOENIX", "05-15", [TANKS], "Phoenix", ["AZ_CBG"], "operator", "tighter", "Kinder Morgan holds its tanks to 5.7 psi AZRBOB, down from 8.0.", ["KM_5_1", "KM_3_7"]),
    turn("FED_STATIONS", "06-01", [PUMPS], "Lower 48 states", ["FED_90", "FED_78", *RFG_IDS], "federal", "tighter",
         "The federal season reaches stations. In Reno, Portland, Salem, Beaumont and Salt Lake City, 9.0 psi gasoline is no longer allowed.", ["ECFR_1090_80", "ECFR_1090_215"]),
    turn("STATE_STATIONS", "06-01", [PUMPS], "Southeast Michigan, East Texas, El Paso, southern Indiana, New Jersey and Maryland",
         ["MI_SE_70", "TX_EAST_78", "TX_ELPASO_70", "IN_CLARK_FLOYD_78", "NJ_90", "MD_RFG_74", "MD_CECIL_83"], "state", "tighter",
         "State limits reach stations. In Maryland's RFG counties the state's own 7.4 psi limit (8.3 in Cecil County) starts for everyone.",
         ["FR_E7_1421", "TX_114_301", "TX_115_252", "IN_13_3_5", "NJ_25_3", "MD_COMAR"]),
    turn("E10_ONLY_STATES", "06-01", EVERYONE, "Nevada, Virginia, Illinois, Utah, Washington and Tennessee",
         ["NV_E10_ONLY", "VA_E10_ONLY", "IL_E10_ONLY", "UT_E10_ONLY", "WA_E10_ONLY", "TN_ETHANOL_RULE"], "state", "tighter",
         "The state's extra 1.0 psi narrows to blends with 9 to 10% ethanol.", ["NV_590_065", "VA_425_20", "HB130_2016", "UT_R70", "WA_16_662", "TN_0080"]),
    turn("STATE_TEXT_PAUSE", "06-01", EVERYONE, "Iowa, Missouri and Wisconsin", ["IA_ETHANOL_RULE", "MO_ETHANOL_RULE", "WI_ETHANOL_RULE"], "state", "tighter",
         "The state's own extra pressure for ethanol blends stops, on May 1 at Missouri terminals. Until September 15, E10 at 10.0 psi rests on federal law and ASTM D4814.", ["IA_214A", "MO_90_30", "WI_94_210"]),
    turn("AZ_JUNE", "06-01", EVERYONE, "Phoenix", ["AZ_CBG"], "state", "tighter", "The pump limit falls to 7.0 psi.", ["AZ_3_3433", "AZ_R3_7_751", "EPA_STATE_FUELS"]),
    turn("CA_DE_ALL", "06-01", EVERYONE, "Far north, north coast and central coast of California", ["CARB_D", "CARB_E"], "state", "tighter", "The 7.20 psi cap binds everyone.", ["CA_2262_4"]),
    turn("EXPLORER_AUTUMN", "08-26", [MAKERS, PIPES], "Gulf Coast barrels for Chicago and St. Louis", [*RFG_IDS, "FED_90"], "operator", "looser",
         "Explorer's cycles 48 to 50 move up to 11.5 psi, because those barrels arrive after September 15. Dallas barrels move to 10.0 psi from cycle 49. We estimated the dates from cycle numbers.",
         ["EXPL_RVP"], "09-10", True),
    turn("FED_END", "09-15", EVERYONE, "Lower 48 states, and the state seasons of the Northeast, Maryland, Southeast Michigan and southern Indiana",
         ["FED_90", "FED_78", *RFG_IDS, *NORTHEAST_90, "MD_RFG_74", "MD_CECIL_83", "MI_SE_70", "IN_CLARK_FLOYD_78", "NV_E10_ONLY", "VA_E10_ONLY", "IL_E10_ONLY", "UT_E10_ONLY", "TN_ETHANOL_RULE", "FL_ETHANOL_RULE",
          "IA_ETHANOL_RULE", "MO_ETHANOL_RULE", "WI_ETHANOL_RULE"], "federal", "looser",
         "Last day of the federal season and of these state seasons. Winter gasoline is legal the next day.",
         ["ECFR_1090_80", "NY_225_3", "NJ_25_1", "CT_174_20", "RI_PART_11", "ME_CH119", "VT_EO_2026", "MD_COMAR", "FR_E7_1421", "IN_13_3_5"]),
    turn("EL_PASO_END", "09-16", EVERYONE, "El Paso", ["TX_ELPASO_70"], "state", "looser", "Last day of the 7.0 psi limit, one day after the federal season.", ["TX_115_252"]),
    turn("BUCKEYE_AUTUMN", "09-16", [PIPES, TANKS], "Buckeye system", ["FED_90", "NY_90", "ME_90", *RFG_IDS], "operator", "looser",
         "First day that Buckeye delivers the next winter grade.", ["BPL_EAST_2027"]),
    turn("AZ_SEPT_END", "09-30", EVERYONE, "Phoenix", ["AZ_CBG"], "state", "looser", "Last day of the 7.0 psi limit. The pump limit returns to 9.0 psi.", ["AZ_3_3433", "AZ_R3_7_751"]),
    turn("CA_BD_END", "09-30", EVERYONE, "Great Basin, far north and north coast of California", ["CARB_B", "CARB_D"], "state", "looser", "Last day of the season.", ["CA_2262_4"]),
    turn("TX_EAST_END", "10-01", EVERYONE, "East and central Texas", ["TX_EAST_78"], "state", "looser", "Last day of the 7.8 psi limit, 16 days after the federal season.", ["TX_114_301", "ET_SPECS"]),
    turn("OXY_START_OCT", "10-01", [TANKS, PUMPS], "Tucson, Las Vegas and El Paso", ["OXY_TUCSON", "OXY_LAS_VEGAS", "OXY_EL_PASO", "NV_CLARK_WINTER_RVP"], "state", "recipe",
         "Winter oxygen rules start. The 13.5 psi cap starts in Las Vegas.", ["EPA_OXY", "TX_114_100", "NV_590_065"]),
    turn("CA_ACE_END", "10-31", EVERYONE, "Southern California, Bay Area, Central Valley and central coast", ["CARB_A", "CARB_C", "CARB_E"], "state", "looser",
         "Last day of the season. Most of California leaves summer gasoline six weeks after the federal season ends.", ["CA_2262_4"]),
    turn("WINTER_RECIPES_START", "11-01", [MAKERS, TANKS, PUMPS], "Phoenix, Los Angeles, Imperial County and Albuquerque", ["AZ_CBG", "OXY_LOS_ANGELES", "OXY_ALBUQUERQUE"], "state", "recipe",
         "Phoenix moves to its stricter winter recipe with 10% ethanol. Winter oxygen rules start in the other places.", ["AZ_3_3492", "AZ_3_3493", "EPA_OXY", "CA_2262_5"]),
    turn("BUCKEYE_TOP_WINTER", "11-01", [PIPES, TANKS], "Buckeye system, eastern lines", ["FED_90"], "operator", "looser", "First day that Buckeye delivers its highest-pressure winter grade.", ["BPL_EAST_2027"]),
]


# --------------------------------------------------------------------------------------
# Pipeline and terminal grades, only where the operator publishes them
# --------------------------------------------------------------------------------------

NEAT, BLENDED = "neat", "with_10pct_ethanol"


def steps(*rows: str) -> list[Json]:
    """Turn 'MM-DD MM-DD psi class' rows into dated steps. An "e" after the pressure means it is measured after 10% ethanol."""
    out = []
    for row in rows:
        start, end, pressure, *rest = row.split()
        out.append({"start_mmdd": start, "end_mmdd": end, "rvp_max_psi": float(pressure.rstrip("e")), "measured": BLENDED if pressure.endswith("e") else NEAT,
                    "class": rest[0] if rest else None})
    return out


def cycles(*rows: str) -> list[Json]:
    """The same for a schedule that counts pipeline cycles instead of days: 'first last psi class'."""
    out = []
    for row in rows:
        first, last, pressure, *rest = row.split()
        out.append({"first_cycle": int(first), "last_cycle": int(last), "rvp_max_psi": float(pressure.rstrip("e")), "measured": BLENDED if pressure.endswith("e") else NEAT,
                    "class": rest[0] if rest else None})
    return out


def grade(codes: str, product: str, time: str, neat: float | None, e10: float | None, use: str | None = None) -> Json:
    """One grade. The code is the operator's own; a null pressure means the operator asks only for a report."""
    return {"codes": codes, "product": product, "season": time, "neat_rvp_max_psi": neat, "rvp_max_psi_e10": e10, "use": use}


def plan(place: str, what: str, rows: list[Json], note: str | None = None, unit: str = "steps") -> Json:
    """A calendar for one place. `what` says whether the place is an origin, a destination or a tank farm."""
    return {"place": place, "applies_at": what, "steps": rows if unit == "steps" else [], "cycles": rows if unit == "cycles" else [], "note": note}


def carrier(cid: str, operator: str, status: str, serves: str | None, dated: str | None, limits: Json, grades: list[Json], schedules: list[Json], notes: str, sources: list[str]) -> Json:
    """One operator."""
    return {"id": cid, "operator": operator, "status": status, "serves": serves, "document_date": dated, "limits": limits, "grades": grades,
            "schedules": schedules, "notes": notes, "source_ids": sources}


def quality(sulfur: float | None, benzene: float | None, regular: float | None = 87.0, premium: float | None = 93.0, note: str | None = None) -> Json:
    """Limits that hold all year. Octane is after blending with 10% ethanol."""
    return {"sulfur_max_ppm": sulfur, "benzene_max_vol_pct": benzene, "regular_aki_min": regular, "premium_aki_min": premium, "note": note}


NORTH_CALIFORNIA = steps("01-01 01-31 15.0", "02-01 04-14 13.5", "04-15 10-31 5.99", "11-01 11-30 13.5", "12-01 12-31 15.0")
SOUTH_CALIFORNIA = steps("01-01 03-14 13.5", "03-15 10-31 5.99", "11-01 11-30 11.5", "12-01 12-31 13.5")

PIPELINE_SPECS: list[Json] = [
    carrier("BUCKEYE", BUCKEYE, "published", "New York Harbor, upstate New York, Pennsylvania, Ohio, Michigan, Indiana and Illinois", "2026-09-15",
            quality(80.0, 3.8, note="Regular also needs 82.0 motor octane after blending. Premium base must reach 90.0, or 91.0 at Chicago Complex and some Midwest points."),
            [grade("337/338", "CBOB", "summer", 7.0, 8.0, "Southeast Michigan only. Buckeye's 2027 calendar shows 6.8 psi neat."),
             grade("327/328", "CBOB", "summer", 7.8, 9.0, "Upstate New York and Maine. 7.6 psi neat in March and April."),
             grade("307/308", "CBOB", "summer", 9.0, 10.0, "Ordinary areas. 8.8 psi neat in March and April."),
             grade("377/378", "CBOB", "winter", 11.5, 12.5), grade("357/358", "CBOB", "winter", 13.5, 14.5, "On the eastern systems: 12.9 neat and 13.5 blended."),
             grade("317/318", "CBOB", "winter", 15.0, 15.5, "On the eastern systems: 14.5 neat and 15.0 blended."),
             grade("532/535", "RBOB", "summer", None, 7.4, "7.2 psi in March and April. Raised to 10.0 while the 2026 national waiver ran."),
             grade("572/575", "RBOB", "winter", None, 12.5), grade("582/585", "RBOB", "winter", None, 14.5, "13.5 on the eastern systems."),
             grade("542/545", "RBOB", "winter", None, 15.5, "15.0 on the eastern systems.")],
            [plan("Upstate New York and the Maine products line, 2027", "origin", steps("03-01 04-30 7.6", "05-01 09-15 7.8"), "Grades 328 and 327. Dates are approximate."),
             plan("Long Island, Connecticut and Massachusetts lines, 2027", "origin", steps("03-01 04-30 7.2e", "05-01 09-15 7.4e"), "Grades 532 and 535. Dates are approximate."),
             plan("Pennsylvania (Laurel) and the Midwest, 2027", "origin", steps("03-01 04-30 8.8", "05-01 09-15 9.0"), "Grades 308 and 307. The spring grade reaches some lines only in late March.")],
            "The eastern systems are Eastern Products, Laurel, Paulsboro and Long Island. The next winter grade is not delivered before September 16, nor the top winter grade before November 1. "
            "From September 16 Buckeye may mix a low-pressure grade into the next higher one.",
            ["BPL_63", "BPL_EAST_2027", "BPL_MIDWEST_2027", "BPL_MIDWEST_2026"]),
    carrier("EXPLORER", EXPLORER, "published", "Gulf Coast to Dallas, Tulsa, St. Louis and the Chicago area (Hammond and Griffith)", "2026-11-01", quality(80.0, 3.8),
            [grade("30/40", "CBOB", "summer", 6.6, None, "East Texas"), grade("38/48", "CBOB", "summer", 7.8, None, "Illinois, Indiana and Missouri; shipped as separate batches"),
             grade("31/41", "CBOB", "summer", 8.8, None, "Spring barrels for the Chicago area"), grade("32/42", "CBOB", "summer", 9.0, None), grade("33/43", "CBOB", "winter", 10.0, None),
             grade("34/44", "CBOB", "winter", 11.5, None), grade("35/45", "CBOB", "winter", 13.5, None), grade("36/46", "CBOB", "winter", 15.0, None),
             grade("3A/4A", "RBOB", "summer", None, 7.2, "Spring barrels for the Chicago area"), grade("3C/4C", "RBOB", "summer", None, 7.4),
             grade("3D/4D", "RBOB", "summer", 9.0, None, "Summer RBOB under the 2026 waivers"), grade("3R", "RBOB", "summer", None, 7.2, "Premium for St. Louis; separate batches")],
            [plan("Houston and Dallas, CBOB, 2026", "origin", cycles("1 6 13.5 D-4", "7 14 11.5 C-3", "15 48 9.0 A-2", "49 54 10.0 B-2", "55 60 11.5 C-3", "61 72 13.5 D-4"), unit="cycles"),
             plan("Houston and Dallas, RBOB, 2026", "origin", cycles("1 6 13.5 D-4", "7 14 11.5 C-3", "15 16 9.0 A-2", "17 18 7.4e A-2", "19 48 9.0 A-2", "49 54 10.0 B-2", "55 60 11.5 C-3", "61 72 13.5 D-4"),
                  "Cycles 19 to 48 ran at 9.0 because of the federal waivers.", unit="cycles"),
             plan("St. Louis, CBOB, 2026", "origin", cycles("1 3 15.0 E-5", "4 12 13.5 D-4", "13 47 9.0 A-2", "48 50 11.5 C-3", "51 63 13.5 D-4", "64 72 15.0 E-5"), unit="cycles"),
             plan("St. Louis, RBOB, 2026", "origin", cycles("1 3 15.0 E-5", "4 12 13.5 D-4", "13 14 9.0 A-2", "15 18 7.4e A-2", "19 47 9.0 A-2", "48 50 11.5 C-3", "51 63 13.5 D-4", "64 72 15.0 E-5"),
                  "Cycles 19 to 47 ran at 9.0 because of the federal waivers.", unit="cycles"),
             plan("Hammond and Griffith, CBOB, 2026", "origin", cycles("1 3 15.0 E-5", "4 10 13.5 D-4", "11 18 8.8 A-2", "19 47 9.0 A-2", "48 50 11.5 C-3", "51 57 13.5 D-4", "58 72 15.0 E-5"), unit="cycles"),
             plan("Hammond and Griffith, RBOB, 2026", "origin", cycles("1 3 15.0 E-5", "4 10 13.5 D-4", "11 14 8.8 A-2", "15 18 7.2e A-2", "19 47 9.0 A-2", "48 50 11.5 C-3", "51 57 13.5 D-4", "58 72 15.0 E-5"),
                  "Cycles 19 to 47 ran at 9.0 because of the federal waivers.", unit="cycles")],
            "Explorer counts 72 cycles a year, six to a month. The class is ASTM's letter and number. The document does not give pressures after blending for CBOB codes; see winter.classes.",
            ["EXPL_CODES", "EXPL_RVP", "EXPL_SEC3"]),
    carrier("ONEOK", ONEOK, "published", "Texas and Oklahoma to the Plains, upper Midwest, Colorado, Wyoming and El Paso", "2026-12-15",
            quality(80.0, 4.9, premium=None, note="Regular also needs 82.0 motor octane after blending. Mountain grades are 85 octane."),
            [grade("V", "CBOB", "all year", None, None, "87 octane. Seasonal limits below."), grade("V78", "CBOB", "summer", 7.8, None, "87 octane, low pressure"),
             grade("V66", "CBOB", "summer", 6.6, None, "87 octane, East Texas"), grade("V3S", "CBOB", "summer", 5.7, None, "86 octane, El Paso"),
             grade("NR", "RBOB", "all year", None, None, "87 octane. 7.4 blended in summer."), grade("VRM", "RBOB", "all year", None, None, "85 octane, mountain system. 7.4 blended in summer."),
             grade("V1", "CBOB", "all year", None, None, "85 octane, mountain system. 9.0 in summer."), grade("AZ9", "AZRBOB", "summer", 5.7, 7.0, "Phoenix, summer"),
             grade("AZ6", "AZRBOB", "winter", 8.0, None, "Phoenix, winter")],
            [plan("Kansas, V", "origin", steps("01-01 01-15 15.0 E-5", "01-16 02-29 13.5 D-5", "03-01 04-30 8.5", "05-01 09-15 9.0", "09-16 09-30 10.0 B-2", "10-01 10-31 11.5 C-3", "11-01 11-30 13.5 D-4", "12-01 12-31 15.0 E-5")),
             plan("Illinois, V", "origin", steps("01-01 01-15 15.0 E-5", "01-16 03-15 13.5 D-5", "03-16 09-15 9.0", "09-16 09-30 11.5 C-3", "10-01 11-30 13.5 D-4", "12-01 12-31 15.0 E-5")),
             plan("Minnesota and North Dakota, V", "origin", steps("01-01 01-31 15.0 E-5", "02-01 02-29 13.5 D-5", "03-01 04-30 8.5", "05-01 09-15 9.0", "09-16 09-30 11.5 C-3", "10-01 10-31 13.5 D-4", "11-01 12-31 15.0 E-5")),
             plan("Oklahoma, V", "origin", steps("01-01 02-29 13.5 D-4", "03-01 04-30 8.5", "05-01 09-15 9.0 A-2", "09-16 09-30 10.0 B-2", "10-01 10-31 11.5 C-3", "11-01 11-30 13.5 D-4", "12-01 12-31 15.0 E-5")),
             plan("Texas, V", "origin", steps("01-01 01-31 13.5 D-4", "02-01 03-15 11.5", "03-16 09-15 9.0", "09-16 09-30 10.0 B-2", "10-01 10-31 11.5 C-3", "11-01 12-31 13.5 D-4")),
             plan("Five northern and central origins, V78", "origin", steps("03-01 03-15 8.5", "03-16 04-30 7.3", "05-01 09-15 7.8"), "Kansas, Illinois, Minnesota, North Dakota and Oklahoma"),
             plan("Texas, V66", "origin", steps("04-01 09-30 6.6 A-2")), plan("El Paso, V3S", "origin", steps("03-16 09-30 5.7 AA-1")),
             plan("Oklahoma, NR", "origin", steps("01-01 02-10 13.5 D-4", "02-11 02-19 11.5 C-3", "02-20 03-10 9.0 A-3", "03-11 09-15 7.4e", "09-16 09-30 11.5 C-3", "10-01 11-30 13.5 D-4"), "The document stops at November."),
             plan("Texas, NR", "origin", steps("01-01 01-31 13.5 D-4", "02-01 03-20 11.5 C-4", "03-21 09-15 7.4e", "09-16 09-30 10.0 B-2", "10-01 10-31 11.5 C-3", "11-01 12-31 13.5 D-4"), "Hearne turns on March 26."),
             plan("Mountain origins, VRM", "origin", steps("03-01 03-15 11.5 C-3", "03-16 09-15 7.4e", "09-16 09-30 10.0 B-2", "10-01 10-31 11.5 C-3", "11-01 11-30 13.5 D-4", "12-01 12-31 15.0 E-5"), "Colorado, Kansas, Oklahoma and Wyoming"),
             plan("Mountain origins, V1", "origin", steps("03-01 03-15 11.5 C-3", "03-16 09-15 9.0", "09-16 09-30 10.0 B-2", "10-01 10-31 11.5 C-3", "11-01 11-30 13.5 D-4", "12-01 12-31 15.0 E-5"), "Colorado, Kansas and Wyoming"),
             plan("Texas (Odessa and Gulf), AZ6 and AZ9, 2026", "origin", steps("01-01 02-20 8.0", "02-21 03-29 5.7", "03-30 05-20 8.0", "09-25 12-31 8.0"),
                  "The summer grade was dropped on March 30, 2026. May 21 to September 24 is marked subject to extension of the EPA waiver. From El Paso the summer grade started March 21.")],
            "V78 was built for the Midwest rule. A 2025 sheet offered it at 27 terminals, mostly in Iowa, Minnesota, Missouri, Nebraska and South Dakota.",
            ["OKE_V", "OKE_V78", "OKE_V66", "OKE_V3S", "OKE_NR", "OKE_VRM", "OKE_V1", "OKE_AZ", "OKE_CLASSES", "OKE_AVAIL"]),
    carrier("KINDER_MORGAN_PACIFIC", KM_PACIFIC, "published", "California, Phoenix, Tucson, Las Vegas, Reno, Portland and Eugene", "2025-04-01",
            quality(None, None, None, None, "CARBOB and AZRBOB caps are under blendstocks."),
            [grade("A1/B1", "CARBOB", "summer", 5.99, None, "All of California"), grade("X9/Z9", "AZRBOB", "summer", 5.7, None, "Phoenix; finished blend 7.0 psi")],
            [plan("Northern California terminals", "tank", NORTH_CALIFORNIA, "Sacramento, Chico, Stockton, Fresno, Richmond, Brisbane, San Jose and Bradshaw"),
             plan("Southern California terminals", "tank", SOUTH_CALIFORNIA, "Barstow, Orange, Mission Valley, Colton and Imperial"),
             plan("Phoenix, Area A", "tank", steps("01-01 05-14 8.0", "05-15 09-30 5.7", "10-01 12-31 8.0"), "The area takes no 1.0 psi ethanol allowance."),
             plan("Phoenix outside Area A, and Tucson", "tank", steps("01-01 03-14 13.5", "03-15 04-14 11.5", "04-15 04-30 10.0", "05-01 09-30 9.0", "10-01 10-31 10.0", "11-01 11-30 11.5", "12-01 12-31 13.5")),
             plan("Las Vegas", "tank", steps("01-01 03-14 12.5", "03-15 04-14 11.5", "04-15 04-30 10.0", "05-01 09-30 9.0", "10-01 10-31 10.0", "11-01 11-30 11.5", "12-01 12-31 12.5")),
             plan("Reno", "tank", steps("01-01 01-31 15.0", "02-01 04-30 13.5", "05-01 09-15 7.8", "09-16 09-30 10.0", "10-01 10-31 11.5", "11-01 11-30 13.5", "12-01 12-31 15.0")),
             plan("Portland", "tank", steps("01-01 02-29 15.0", "03-01 04-30 13.5", "05-01 09-15 7.8", "09-16 09-30 11.5", "10-01 10-31 13.5", "11-01 12-31 15.0")),
             plan("Eugene", "tank", steps("01-01 02-29 15.0", "03-01 04-30 13.5", "05-01 09-15 9.0", "09-16 09-30 11.5", "10-01 10-31 13.5", "11-01 12-31 15.0"))],
            "Figures are maximums in terminal tanks, before ethanol. The manual we read is dated April 1, 2025.", ["KM_5_1", "KM_3_4", "KM_3_7", "KM_6_3", "KM_CYCLES"]),
    carrier("PRODUCTS_SE", "Products (SE) Pipe Line Corporation (operated by Kinder Morgan)", "published", "The Southeast, going by the operator's name; the document has no map", "2026-01-17",
            quality(80.0, 3.8, note="Benzene for RBOB: 1.30. Regular also needs 82.0 motor octane after blending."),
            [grade("L2/U2", "CBOB", "summer", None, 10.0), grade("L3/U3", "CBOB", "winter", None, 12.5), grade("L4/U4", "CBOB", "winter", None, 14.5), grade("F1/H1", "RBOB", "summer", None, 7.4),
             grade("F3/H3", "RBOB", "winter", None, 11.5), grade("F4/H4", "RBOB", "winter", None, 13.5), grade("F5/H5", "RBOB", "winter", None, 15.0), grade("W3", "RBOB", "winter", None, 12.5), grade("W4", "RBOB", "winter", None, 14.5)],
            [], "Only one summer CBOB pressure is listed. There is no 7.8 psi grade, which fits the end of Atlanta's special limits.", ["PPL_3"]),
    carrier("ENERGY_TRANSFER", "Energy Transfer (Sunoco Pipeline L.P., Inland Corporation and J.C. Nolan Pipeline)", "published", "Pennsylvania, New York, Ohio, Michigan and the Beaumont area of Texas", "2024-10-01",
            quality(80.0, 3.8, note="Benzene may be 3.4 after blending instead. Regular also needs 82.0 motor octane after blending."),
            [grade("87CB78", "CBOB", "summer", 6.6, 7.8, "East Texas"), grade("87CB80", "CBOB", "summer", 7.0, 8.0, "Detroit"), grade("87CB90", "CBOB", "summer", 7.8, 9.0, "New York. On the Hebert system in Texas the blend must meet 8.8."),
             grade("87CB100", "CBOB", "summer", 9.0, 10.0), grade("87CB125", "CBOB", "winter", 11.5, 12.5), grade("87CB135", "CBOB", "winter", 12.9, 13.5), grade("87CB145", "CBOB", "winter", 13.5, 14.5),
             grade("87CB150", "CBOB", "winter", 14.5, 15.0), grade("87CB155", "CBOB", "winter", 15.0, 15.5), grade("87RB74", "RBOB", "summer", None, 7.4), grade("87RB115", "RBOB", "winter", 10.5, 11.5),
             grade("87RB125", "RBOB", "winter", 11.5, 12.5), grade("87RB135", "RBOB", "winter", 12.9, 13.5), grade("87RB145", "RBOB", "winter", 13.5, 14.5), grade("87RB150", "RBOB", "winter", 14.5, 15.0),
             grade("87RB155", "RBOB", "winter", 15.0, 15.5)],
            [plan("New York", "destination", steps("01-01 02-29 15.0e E-5", "03-01 03-31 13.5e D-4", "04-01 09-15 9.0e", "09-16 10-31 13.5e D-4", "11-01 12-31 15.0e E-5")),
             plan("Pennsylvania", "destination", steps("01-01 02-29 15.5e E-5", "03-01 03-31 14.5e D-4", "04-01 09-15 10.0e", "09-16 10-31 14.5e D-4", "11-01 12-31 15.5e E-5"), "RBOB for the Philadelphia area: 7.4 from April 1 to September 15."),
             plan("Ohio", "destination", steps("01-01 01-31 15.5e E-5", "02-01 03-31 14.5e D-4", "04-01 09-15 10.0e A-3", "09-16 09-30 12.5e C-3", "10-01 10-31 14.5e D-4", "11-01 12-31 15.5e E-5")),
             plan("Michigan outside Detroit", "destination", steps("01-01 02-29 15.5e E-5", "03-01 03-31 14.5e D-4", "04-01 09-15 10.0e", "09-16 10-31 14.5e D-4", "11-01 12-31 15.5e E-5")),
             plan("Detroit area", "destination", steps("01-01 02-29 15.5e E-5", "03-01 03-31 14.5e D-4", "04-01 09-15 8.0e", "09-16 10-31 14.5e D-4", "11-01 12-31 15.5e E-5")),
             plan("Texas, Hebert system", "destination", steps("01-01 01-31 14.5e D-4", "02-01 03-31 12.5e C-3", "04-01 10-01 7.8e AA-2", "10-02 10-31 12.5e C-3", "11-01 12-31 14.5e D-4"), "The Texas low-pressure grade applies through October 1.")],
            "Limits by destination are for the finished blend and are approximate. Low-pressure summer grades arrive on April 1, a month before the federal season.", ["ET_SPECS"]),
    {**carrier("COLONIAL", "Colonial Pipeline Company", "unknown", "Gulf Coast to the Northeast", None, quality(None, None, None, None), [], [],
               "Colonial's site refused our request, so we have no Colonial document. The list below is Buckeye's own table of matching grades at Linden, Paulsboro and Booth, dated October 15, 2025. "
               "On November 3, 2025 FERC rejected Colonial's plan to end overlapping grades and its winter grade 5, according to OPIS.", ["BPL_COLONIAL", "OPIS_COLONIAL"]),
     "grades_named_by_buckeye": [
         {"colonial": "A2, M2 (F1)", "buckeye": "308", "meaning": "Regular CBOB, 9.0 neat and 10.0 blended"}, {"colonial": "V2, D2", "buckeye": "307", "meaning": "Premium CBOB, 9.0 neat and 10.0 blended"},
         {"colonial": "1A (F1)", "buckeye": "328", "meaning": "Regular CBOB, 7.8 neat and 9.0 blended"}, {"colonial": "A3, M3 (F3)", "buckeye": "378", "meaning": "Regular CBOB, 11.5 neat and 12.5 blended"},
         {"colonial": "V3, D3", "buckeye": "377", "meaning": "Premium CBOB, 11.5 neat and 12.5 blended"}, {"colonial": "A3, M4 (F3, F4)", "buckeye": "358", "meaning": "Regular CBOB, 12.9 neat and 13.5 blended"},
         {"colonial": "D3, V4", "buckeye": "357", "meaning": "Premium CBOB, 12.9 neat and 13.5 blended"}, {"colonial": "M5, A4 (F4, F5)", "buckeye": "318", "meaning": "Regular CBOB, 14.5 neat and 15.0 blended"},
         {"colonial": "V5, D4", "buckeye": "317", "meaning": "Premium CBOB, 14.5 neat and 15.0 blended"}, {"colonial": "F1", "buckeye": "532", "meaning": "Regular RBOB, 7.4 blended"},
         {"colonial": "H1", "buckeye": "535", "meaning": "Premium RBOB, 7.4 blended"}, {"colonial": "F3, F4 (A3, M3)", "buckeye": "582", "meaning": "Regular RBOB, 13.5 blended"},
         {"colonial": "H3, H4 (V4, D3)", "buckeye": "585", "meaning": "Premium RBOB, 13.5 blended"}, {"colonial": "F4, F5 (M5, A4)", "buckeye": "542", "meaning": "Regular RBOB, 15.0 blended"},
         {"colonial": "H4, H5 (V5, D4)", "buckeye": "545", "meaning": "Premium RBOB, 15.0 blended"}],
     "grades_ended_according_to_buckeye": ["A1", "D1", "M1", "V1", "H2", "F2"]},
    *[carrier(cid, name, "unknown", None, None, quality(None, None, None, None), [], [], text, [])
      for cid, name, text in [
          ("WOLVERINE", "Wolverine Pipe Line Company", "We found no public specification."),
          ("WEST_SHORE", "West Shore Pipe Line Company", "We found no public specification."),
          ("BADGER", "Badger Pipe Line Company", "We found no public specification."),
          ("OLYMPIC", "Olympic Pipe Line Company", "The operator's site refused our request.")]],
]


# --------------------------------------------------------------------------------------
# How to read the file, what to watch, and what we could not settle
# --------------------------------------------------------------------------------------

CONVENTIONS: Json = {
    "units": "Pressure is Reid vapor pressure in psi. Ethanol, benzene, aromatics and olefins are percent by volume. Oxygen is percent by weight. Sulfur is parts per million by weight. Temperatures are Fahrenheit.",
    "dates": "effective_from is the first day of a rule. effective_to is the first day without it. The same holds for suspended_from and suspended_to.",
    "windows": "Season, waiver and state response windows include both ends. A month-day pair whose start is later than its end crosses the new year. 02-29 means the last day of February.",
    "missing": "Null means not found, not public or not set by the rule. It never means zero.",
    "default_rule": "FED_90 applies in every county of the lower 48 states and in the District of Columbia, on top of any rows. Alaska, Hawaii and the territories have no federal summer limit.",
    "strictest_wins": {"rule": "Where several programmes apply, use the lowest limit that is in force on the day. A programme with no pressure limit adds only its other rule: winter oxygen, or how much room E15 gets.", "source_ids": ["ECFR_1090_215"]},
    "status": {"in_force": "The rule applies on the dates in its rows.", "suspended": "The state does not enforce the rule from suspended_from to suspended_to. It is still in the federal plan, so show the limit with a warning.",
               "contingency_only": "Not in use. It can come back as a back-up measure.", "ended": "Kept for history."},
    "warning": "A short line to show next to the limit whenever the programme applies. It marks an answer that rests on a doubtful or unfinished rule.",
    "limits_by_date": "Use rvp_schedule when a programme has one; it replaces the single summer limit. In a step, rvp_max_psi_e15 is filled only where the rule itself settles it; otherwise use e15_rule. Use limit_history for the limit in past years.",
    "place_in_the_chain": "terminal_season binds everyone above the station. retail_season binds stations. production_season binds California refiners and importers. "
                          "The levels are linked. If only terminal_season is given, use it for stations too: they sell what suppliers may deliver. If only retail_season is given, or a step applies at the pump, "
                          "the terminal must meet the limit on those days too, and must change earlier on a date that we did not find: return unknown for the weeks before. If both are null and there is no schedule, "
                          "we did not find the dates.",
    "four_layers": "layer is federal or state for legal rules. Dates marked operator, and everything in pipeline_specs, are commercial practice and not law. "
                   "in_federal_plan says whether EPA approved a state rule into a federal plan. true: EPA can enforce it too (for an ended rule, it could before the rule ended). "
                   "false: state law only. null: we did not confirm it, or the rule is federal.",
    "ethanol": "summer_rvp_max_psi_e10 is the limit for a blend with 9 to 10% ethanol. The base must also meet summer_rvp_max_psi before ethanol whenever the allowance is used. "
               "e15_rule says what a 10 to 15% blend gets: FEDERAL_ALLOWANCE gives it the E10 limit on days inside e15.allowance_periods, BASE_LIMIT and E10_ONLY give it the base limit, "
               "UNKNOWN means return unknown, and null means that the programme says nothing about ethanol. The strictest answer among the programmes in season wins, even when it comes from one with no "
               "pressure limit of its own, such as VA_E10_ONLY.",
    "waivers": "A waiver never tightens a limit: use the higher of the standing limit and the override. An override with null numbers lifts the limit, but the new number is not public or we did not open the letter, so return unknown.",
    "waivers_and_state_rules": "A federal waiver lifts federal enforcement only. For a programme whose layer is state, look for an entry in state_responses on that day. KEPT: the state limit stands. "
                               "UNKNOWN: return unknown. FOLLOWS_BY_RULE: use the numbers of the federal waiver. LIFTED: use the state's own numbers, where null means unknown, and never below the standing limit. "
                               "If in_federal_plan is true or null, the lifted limit also needs a federal waiver that covers the programme on that day: use the lower of the two, and without one the standing limit stays. "
                               "If there is no entry while a federal waiver covers the programme, return unknown.",
    "waivers_and_ethanol_rules": "Some state rules set no pressure limit and only decide how much room E15 gets: kind OTHER with an e15_rule. When a federal waiver gives E15 more room, the state's entry in state_responses decides. "
                                 "If there is none, return unknown for E15, unless the waiver lists the programme in left_out_program_ids: then the base limit stands. Unknown matters only where E15 would otherwise get more than the base limit. We looked for state entries for 2026, and for Wisconsin in 2024 and 2025. "
                                 "State quality rules also hold gasoline to the ASTM class, usually 9.0 psi in summer. Where an older waiver went higher, as after the Whiting fire of 2022, the states had to act too. We did not research that.",
    "state_tokens": {"US48": "Lower 48 states and the District of Columbia", "PADD1": "East Coast district", "PADD2": "Midwest district", "PADD3": "Gulf Coast district"},
    "areas": "gasoline_spec_areas.csv has one row for each county, programme, area and start date. partial is true when the rule covers only part of the county. Tribal land that a rule leaves out is in the note, not in partial.",
    "county_codes": {"rule": "2020 Census codes. Connecticut keeps its eight counties. Virginia's independent cities have their own rows.", "source_ids": ["CENSUS_2020"]},
    "grade_count": "To count the grades that a region needs on a summer day, count the distinct pool_id values among the strictest programmes of its counties. Pools describe summer only; for the rest of the year see winter.pools_merge.",
}

WATCH_LIST: list[Json] = [
    {"id": "AZ_WAIVER_ENDS", "date": "2027-01-15", "what": "Last day of the Phoenix waiver, unless EPA renews it.", "why_it_matters": "Phoenix then goes back to its own winter recipe: 9.0 psi at the pump with 10% ethanol.",
     "basis": "source", "source_ids": ["LTR_2026_12_21", "AZDA_2026_12_22"]},
    {"id": "SUMMER_2027", "date": "2027-05-01", "what": "First summer under the new ethanol law.", "why_it_matters": "E15 gets the extra 1.0 psi without a waiver, and seven Midwest states go back to ordinary CBOB. State rules may still stand in the way: see STATE_E15_LIMITS and STATE_SUMMER_TEXT.",
     "basis": "source", "source_ids": ["HR11270_TEXT", "WH_SIGNED"]},
    {"id": "EPA_TABLE_UPDATE", "date": None, "what": "EPA has to bring 40 CFR 1090.215 into line with the law.", "why_it_matters": "Until then the printed rule still shows seven Midwest states without the allowance. States that point to it, such as Minnesota and Oregon, still print the old E10 range too.",
     "basis": "our reading", "source_ids": ["ECFR_1090_215", "HR11270_TEXT", "MN_239_761", "OR_603_027", "HB130_2026"]},
    {"id": "NEW_OPT_OUTS", "date": None, "what": "A governor may file a new request to end the allowance, now for all blends of 10 to 15% ethanol.", "why_it_matters": "It would bring back a 7.8 psi CBOB pool in that state.",
     "basis": "source", "source_ids": ["HR11270_TEXT"]},
    {"id": "STATE_E15_LIMITS", "date": None, "what": "Seven states write the extra 1.0 psi for 9 to 10% ethanol only: Nevada, Virginia, Illinois, Utah, Washington, Colorado and Alabama. So do southeast Michigan and two Indiana counties. "
     "Florida, Georgia and Tennessee are unclear.",
     "why_it_matters": "E15 may need a lower-pressure base there in summer 2027, or a change in the state rule.",
     "basis": "our reading", "source_ids": ["NV_590_065", "VA_425_20", "IL_850_60", "UT_R70", "WA_16_662", "CO_1101", "AL_80_1_16", "LTR_2024_04_19", "FL_5J21", "GA_40_20", "GA_NOTICE_2025", "TN_0080"]},
    {"id": "STATE_SUMMER_TEXT", "date": "2027-06-01", "what": "The fuel rules of Iowa, Missouri and Wisconsin give ethanol blends extra pressure only from September 16 to May 31.",
     "why_it_matters": "The federal law gives E10 back its 10.0 psi, but a state that held to its own words would need a base of about 7.8 psi. Missouri says that it follows EPA in summer. Look for a statement or a rule change before the spring turn.",
     "basis": "our reading", "source_ids": ["IA_214A", "MO_90_30", "MO_2026", "WI_94_210", "HR11270_TEXT"]},
    {"id": "NORTHEAST_HIDDEN_LIMITS", "date": None, "what": "New York, New Jersey and Connecticut hold their own 9.0 psi limits, with no room for ethanol, behind the RFG limit. Rhode Island's own limit allows 10.0 psi with ethanol, and Massachusetts deleted its limit in January 2015.",
     "why_it_matters": "If EPA lifts RFG again, a 10.0 psi barrel that is legal in Philadelphia or Providence is not legal in Newark or New Haven unless the state acts too.",
     "basis": "our reading", "source_ids": ["NY_225_3", "NJ_25_3", "CT_174_20", "RI_PART_11", "MA_2015", "PA_2026", "STILLWATER_2026"]},
    {"id": "INDIANA_REPEAL", "date": "2027-08-14", "what": "Last day of Indiana's suspension of the 7.8 psi rule in Clark and Floyd Counties. A repeal was on the state board's agenda for December 17, 2026.",
     "why_it_matters": "The limit is still in the federal plan, so it could bind in summer 2027 even while the state suspends it.", "basis": "our reading", "source_ids": ["IN_26_150", "IN_26_269", "IN_26_269_AGENDA", "ECFR_52_IN"]},
    {"id": "CALIFORNIA_E15", "date": None, "what": "Final text of California's E15 rules.", "why_it_matters": "Suppliers cannot finish their plans until the state files the text.", "basis": "source", "source_ids": ["CARB_E15", "CARB_E15_RULE"]},
    {"id": "SEVERE_OZONE", "date": "2027-08-03", "what": "Attainment date for most areas rated Serious under the 2015 ozone standard. Those with no RFG today: San Antonio, Las Vegas, Allegan, Berrien and Muskegon Counties in Michigan, and Sheboygan County in Wisconsin.",
     "why_it_matters": "An area that EPA moves up to Severe must use RFG one year later. This is a condition, not a forecast. San Antonio's own date may differ, because it was designated later. Cleveland left the list on June 29, 2026.",
     "basis": "source", "source_ids": ["ECFR_81", "ECFR_1090_290", "FR_2026_11843"]},
    {"id": "COLONIAL_GRADES", "date": None, "what": "Colonial's plan to end overlapping grades and winter grade 5, which FERC rejected on November 3, 2025.", "why_it_matters": "Fewer grades would change who gains from blending butane on the way north.",
     "basis": "news", "source_ids": ["OPIS_COLONIAL"]},
    {"id": "TEXAS_LIST", "date": None, "what": "EPA still lists 95 East Texas counties; Texas lists 89.", "why_it_matters": "No market effect today, because RFG covers the other six.", "basis": "source", "source_ids": ["TX_114_309", "EPA_STATE_FUELS"]},
]

SOURCE_CONFLICTS: list[Json] = [
    {"topic": "Midwest allowance", "conflict": "40 CFR 1090.215 still removes the ethanol allowance in seven states. The law of December 23, 2026 gives it back.", "we_used": "The law, from December 23, 2026.", "source_ids": ["ECFR_1090_215", "HR11270_TEXT"]},
    {"topic": "Ohio", "conflict": "EPA's vapor pressure page still names Ohio among states without the allowance. EPA's February 2026 notice gave the allowance back before the change took effect.", "we_used": "The notice.", "source_ids": ["EPA_RVP", "FR_2026_02229"]},
    {"topic": "Louisville", "conflict": "40 CFR 1090.285 still lists the Kentucky side of Louisville as an RFG area. EPA's notice removed it on May 27, 2026.", "we_used": "The notice.", "source_ids": ["ECFR_1090_285", "FR_2026_04127"]},
    {"topic": "Southern Maine", "conflict": "EPA's State Fuels page says RFG is still required in seven Maine counties. EPA's 2022 notice says it ended on September 30, 2021.", "we_used": "The notice.", "source_ids": ["EPA_STATE_FUELS", "FR_2022_18320"]},
    {"topic": "East Texas", "conflict": "EPA counts 95 counties and Texas 89. The six extra counties are around Dallas and Fort Worth.", "we_used": "Texas's list, with the six counties ended on December 21, 2023.", "source_ids": ["EPA_STATE_FUELS", "TX_114_309"]},
    {"topic": "El Paso", "conflict": "The Texas rule also bars gasoline that does not meet EPA's RFG specifications. EPA and the state agency describe only the 7.0 psi limit.", "we_used": "The 7.0 psi limit.", "source_ids": ["TX_115_252", "EPA_STATE_FUELS"]},
    {"topic": "Kansas City", "conflict": "EPA's vapor pressure page calls the old limit 7.8 psi. The Federal Register notices and the State Fuels page say 7.0.", "we_used": "7.0 psi.", "source_ids": ["EPA_RVP", "FR_2021_04763", "FR_2021_04764", "EPA_STATE_FUELS"]},
    {"topic": "Illinois side of St. Louis", "conflict": "EPA's State Fuels page says the old 7.2 psi rule covered eight counties. The notice names four.", "we_used": "The four counties.", "source_ids": ["EPA_STATE_FUELS", "FR_2014_23767"]},
    {"topic": "Phoenix start of 7.0 psi", "conflict": "Arizona law says 'after May 31'. EPA's page shows May 31.", "we_used": "June 1.", "source_ids": ["AZ_3_3433", "EPA_STATE_FUELS"]},
    {"topic": "Vermont", "conflict": "EPA says Vermont's federal plan bars the ethanol allowance. The rule is not in the list of plan sections that we read.", "we_used": "The state rule, as the 2026 executive order quotes it.", "source_ids": ["EPA_RVP", "EPA_VT_SIP", "VT_EO_2026"]},
    {"topic": "States that bar the ethanol allowance", "conflict": "EPA's page names Maine, New York, Texas and Vermont as examples. New Jersey and Connecticut also have 9.0 psi rules in their federal plans that make no exception for ethanol.",
     "we_used": "The state rules. RFG hides both in a normal summer.", "source_ids": ["EPA_RVP", "NJ_25_3", "ECFR_52_NJ", "CT_174_20", "ECFR_52_CT"]},
    {"topic": "Connecticut's two rules", "conflict": "The fuel quality rule allows blends 1.0 psi more. The air rule makes no exception.", "we_used": "The air rule, because it is stricter.", "source_ids": ["CT_14_327D", "CT_174_20"]},
    {"topic": "Maryland's second RFG region", "conflict": "The state's 2026 notice gives 7.4 psi for both regions. The rule gives 8.3 psi for Cecil County.", "we_used": "The rule.", "source_ids": ["MD_2026", "MD_COMAR"]},
    {"topic": "California in summer 2026", "conflict": "A consultant's article counts Sacramento among the areas that relaxed. California's air agency kept its limits until September 28, 2026.", "we_used": "The agency.",
     "source_ids": ["STILLWATER_2026", "CARB_ADV_2026"]},
    {"topic": "Alabama's two departments", "conflict": "The environment department says that Alabama has no pressure or ethanol rule and defers to EPA. The agriculture department's rule gives 9 to 10% ethanol an extra 1.0 psi and sets classes by month.",
     "we_used": "The rule. What it meant for E15 in 2026 is unknown.", "source_ids": ["AL_2026", "AL_80_1_16"]},
    {"topic": "Wisconsin's summer allowance", "conflict": "The department said in 2023 that it planned to allow it through NIST Handbook 130. The rule in force names ASTM D4814-24b but not the handbook.",
     "we_used": "10.0 psi for E10 from federal law, with a warning. E15 is unknown outside EPA waivers.", "source_ids": ["WI_94_FINAL", "WI_94_210"]},
    {"topic": "Date of Virginia's memo", "conflict": "The memo is dated April 24, 2026. A trade association calls it the memo of April 26.", "we_used": "April 24.", "source_ids": ["VA_2026", "VA_ASSOC_2026"]},
    {"topic": "Dates in the 2026 letters", "conflict": "The September 8 letter prints an end date in 2006 for Texas. The December 21 letter gives January 15, 2026 once and January 15, 2027 once.", "we_used": "October 1, 2026 and January 15, 2027.", "source_ids": ["LTR_2026_09_08", "LTR_2026_12_21"]},
    {"topic": "E15 waiver of August 2024", "conflict": "EPA's page gives August 9 to 29, which is 21 days. The law allows 20 at a time.", "we_used": "The dates on EPA's page.", "source_ids": ["EPA_WAIVERS"]},
    {"topic": "Sulfur", "conflict": "EPA's page calls 10 ppm a maximum. The rule makes it a yearly average, with caps of 80 and 95 ppm.", "we_used": "The rule.", "source_ids": ["EPA_SULFUR", "ECFR_1090_205"]},
    {"topic": "RFG share", "conflict": "EPA's RFG page says about 25% of US gasoline is reformulated. The 2020 rule says its surveys test about 30% of the pool.", "we_used": "25%.", "source_ids": ["EPA_RFG", "FR_2020_23164"]},
]


def assume(aid: str, name: str, value: float | str, low: float | str, high: float | str, unit: str, reasoning: str, sources: list[str]) -> Json:
    """A useful number with no public source. The application shows it as an assumption that the user can edit."""
    return {"id": aid, "name": name, "basis": "assumption", "value": value, "low": low, "high": high, "unit": unit, "reasoning": reasoning, "source_ids": sources}


ASSUMPTIONS: list[Json] = [
    assume("ETHANOL_BOOST_SUMMER", "Pressure that 10% ethanol adds to a summer base", 1.2, 1.0, 1.3, "psi",
           "No public source gives one figure. Pipeline limits before and after ethanol differ by 1.0 (9.0 to 10.0, 7.0 to 8.0), 1.2 (7.8 to 9.0, 6.6 to 7.8) and 1.3 (5.7 to 7.0). The boost grows as the base pressure falls.",
           ["BPL_63", "ET_SPECS", "OKE_AZ", "KM_3_7"]),
    assume("ETHANOL_BOOST_WINTER", "Pressure that 10% ethanol adds to a winter base", 0.7, 0.5, 1.0, "psi",
           "Pipeline limits before and after ethanol differ by 1.0 (11.5 to 12.5), 0.6 (12.9 to 13.5) and 0.5 (14.5 to 15.0, 15.0 to 15.5).", ["BPL_63", "ET_SPECS"]),
    assume("RBOB_NEAT_PRESSURE", "Pressure of summer RBOB before ethanol", 6.4, 6.1, 6.4, "psi",
           "Operators ask only for a report of the neat value. EPA uses 6.4. The low figure takes away the 1.3 psi boost seen in the lowest-pressure grades.", ["FR_2024_04023", "BPL_63", "OKE_AZ"]),
    assume("SPRING_MARGIN", "Safety margin below the summer limit during the spring turn", 0.2, 0.0, 0.5, "psi",
           "Buckeye publishes 0.2 psi for March and April. ONEOK uses 0.5 (8.5 for 9.0, 7.3 for 7.8). Other systems do not publish one.", ["BPL_63", "OKE_V", "OKE_V78"]),
    assume("MICHIGAN_TERMINAL_START", "First day of the 7.0 psi season at Detroit terminals", "05-01", "04-01", "06-01", "month-day",
           "The state rule sets dates only at the pump. The federal season starts at terminals on May 1. Energy Transfer moves its Detroit grade on April 1.", ["FR_E7_1421", "ECFR_1090_80", "ET_SPECS"]),
]

UNKNOWNS: list[Json] = [
    {"topic": "Colonial Pipeline's own product specifications", "why": "The company's site and FERC's site refused automated access.", "effect": "Return unknown for Colonial grades. Buckeye's table is a guide only."},
    {"topic": "Wolverine, West Shore, Badger and Olympic pipelines", "why": "We found no public specification, or the site refused access.", "effect": "Return unknown for these systems."},
    {"topic": "ASTM's table of volatility classes by state and month", "why": "Copyrighted and not public.", "effect": "No winter limit can be given for a state without its own published table."},
    {"topic": "Whether the December 2026 law overrides state rules on E15", "why": "We found no EPA or state statement.", "effect": "The file applies the state rules as written. E15 gets the base limit in Nevada, Virginia, Illinois, Utah, Washington, Colorado, Alabama, southeast Michigan and two Indiana counties. Treat summer 2027 there as uncertain."},
    {"topic": "E10 in summer in Iowa, Missouri and Wisconsin", "why": "The states' own texts stop the extra pressure from June 1 to September 15. ASTM D4814 may supply it, but we did not read that standard.", "effect": "The file gives E10 10.0 psi from federal law, with a warning. E15 is unknown."},
    {"topic": "What Maine did during the 2026 waivers", "why": "No state notice was found, and the state's site refused access.", "effect": "Return unknown for Maine from March 25 to September 15, 2026."},
    {"topic": "Official 2026 notices from New York, New Jersey and Connecticut", "why": "For New York the only source is a trade association letter that quotes the department. For New Jersey and Connecticut it is a consultant's article. We found no state page.",
     "effect": "The file shows that all three kept 9.0 psi. Use it, with that caution."},
    {"topic": "State positions on E15 in summer 2026: Iowa, Washington, Colorado, Tennessee and Alabama; Utah after May 20; Florida after July 29", "why": "We found no state statement for those dates.", "effect": "Return unknown for E15 there. E10 is not affected."},
    {"topic": "Rhode Island from September 1 to 15, 2026", "why": "We found no state order for EPA's early switch to winter gasoline.", "effect": "Return unknown for those two weeks."},
    {"topic": "How states treated E15 in the waiver summers of 2022 to 2025", "why": "We looked at Wisconsin only.", "effect": "Return unknown for E15 in those summers in the states with their own ethanol rule, except Wisconsin from 2024 and Nevada, which EPA left out."},
    {"topic": "Indiana's vote on December 17, 2026", "why": "The result was not posted when we read the board's page.", "effect": "The Clark and Floyd rule stays marked as suspended."},
    {"topic": "Georgia's amended gasoline rule", "why": "The change was proposed in November 2025. We could not confirm that it was adopted.", "effect": "The winter table shows the 2020 text. E15 in Georgia is unknown: the old text holds it to the base limit, the proposal gives it EPA's allowance."},
    {"topic": "Other states' fuel quality rules on E15", "why": "We read the rules of 21 states, and of parts of Michigan and Indiana. e15.states_not_read lists the 20 places that we did not read.", "effect": "In those places the file shows the federal answer for E15. Check the state rule before you rely on it."},
    {"topic": "Arizona bills on fuel standards (HB 2955 and HB 2400)", "why": "We did not confirm their outcome.", "effect": "The Phoenix rules shown are the ones in the current state code."},
    {"topic": "Michigan's terminal date", "why": "The state rule gives only pump dates.", "effect": "See the assumption MICHIGAN_TERMINAL_START."},
    {"topic": "Season dates and ethanol treatment of the ended Georgia and Ohio rules", "why": "The notices that ended them do not say.", "effect": "Past limits there are known, but not the exact season."},
    {"topic": "Start dates: Vermont's rule, Maryland's limits for its RFG counties, the Nevada, Georgia and Iowa ethanol rules, four winter oxygen programmes, and the Pinal and Yavapai parts of the Phoenix area", "why": "Not in the documents we read.", "effect": "The rows have a null start date. Treat the rule as in force today, not as in force in every past year."},
    {"topic": "Date on which Washington, D.C. became a mandatory RFG area", "why": "Not found.", "effect": "None on the limit. RFG has applied there since 1995."},
    {"topic": "Older federal 7.8 psi areas", "why": "The table in force until 2021 also showed 7.8 psi for ozone areas in Arizona, Arkansas, California, the District of Columbia, Kansas, Maryland, Mississippi, Missouri, New Mexico, Oklahoma and Virginia. We did not map them.", "effect": "For those states, do not use the area file for federal 7.8 psi history before 2021."},
    {"topic": "Temporary limits in EPA's waivers of 2014 to 2021", "why": "We did not open those letters.", "effect": "The overrides are null, so the limit in those windows is unknown."},
    {"topic": "The exact line of the Las Vegas winter oxygen area", "why": "We did not open the county rule.", "effect": "The Clark County row is marked partial."},
    {"topic": "Ethanol content laws in Washington, Louisiana and Pennsylvania", "why": "Not opened.", "effect": "The list of state ethanol rules is not complete."},
    {"topic": "How EIA files CARBOB and AZRBOB in its data", "why": "The EIA pages we read do not say.", "effect": "They carry the general blending-component id."},
]


# --------------------------------------------------------------------------------------
# Build: find the county codes, check everything, write the files
# --------------------------------------------------------------------------------------

Counties = dict[str, dict[str, tuple[str, str]]]
AREA_FIELDS = ["fips", "state", "county", "program_id", "partial", "effective_from", "effective_to", "source_id", "area", "note"]
ISO_DATE_KEYS = {"effective_from", "effective_to", "suspended_from", "suspended_to", "issued", "start", "end", "date", "requested", "effective_in_rule", "reversed", "signed", "document_date"}


def read_census(path: Path | None) -> Counties:
    """The Census Bureau's 2020 county list: state code, then lower-case name, then FIPS code and full name."""
    if path:
        text = path.read_text(encoding="utf-8-sig")
    else:
        with urllib.request.urlopen(CENSUS_URL, timeout=60) as reply:
            text = reply.read().decode("utf-8-sig")
    if not text.startswith("STATE|STATEFP|COUNTYFP"):
        raise ValueError("the county list does not look like the Census file")
    counties: Counties = {}
    for row in csv.DictReader(text.splitlines(), delimiter="|"):
        counties.setdefault(row["STATE"], {})[row["COUNTYNAME"].lower()] = (row["STATEFP"] + row["COUNTYFP"], row["COUNTYNAME"])
    return counties


def split_names(names: str) -> list[str]:
    return [name.strip() for name in names.split(",") if name.strip()]


def find_county(counties: Counties, state: str, name: str) -> tuple[str, str]:
    """A bare name means the county or parish. An independent city must be written out, as in "Baltimore city"."""
    for ending in ("", " county", " parish"):
        if hit := counties[state].get(name.lower() + ending):
            return hit
    raise ValueError(f"no such county: {name}, {state}")


def area_rows(counties: Counties) -> list[dict[str, str]]:
    """One row for each county, programme, area and start date."""
    rows = []
    for a in AREAS:
        left_out = {find_county(counties, a.state, name)[0] for name in split_names(a.exclude)}
        found = counties[a.state].values() if a.counties == "*" else [find_county(counties, a.state, name) for name in split_names(a.counties)]
        rows += [{"fips": fips, "state": a.state, "county": name, "program_id": a.program, "partial": "true" if a.partial else "false", "effective_from": a.since or "",
                  "effective_to": a.until or "", "source_id": a.source, "area": a.area, "note": a.note} for fips, name in found if fips not in left_out]
    return sorted(rows, key=lambda r: (r["fips"], r["program_id"], r["effective_from"], r["area"]))


def all_waivers(counties: Counties) -> list[Json]:
    """Every waiver in date order, with county codes added where a waiver covers only part of a state."""
    waivers = sorted([*regional_waivers(), *e15_waivers(), *national_2026()], key=lambda w: (w["start"], w["id"]))
    for w in waivers:
        if w["counties"]:
            w["county_fips"] = sorted(find_county(counties, state, name)[0] for state, names in w["counties"].items() for name in split_names(names))
    return waivers


def document(counties: Counties) -> Json:
    return {
        "title": "US gasoline specifications: the rules that split the market",
        "as_of": AS_OF, "conventions": CONVENTIONS, "federal": FEDERAL, "definitions": DEFINITIONS, "pools": POOLS, "blendstocks": BLENDSTOCKS,
        "california_phase_3": CARFG3, "arizona_recipes": AZ_RECIPES, "programs": PROGRAMS, "e15": E15, "midwest_e10_change": MIDWEST,
        "waivers": all_waivers(counties), "state_responses": STATE_RESPONSES, "winter": WINTER, "state_ethanol_rules": STATE_ETHANOL_RULES,
        "transitions": TRANSITIONS, "pipeline_specs": PIPELINE_SPECS, "watch_list": WATCH_LIST, "source_conflicts": SOURCE_CONFLICTS,
        "assumptions": ASSUMPTIONS, "unknowns": UNKNOWNS, "sources": SOURCES}


def walk(node: Any, path: str = "") -> Iterator[tuple[str, str, Any]]:
    """Every key in the document with its path and value."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield f"{path}.{key}", key, value
            yield from walk(value, f"{path}.{key}")
    elif isinstance(node, list):
        for number, value in enumerate(node):
            yield from walk(value, f"{path}[{number}]")


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [] if value is None else [value]


def real_date(text: str) -> bool:
    try:
        return date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def bad_values(doc: Json) -> list[str]:
    """Broken references and dates that do not exist."""
    problems = []
    for path, key, value in walk({k: v for k, v in doc.items() if k != "sources"}):
        if key.endswith("source_ids"):
            problems += [f"{path}: unknown source {i}" for i in as_list(value) if i not in SOURCES]
        elif key in ("program_ids", "program_id", "left_out_program_ids"):
            problems += [f"{path}: unknown programme {i}" for i in as_list(value) if i not in PROGRAM_IDS]
        elif key in ("pool_id", "pool_ids"):
            problems += [f"{path}: unknown pool {i}" for i in as_list(value) if i not in POOL_IDS]
        elif key.endswith("_mmdd") and value is not None and not (re.fullmatch(r"\d\d-\d\d", value) and real_date(f"2024-{value}")):
            problems.append(f"{path}: bad day {value}")
        elif key in ISO_DATE_KEYS and isinstance(value, str) and not real_date(value):
            problems.append(f"{path}: bad date {value}")
        if isinstance(value, dict):
            problems += [f"{path}: ends before it starts" for a, b in (("start", "end"), ("effective_from", "effective_to")) if value.get(a) and value.get(b) and value[a] > value[b]]
    return problems


def find_problems(doc: Json, rows: list[dict[str, str]]) -> list[str]:
    """Everything that would make the files wrong or hard to use. An empty list means that they can be written."""
    problems = bad_values(doc)
    for name in ("programs", "pools", "waivers", "transitions", "pipeline_specs", "watch_list", "assumptions"):
        problems += [f"{name}: {i} appears {n} times" for i, n in Counter(item["id"] for item in doc[name]).items() if n > 1]
    problems += [f"area row repeated: {key}" for key, n in Counter((r["fips"], r["program_id"], r["area"], r["effective_from"]) for r in rows).items() if n > 1]
    problems += [f"area row with unknown programme or source: {r}" for r in rows if r["program_id"] not in PROGRAM_IDS or r["source_id"] not in SOURCES]
    mapped = {r["program_id"] for r in rows}
    problems += [f"programme without counties: {p['id']}" for p in PROGRAMS if p["id"] not in mapped and not p["is_default"]]
    problems += [f"pressure limit without an answer for E15: {p['id']}" for p in PROGRAMS if p["summer_rvp_max_psi"] is not None and p["e15_rule"] is None]
    e15_rules = {p["id"]: p["e15_rule"] for p in PROGRAMS}
    problems += [f"two answers for E15 in {r['state']}" for r in doc["e15"]["state_rules"] if r["program_id"] and e15_rules[r["program_id"]] != SUMMER_RULES[r["summer_rule"]][0]]
    cited = {i for _, key, value in walk(doc) if key.endswith("source_ids") for i in as_list(value)} | {r["source_id"] for r in rows}
    problems += [f"source that nothing cites: {i}" for i in SOURCES if i not in cited]
    return problems


def write_files(doc: Json, rows: list[dict[str, str]]) -> None:
    (REFERENCE_DIR / "gasoline_specs.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    with (REFERENCE_DIR / "gasoline_spec_areas.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, AREA_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Write gasoline_specs.json and gasoline_spec_areas.csv.")
    parser.add_argument("--census", type=Path, help="a saved copy of the Census county list")
    parser.add_argument("--replace-checked", action="store_true", help="write even though a person has checked and corrected the stored files since")
    args = parser.parse_args()
    # A fact-checker corrected 86 records in the stored files on 30 December 2026 and marked what was confirmed. This script
    # holds the text from before. The stored files are now the master: edit them by hand, and use the script only to start over.
    stored = REFERENCE_DIR / "gasoline_specs.json"
    if stored.exists() and '"verified_on"' in stored.read_text(encoding="utf-8") and not args.replace_checked:
        raise SystemExit("Nothing was written. The stored files were checked and corrected by hand after this script had made them. "
                         "Edit data/reference/gasoline_specs.json and gasoline_spec_areas.csv directly, or start over with --replace-checked.")
    counties = read_census(args.census)
    rows, doc = area_rows(counties), document(counties)
    if problems := find_problems(doc, rows):
        raise SystemExit("Nothing was written.\n" + "\n".join(problems))
    write_files(doc, rows)
    print(f"{len(PROGRAMS)} programmes, {len(rows)} area rows in {len({r['fips'] for r in rows})} counties, {len(doc['waivers'])} waiver windows, "
          f"{len(TRANSITIONS)} calendar entries, {len(SOURCES)} sources, {len(ASSUMPTIONS)} assumptions, {len(UNKNOWNS)} unknowns -> {REFERENCE_DIR}")


if __name__ == "__main__":
    main()
