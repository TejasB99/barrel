"""Turn names that agencies publish in capitals into names people can read on a map.

Only the letter case, a few standard abbreviations and certain misspellings change. The
original string stays in the source file, and a layer keeps it too when the wording changes.
"""

from __future__ import annotations

import re

# Written in capitals by their owners, or abbreviations that contain a vowel. Short words without a vowel keep their capitals anyway.
CAPITALS = set("""
    ABC ABQ AC ACBL ADM AEGS AFB AFLAK AGP ATEX BKEP BNSF BP CALNEV CE CENEX CHS CITGO CPI CTI DCP DFW EMCC EPIC ERPC ETCO HERO HF HFOTCO ICP IES II
    III IMTT IRPL IV KM LBC LLC LLLP LLP LOOP LP LPG LVA MGP MOC MPLX NGL NGLS NIC ONEOK OT PBF POET PPL PTSI RBF REG SALA SE SFPP TEPPCO TLP TPSI
    TPSL UNEV US USA VCP VPT WEI
""".split())
SPELLED = {word.upper(): word for word in """
    AmeriGas ArkLaTex BakkenLink BioEnergy BioUrja BridgeTex ConocoPhillips CountryMark DeBruce EnLink ExxonMobil FutureFuel GreenAmerica GreenFuels LaSalle
    MarkWest MidAmerican NuStar SemGroup SemMaterials TransCanada TransMontaigne WestRock
""".split()}
ABBREVIATIONS = {
    "CNTY": "County", "HLDG": "Holding", "HWY": "Highway", "INTL": "International", "JCT": "Junction", "LIQ": "Liquids", "OPER": "Operating",
    "PRCSG": "Processing", "PTNRS": "Partners", "REFG": "Refining", "SPLY": "Supply", "STGE": "Storage", "SVC": "Service", "SVCS": "Services",
    "TERMLS": "Terminals", "TMNLS": "Terminals", "TRML": "Terminal", "TRMNL": "Terminal", "TRMNLS": "Terminals",
}
# Short words that are ordinary names or titles, not initials.
ORDINARY = set("BLVD CO DR FT JR LTD MR MT MTN PT RD SGT SR ST".split())
# State codes that are also words. They keep their capitals only at the end of a name or after a comma.
WORD_CODES = {"AL", "CO", "DE", "HI", "ID", "IN", "LA", "MA", "ME", "MT", "OH", "OK", "OR", "PA"}
SMALL = {"and", "at", "by", "for", "in", "of", "on", "the", "to"}
MISSPELT = {                                       # certain errors in EIA's pipeline names
    "Centenial": "Centennial", "Chapparal": "Chaparral", "COLONIALPIPELINE": "COLONIAL PIPELINE", "EXXON MOBIL": "EXXONMOBIL", "KINDERMORGAN": "KINDER MORGAN", "Millenium": "Millennium", "OHare": "O'Hare",
    "Pakota": "Patoka", "Pasedena": "Pasadena", "PHILLIPS66": "PHILLIPS 66", "Pipeine": "Pipeline", "Pipline": "Pipeline", "River Rogue": "River Rouge", "Rouger": "Rouge", "Sarina": "Sarnia",
    "SFPP_NORTH": "SFPP North", "SFPP_SOUTH": "SFPP South", "Systmem": "System", "TransMountain": "Trans Mountain", "Witchia": "Wichita",
    "Woodriver": "Wood River", "Patoka ,": "Patoka,", "\\": " / ",
}


def tidy(text: str | None, state: str | None = None) -> str:
    """A readable version of a published name. ``state`` is the postal code of the place, which stays in capitals."""
    text = " ".join((text or "").split())
    for wrong, right in MISSPELT.items():
        text = text.replace(wrong, right)
    letters = [c for c in text if c.isalpha()]
    if text.upper() in {"", "NA", "N/A", "NOT AVAILABLE", "UNKNOWN"}:
        return ""
    if sum(c.isupper() for c in letters) <= len(letters) / 2:        # already in mixed case
        return re.sub(r"\bpipeline\b", "Pipeline", text)
    words = text.split(" ")
    out = []
    for i, w in enumerate(words):
        is_code = i > 0 and w.strip(",.") == state and (i == len(words) - 1 or words[i - 1].endswith(",") or state not in WORD_CODES)
        out.append(w if is_code else _word(w, first=i == 0))
    return " ".join(out)


def _word(word: str, *, first: bool) -> str:
    parts = re.split(r"([-/&(),#]+)", word)
    return "".join(p if i % 2 else _part(p, first and i == 0) for i, p in enumerate(parts))


def _part(part: str, first: bool) -> str:
    core = part.strip(".,'\"").upper()
    if not core or not part.isupper() and any(c.islower() for c in part):
        return part
    if core in SPELLED:
        return part.replace(core, SPELLED[core])
    if core in ABBREVIATIONS:
        return ABBREVIATIONS[core]
    if core in CAPITALS or re.fullmatch(r"(?:[A-Z]\.)+[A-Z]?\.?", part):
        return part
    if re.fullmatch(r"\d+(ST|ND|RD|TH)", core):
        return part.lower()
    if any(c.isdigit() for c in core) or (len(core) <= 4 and core not in ORDINARY and not re.search("[AEIOUY]", core)):
        return part
    if part.lower() in SMALL and not first:
        return part.lower()
    if core.startswith("MC") and len(core) > 5:
        return "Mc" + part[2:].capitalize()
    if part[1:2] == "'" and len(part) > 2:                            # O'Hare, D'Iberville
        return part[:2] + part[2:].capitalize()
    return part.capitalize()
