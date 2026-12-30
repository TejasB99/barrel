import { beforeAll, describe, expect, it } from "vitest";
import { serveData } from "./disk";
import { load } from "./files";
import { barrels, clean, company, monthOf, perDay, portName, siteName } from "./names";

const KEYS = ["productLines", "crudeLines", "hglLines", "productTerminals", "crudeTerminals", "rail", "reserve", "ethanol", "biodiesel", "renewableDiesel", "platforms", "ports", "docks"] as const;
/** Four or more capitals that belong there. */
const ACRONYMS = new Set(("AEGS AFLAK ATEX BKEP BOSTCO CALNEV CENEX CITGO DAPL DDLC DWPF ECHO EIEC EMCC EPIC ETCO GATX GCLP GIGS HERO HFOTCO HWRT IMTT IRPL KNOC LACT "
  + "LLLP LLOG LOOP MPLX ONEOK PECO POET PSEG QTRS SALA SFPP SWPL TAPS TEPPCO TPSI TPSL UNEV UNOCAL").split(" "));

const names = new Set<string>();
beforeAll(async () => {
  serveData();
  for (const key of KEYS) for (const { properties } of await load(key)) {
    const p = properties as { name: string; operator?: string; port?: string | null; town?: string };
    for (const s of [p.name, p.operator, p.port, p.town]) if (s) names.add(s);
  }
});

