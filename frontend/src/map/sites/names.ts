/**
 * Names as a reader expects them. The public files were typed by hand over many years: stray spaces, capitals, a zero
 * for an O, words cut short. Only the writing is repaired here, never a fact.
 */

/** Whole names with a slip that no rule can see. */
const SLIPS: readonly [RegExp, string][] = [
  [/\bM0nsanto\b/i, "Monsanto"],
  [/\bTe Products Pipline\b/, "TE Products Pipeline"],
  [/\bPortland Pipe Lien\b/, "Portland Pipe Line"],
  [/\bWetsrock\b/, "Westrock"],
  [/\bSan Antoni$/, "San Antonio"],
  [/\bOwens Corni$/, "Owens Corning"],
  [/\bRoffing\b/, "Roofing"],
  [/\(Eiec\) Or\b/, "(EIEC) or"],
  [/\(Nsi\)/, "(NSI)"],
  [/\bHo NGL-/, "HO NGL - "],
  [/\bNGLS\b/, "NGLs"],
  [/\bEco-Energy DSTR\b/, "Eco-Energy Distribution"],
  [/\bStone Oil DSTR\b/, "Stone Oil Distributor"],
  [/\bBuckeye DVLP\b/, "Buckeye Development"],
  [/\bL\. (?=[PL]\.)/g, "L."],
  [/\bP L (?=Co\b|LLC\b)/, "Pipeline "],
  [/\bApex Oii\b/, "Apex Oil"],
  [/\bPipelint\b/, "Pipeline"],
  [/\bTerminalChesapeake\b/, "Terminal, Chesapeake"],
  [/\bKansas Cit$/, "Kansas City"],
  [/\bSeware\b/, "Sewaren"],
  [/\bGateset\b/, "Gate/SET"],
  [/\bAsphcane\b/, "Asphalt, Cane"],
  [/\bBaltimore So\b/, "Baltimore South"],
  [/\bCatoosa Em\b/, "Catoosa Emulsion"],
  [/\bEnt (?=Beaumont|Houston|Propane)/, "Enterprise "],
  [/\bOp Reno\b/, "OP Reno"],
  [/\bCo Llcente\b/, "Co LLC"],
  [/\bTermnal\b|\bTreml\b/, "Terminal"],
  [/\bTerminling\b|\bTermining\b/, "Terminaling"],
  [/\bCompnay\b/, "Company"],
  [/\bSupply Comp\b/, "Supply Company"],
  [/\bEnery\b/, "Energy"],
  [/\bResrcs\b/, "Resources"],
  [/\bConsrv\b/, "Conservation"],
  [/\bProdt\b/, "Product"],
  [/\bMisdtream\b/, "Midstream"],
  [/\bCarribean\b/, "Caribbean"],
  [/\bCareteret\b/, "Carteret"],
  [/\bGainsville\b/, "Gainesville"],
  [/\bCorp Christi\b/, "Corpus Christi"],
  [/\bFlint Hill Resources\b/, "Flint Hills Resources"],
  [/\bAsphalt 7 Emulsions\b/, "Asphalt & Emulsions"],
  [/\bBaton Rouge ELS\b/, "Baton Rouge"],
  [/\bIMTT IL\b/, "IMTT"],
  [/\bPipeline Station\/Terminal\b/, "Station"],
  [/\bEnterprise Inc Div of\b/, "Enterprise, Division of"],
  [/\bSouthwest Iowa Renewable$/, "Southwest Iowa Renewable Energy"],
  [/\bCountry Mark Coop\b/, "CountryMark Cooperative"],
  [/^Corp EMCC\b/, "EMCC"],
  [/\b(Lihue|Kahului|Hilo) Baseyard(kauai|maui|hawaii)\b/, "$1 Baseyard"],
  [/\bKansas Citybrighton\b/, "Kansas City, Brighton"],
  [/\bKoscoheritagenergy\b/, "Kosco Heritagenergy"],
  [/\bAsphal$/, "Asphalt"],
  [/\bIndusts\b/, "Industries"],
  [/`/g, "'"],
  [/\bPeuelas\b/, "Peñuelas"],
  [/\bRamberge\b/, "Ramberg"],
  [/\bBostco\b/, "BOSTCO"],
  [/\bSafety - ?Kleen\b/, "Safety-Kleen"],
  // The list of refineries writes the company like a name, so the whole map does.
  [/\bCITGO\b/g, "Citgo"],
  [/\bMt\.? Belvieu\b/, "Mont Belvieu"],
  [/^GP West\b/, "Galena Park West"],
  // The town and its refinery are Sweeny, Texas.
  [/\bSweeney\b/, "Sweeny"],
  [/^Roofing & Asphalt Div of Owens Corning$/, "Owens Corning Roofing & Asphalt"],
  [/\bGenerating Station W$/, "Generating Station Wharf"],
];

/** Words cut short. "Term Co" and "Term Corp" belong to the names of companies and stay as they are. */
const SHORT: readonly [RegExp, string][] = [
  [/\bTerm\b\.?(?! Co)|\bTerl\b/g, "Terminal"],
  [/\bGen Sta\b\.?/g, "Generating Station"],
  [/\bSta\b\.?/g, "Station"],
  [/\bUnld\b/g, "Unloading"],
  [/\bIsl\b/g, "Island"],
  [/\bDKS\b/g, "Docks"],
  [/\bDK\b/g, "Dock"],
  [/\bWHF\b/g, "Wharf"],
  [/\bFuel Oil PR\b/g, "Fuel Oil Pier"],
  [/\bPet Prod\b/g, "Petroleum Products"],
  [/\bServ Elec\b/g, "Service Electric"],
  [/\bTenn Valley Auth\b\.?/g, "Tennessee Valley Authority"],
  [/\bNav District\b/g, "Navigation District"],
  [/\bStorage-NGL Ugs\b/g, "NGL Underground Storage"],
  [/\bUgs\b|\bUg Storage\b/g, "Underground Storage"],
  [/\bPt (?=Everglades|Ybor)/g, "Port "],
  [/\bPt (?=Breeze|Complex)/g, "Point "],
  [/\bFt (?=Lauderdale|Worth|Myers|Smith|Pierce|Wayne|Dodge|Collins|Morgan)/g, "Fort "],
  [/\bDistr(?= Co\b)/g, "Distribution"],
  [/\bTransp(?= Co\b)/g, "Transportation"],
  [/\bNO\. (?=\d)/g, "No. "],
];

const REPAIRS = [...SLIPS, ...SHORT];

/** Initials that the public files write like words. */
const INITIALS = /(?<![-\w])(Aep|Cie|Els|Gatx|Gpu|Het|Itc|Itt|Jea|Jpa|Kei|Nas|Pbf|Poa|Tva)(?![-\w'])/g;

/** States that the public files write like words. "Me", "Or", "In" and "La" are left out: they are words too. */
const STATES = /(?<![-\w])(Ca|Il|Ky|Ny|Oh|Al|Tx|Nj|Fl)(?![-\w'])/g;

/** Words in capitals that are not acronyms: platform parts and a few places. */
const SHOUTED = /\b(COMP|CONTROL|DANOS|DRILL|MANTIS|NORCO|NORTH|PROCESS|PROD|TANK|TREATER|VALVE)\b/g;

/** Names that were cleaned before. Each one is asked for several times: for the map, for its card and for its id. */
const cleaned = new Map<string, string>();
export function clean(name: string): string {
  let s = cleaned.get(name);
  if (s === undefined) cleaned.set(name, (s = repaired(name)));
  return s;
}

function repaired(name: string): string {
  let s = name.normalize("NFC");
  s = s.replace(/\(\s+/g, "(").replace(/\s+\)/g, ")").replace(/(\w)\(/g, "$1 (");
  s = s.replace(/\s+,/g, ",").replace(/,(?=[^\s\d])/g, ", ").replace(/(\D),(?=\d)/g, "$1, ").replace(/\.,(?=\S)/g, "., ");
  // "2,4 and 5" is a list of docks, not the number 2.4.
  s = s.replace(/\b(\d),(\d)\b(?!\d)/g, "$1, $2");
  // "Ship- and Barge-Dock" is right; "Barge- Dock" and "LP- Austin" are not.
  s = s.replace(/\b(Ship|Barge)-\s+(?=Dock)/g, "$1-").replace(/(\w)-\s+(?!and\b|or\b)/g, "$1 - ").replace(/\s-(?=\w)/g, " - ");
  s = s.replace(STATES, (code) => code.toUpperCase()).replace(INITIALS, (word) => word.toUpperCase()).replace(/\bDba\b/, "dba");
  s = s.replace(SHOUTED, (word) => word[0] + word.slice(1).toLowerCase());
  for (const [was, right] of REPAIRS) s = s.replace(was, right);
  return s.replace(/\s{2,}/g, " ").replace(/[\s,]+$/, "").trim();
}

/** Company without its legal form, for a label or a line under a name. */
export const company = (name: string) =>
  clean(name).replace(/,?\s+(L\.?L\.?C\.?|L\.?L\.?L\.?P\.?|L\.?P\.?|Inc(orporated)?\.?|Corp(oration)?\.?|Co(mpany)?\.?|Ltd\.?)$/i, "").replace(/,?\s+(Co(mpany)?\.?)$/, "").trim() || clean(name);

/**
 * Companies by the name the market uses. The lists give the legal name of each subsidiary, often with the place added:
 * "Chevron USA Inc El Segundo", "Phillips 66 Pipeline LLC - ABQ". The card of a site still gives it in full.
 */
const MARKET: readonly (readonly [RegExp, string])[] = [
  [/^KM\b/, "Kinder Morgan"], [/^International Matex/, "IMTT"], [/^Intercontinental Terminals/, "ITC"], [/^Equilon\b/, "Shell"], [/^Paktank\b/, "Vopak"], [/^IES\b/, "Island Energy Services"],
  [/^Island Energy/, "Island Energy Services"], [/^Global Co/, "Global Companies"], [/^Colonial Terminal/, "Colonial Terminals"], [/^NGL Energy/, "NGL Energy Partners"],
  [/^Lucknow/, "Lucknow-Highspire"], [/^Petroleum Fuels? (&|and) T/, "Petroleum Fuel & Terminal"], [/ dba Vecenergy$/, "Vecenergy"], [/^The Gas Co/, "Hawaii Gas"], [/^Battleground Oil/, "Kinder Morgan BOSTCO"],
  ...["Ag Processing", "Alyeska", "Andeavor", "BKEP", "BP", "BWC", "Buckeye", "CHS", "Citgo", "Chevron Phillips", "Chevron", "Coffeyville Resources", "CountryMark", "Crestwood", "Delek", "Enbridge", "Energy Transfer",
    "Enterprise", "Ergon", "ExxonMobil", "Flint Hills", "HF Sinclair", "Holly", "Hunt", "IMTT", "Kinder Morgan", "LBC", "LOOP", "MPLX", "Magellan", "Marathon", "Martin", "Motiva", "NuStar", "ONEOK",
    "Odfjell", "Oiltanking", "PBF", "POET", "Par Hawaii", "Phillips 66", "Plains", "Premcor", "Shell", "Sinclair", "Sprague", "Stolthaven", "Suncor", "Sunoco", "Targa", "Tesoro", "TransMontaigne", "Valero", "Vopak",
    "Zenith Energy"].map((name) => [new RegExp(`^${name}\\b`), name] as const),
];
/** What other companies add to their name, and what tells a reader nothing. "Terminals" and "Pipeline" stay: "Minnesota Pipeline" is not Minnesota. */
const TRADE = /( (and|&|Partners?|Partnership|Marketing|Supply|Holdings?|Operations?|Operating|Products|Storage|Company|Co|USA))+$/;
/** The state after a place, as in "El Segundo CA" or "Joliet, IL Terminal". The map shows where that is. */
const STATE = /,? (AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY)(?=$|,| (Terminal|Asphalt|Dry Mill|Wet Mill|North|South|MOC)\b)/g;
const SIDES: Record<string, string> = { N: "North", S: "South", E: "East", W: "West" };
const wordsOf = (s: string) => s.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
export const marketName = (operator: string) => MARKET.find(([test]) => test.test(clean(operator)))?.[1];

/** Name of a terminal or plant for the map: who runs it, then the place. No word stands there twice, and no legal form. */
export function siteName(name: string, operator: string): string {
  const full = clean(operator), legal = company(full).replace(STATE, ""), known = marketName(operator), said = clean(name);
  let own = said.startsWith(full) ? said.slice(full.length).replace(/^[\s,-]+/, "") : said;
  // POET puts the place into the name of each company, and the list then adds the nearest town.
  own = /^POET Biorefining - (.+)$/.exec(legal)?.[1] ?? own;
  own = company(own).replace(STATE, "").replace(/^([NSEW]) (?=[A-Z][a-z])/, (_, side: string) => `${SIDES[side]} `);
  if (!own) return legal;
  // "Global Stampede Terminal" of Global Companies and "McCall Terminal Portland" of McCall Oil & Chemical say enough.
  const mine = wordsOf(own), holds = (firm: string) => { const all = wordsOf(firm); return ` ${mine.join(" ")} `.includes(` ${all.join(" ")} `) || (all[0]!.length > 2 && all[0] !== "the" && all[0] === mine[0]); };
  if (known) {
    if (known === "LOOP") return known;
    if (known === own) return `${known} Terminal`;
    if (holds(known)) return own.replace(new RegExp(`^${known}( Resources)?( LP)?\\s*-\\s*`), `${known} `);
    own = own.replace(/^KM /, "");
    return known.endsWith(own) ? `${known} Terminal` : joined(known, own);
  }
  if (mine.every((word) => wordsOf(legal).includes(word))) return legal;
  const firm = legal.replace(TRADE, "").split(" ");
  if (holds(firm.join(" "))) return own;
  while (firm.length && (mine.includes(firm.at(-1)!.toLowerCase()) || /^(of|and|the|at|in|&|-)$/i.test(firm.at(-1)!))) firm.pop();
  return joined(firm.join(" "), own);
}
const joined = (firm: string, own: string) => (/ Terminals?$/.test(firm) ? `${firm} ${own.replace(/ Terminal$/, "")}` : firm ? `${firm} ${own}` : own);

/** A name for the map, where a long one would cover its neighbours: who runs the place, and as much more as fits. The card has it in full. */
export function brief(name: string, most = 44): string {
  if (name.length <= most) return name;
  const [first = "", ...rest] = name.split(/, | - /).filter((part) => !/^(L\.?L\.?C\.?|L\.?P\.?|Inc\.?|Corp\.?)$/.test(part));
  let short = company(first);
  for (const part of rest) {
    if (short.length + part.length + 2 > most) break;
    short += `, ${part}`;
  }
  return short.length <= most ? short : `${short.slice(0, most).replace(/[\s,]+\S*$/, "")}\u2026`;
}

/** Ports whose common name follows no rule, and districts that are not one place. */
const PORTS: Record<string, string> = {
  "New York": "Port of New York and New Jersey",
  "PortMiami": "PortMiami",
  "Panama City Port Authority": "Port of Panama City",
  "San Diego Unified Port": "Port of San Diego",
  "South Jersey Port Corp": "South Jersey Port",
  "Central Louisiana Regional": "Central Louisiana Regional Port",
  ...Object.fromEntries(["Illinois International", "Southwest Regional", "Mid-America", "Southeast Missouri", "Illinois Valley", "Heart of Illinois"].map((n) => [`${n} Port`, `${n} Port`])),
  "Heartland Port Authority": "Heartland Port",
};

/** "Port of Houston" for "Houston Port Authority": the name on every chart. */
export function portName(name: string): string {
  const s = clean(name), known = PORTS[s];
  if (known) return known;
  if (/^(Port |America's |Virgin Islands)/.test(s)) return s.replace(/ (District|Authority)$/, "");
  const place = s.replace(/ (Harbor|Port) District$/, "").replace(/( City| Regional|-Jefferson|-Shelby County)? Port( Authority)?$/, "");
  return /\b(County|Township|Riverport|Island|District)\b/.test(place) ? s : `Port of ${place}`;
}

const thousands = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
export const whole = (value: number) => thousands.format(value);

/** Barrels of tank space: "8.5 million bbl", "267,000 bbl". */
export const barrels = (bbl: number) => (bbl >= 999_500 ? `${(bbl / 1e6).toFixed(bbl >= 9.95e6 ? 1 : 2).replace(/\.?0+$/, "")} million bbl` : `${whole(bbl)} bbl`);

/** Barrels a day from thousands of barrels a day, to three figures, as traders quote them. */
export function perDay(kbd: number): string {
  const step = 10 ** Math.max(0, Math.floor(Math.log10(Math.max(kbd, 1e-3) * 1000)) - 2);
  return `${whole(Math.round((kbd * 1000) / step) * step)} b/d`;
}

/** "November 2026" from an ISO date. */
export const monthOf = (date: string) =>
  new Intl.DateTimeFormat("en-US", { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(date.length === 7 ? `${date}-01` : date));