describe("names", () => {
  it("come out clean for every site in the files", () => {
    expect(names.size).toBeGreaterThan(3000);
    const bad = [...names].map(clean).filter((s) =>
      /\s{2}|^\s|\s$|\s[,.;)]|\(\s|\w\(|\w-\s(?!and |or )|\s-\w|,(?!\s|\d{3}\b)/.test(s) || /[A-Za-z]0[A-Za-z]/.test(s)
      || (s.match(/\b[A-Z]{4,}\b/g) ?? []).some((w) => !ACRONYMS.has(w)));
    expect(bad).toEqual([]);
  });

  it("keep every figure and never lose a word", () => {
    for (const s of names) {
      const was = s.replace("M0N", "MON").replace("Asphalt 7 ", "Asphalt & "), digits = (t: string) => t.replace(/\D/g, "");
      expect(digits(clean(s))).toBe(digits(was));
      expect(clean(s).split(/[\s-]+/).length).toBeGreaterThanOrEqual(s.trim().split(/\s+/).length - 3);
    }
  });

  it("repair known slips", () => {
    expect(clean("Baytank ( Odfjell ) Ship Terminal No 1")).toBe("Baytank (Odfjell) Ship Terminal No 1");
    expect(clean("Flint Hills Resources LP- San Antoni")).toBe("Flint Hills Resources LP - San Antonio");
    expect(clean("Magellan Midstream Partners., Houston Terminal Wharf, Ship- Dock No. 2")).toBe("Magellan Midstream Partners., Houston Terminal Wharf, Ship-Dock No. 2");
    expect(clean("Paktank Corp., Deer Park Terminal Wharf, Ship- and Barge-Dock No. 1")).toBe("Paktank Corp., Deer Park Terminal Wharf, Ship- and Barge-Dock No. 1");
    expect(clean("M0NSANTO Co Addyston Plastics Plant")).toBe("Monsanto Co Addyston Plastics Plant");
    expect(clean("Kinder Morgan-Argo, Il Terminal")).toBe("Kinder Morgan-Argo, IL Terminal");
    expect(clean("Apex Oii Jacksonville Terl")).toBe("Apex Oil Jacksonville Terminal");
    expect(clean("Phillips 66 Carrier LLC - Kansas Cit")).toBe("Phillips 66 Carrier LLC - Kansas City");
  });

  it("write out words cut short, and give initials their capitals", () => {
    expect(clean("Hull Ug Storage")).toBe("Hull Underground Storage");
    expect(clean("Jpa, Talleyrand DKS & Term Berth 1")).toBe("JPA, Talleyrand Docks & Terminal Berth 1");
    expect(clean("Gpu Generation Co Sayreville Gen Sta Wharf")).toBe("GPU Generation Co Sayreville Generating Station Wharf");
    expect(clean("Consolidated Edison Co., 59th St. Sta. Pier No. 98")).toBe("Consolidated Edison Co., 59th St. Station Pier No. 98");
    expect(clean("Tidewater Term Co., Pasco Term., Petro Dock")).toBe("Tidewater Term Co., Pasco Terminal, Petro Dock");
    expect(clean("South Florida Materials Corp Dba Vecenergy")).toBe("South Florida Materials Corp dba Vecenergy");
    expect(clean("PBF Energy Inc., NO. 1 Dock")).toBe("PBF Energy Inc., No. 1 Dock");
    // Words that only look like the ones above.
    for (const s of ["CountryMark Co-Op", "Jal LPG Storage", "Mt Vernon", "Port 33", "Statesville"]) expect(clean(s)).toBe(s);
  });

  it("name ports as charts do", () => {
    expect(portName("Houston Port Authority")).toBe("Port of Houston");
    expect(portName("Lake Charles Harbor District")).toBe("Port of Lake Charles");
    expect(portName("Philadelphia Regional Port")).toBe("Port of Philadelphia");
    expect(portName("Corpus Christi")).toBe("Port of Corpus Christi");
    expect(portName("Port of Greater Baton Rouge")).toBe("Port of Greater Baton Rouge");
    expect(portName("Port Arthur")).toBe("Port Arthur");
    expect(portName("New York")).toBe("Port of New York and New Jersey");
    expect(portName("Panama City Port Authority")).toBe("Port of Panama City");
    expect(portName("Toledo-Lucas County Port")).toBe("Toledo-Lucas County Port");
    expect(portName("Port of Iberia District")).toBe("Port of Iberia");
  });

  it("say who runs a site as the market does, then where it is", () => {
    expect(siteName("Nederland", "Sunoco Logistics Partners LP")).toBe("Sunoco Nederland");
    expect(siteName("Magellan Cushing", "Magellan Midstream Partners")).toBe("Magellan Cushing");
    expect(siteName("South Houston", "ExxonMobil P L Co")).toBe("ExxonMobil South Houston");
    expect(siteName("Cut Off", "LOOP LLC")).toBe("LOOP");
    expect(siteName("El Segundo CA", "Chevron USA Inc El Segundo")).toBe("Chevron El Segundo");
    expect(siteName("Des Moines IA", "Phillips 66 Company - Des Moines")).toBe("Phillips 66 Des Moines");
    expect(siteName("Flint Hills Resources LP-Waupun", "Flint Hills Resources LP")).toBe("Flint Hills Waupun");
    expect(siteName("Texas City", "Oiltanking Texas City LP")).toBe("Oiltanking Texas City");
    expect(siteName("Lake City", "Associated Asphalt Lake City LLC")).toBe("Associated Asphalt Lake City");
    expect(siteName("Global Stampede Terminal", "Global Companies, LLC")).toBe("Global Stampede Terminal");
    expect(siteName("Clearbrook", "Minnesota Pipeline Company, LLC")).toBe("Minnesota Pipeline Clearbrook");
    expect(siteName("Harborview Terminals Inc", "Harborview Terminals Inc")).toBe("Harborview Terminals");
    expect(siteName("Preston MN", "POET Biorefining - Preston")).toBe("POET Preston");
  });

  it("never repeat themselves, and leave out legal forms and states", async () => {
    const made: string[] = [];
    for (const key of ["productTerminals", "crudeTerminals", "ethanol", "biodiesel", "renewableDiesel"] as const) for (const { properties: p } of await load(key)) made.push(siteName(p.name, p.operator));
    expect(made.length).toBeGreaterThan(1800);
    expect(made.filter((s) => /\b([A-Za-z]{4,}(?: [A-Za-z]+)?) \1\b/i.test(s) || /\b(LLC|LLP|LP|Inc|Corp|Company|Corporation|Ltd)\b/.test(s) || /[ ,](?:TX|CA|LA|OK|IL|NJ|KS|MO|WA|FL|MS|MT|OH|TN)$/.test(s) || /^\W|[-,&]$/.test(s))).toEqual([]);
    expect(made.filter((s) => s.length > 56)).toEqual([]);
  });

  it("shorten companies", () => {
    expect(company("Plains All American Pipeline")).toBe("Plains All American Pipeline");
    expect(company("Shell Offshore Inc.")).toBe("Shell Offshore");
    expect(company("Magellan Pipeline Company, L.P.")).toBe("Magellan Pipeline");
  });
});

describe("figures", () => {
  it("carry a sensible number of digits", () => {
    expect(perDay(6864.891954)).toBe("6,860,000 b/d");
    expect(perDay(32.58)).toBe("32,600 b/d");
    expect(perDay(2500)).toBe("2,500,000 b/d");
    expect(barrels(267000)).toBe("267,000 bbl");
    expect(barrels(8480000)).toBe("8.48 million bbl");
    expect(barrels(40000000)).toBe("40 million bbl");
    expect(barrels(13058136)).toBe("13.1 million bbl");
    expect(monthOf("2026-11-30")).toBe("November 2026");
  });
});
