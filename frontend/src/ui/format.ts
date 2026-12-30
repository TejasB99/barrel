/** Every number on screen is formatted here, so one quantity never has two styles. */

const MINUS = "\u2212";
const NBSP = "\u00a0";
export const NOT_REPORTED = "n/r";
export const NOT_AVAILABLE = "n/a";

/** Small figures get more decimals. The limits allow for rounding, so 9.998 prints as 10.0 and never as 10.00. */
function decimals(value: number, unit: string): number {
  const size = Math.abs(value);
  switch (unit) {
    case "kb/d": return size >= 99.95 ? 0 : 1;
    case "MMbbl": return size >= 9.995 ? 1 : 2;
    case "kb": return 0;
    case "%": case "% of supply": case "days": case "pp": return 1;
    case "events": return Number.isInteger(value) ? 0 : 1;
    case "$/gal": return 4;
    case "$/bbl": case "c/gal": return 2;
    // Pressure limits have one decimal, such as 7.4. A few are written with two, such as 5.99.
    case "psi": return Math.abs(size * 10 - Math.round(size * 10)) > 1e-6 ? 2 : 1;
    default: return size >= 99.95 ? 0 : size >= 9.995 ? 1 : 2;
  }
}

/** The digits of a score out of 100, as in every sentence about it: none. The parts that add up to a score keep theirs. */
export const scoreDigits = (unit: string): number | undefined => (unit === "points" ? 0 : undefined);

const cache = new Map<string, Intl.NumberFormat>();
function plain(value: number, digits: number, least = digits): string {
  const key = `${least}-${digits}`;
  let f = cache.get(key);
  if (!f) cache.set(key, (f = new Intl.NumberFormat("en-US", { minimumFractionDigits: least, maximumFractionDigits: digits })));
  return f.format(value);
}
const signed = (value: number, text: string) => (value < 0 && /[1-9]/.test(text) ? MINUS + text : text);

/**
 * A difference of two published figures carries noise far behind the last digit: 0.6849999999999952 stands for 0.685. Without
 * this, one table would print 0.68 and the next one 0.69.
 */
const clean = (value: number) => Number(value.toPrecision(12));

/** `null` is a value EIA did not report. It is never shown as zero. */
export function num(value: number | null | undefined, unit = "", digits?: number): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return NOT_REPORTED;
  const x = clean(value);
  return signed(x, plain(Math.abs(x), digits ?? decimals(x, unit)));
}

/** A volume or a share of which there was some. One that rounds to nothing reads "<0.1", because "0.0" would say there was none. */
export const some = (value: number | null | undefined, unit = "kb/d"): string => { const text = num(value, unit); return typeof value === "number" && value > 0 && !/[1-9]/.test(text) ? `<${text.replace(/0$/, "1")}` : text; };

/** A change, always with its sign. */
export function delta(value: number | null | undefined, unit = "", digits?: number): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return NOT_REPORTED;
  const text = num(value, unit, digits);
  return text.startsWith(MINUS) || !/[1-9]/.test(text) ? text : `+${text}`;
}

/** A tick on a chart axis: no decimals unless the scale needs them. */
export const tick = (value: number) => signed(value, plain(Math.abs(value), Math.abs(value) < 1 ? 3 : 2, 0));

export const withUnit = (value: number | null | undefined, unit: string, digits?: number) => {
  const text = num(value, unit, digits);
  return text === NOT_REPORTED ? text : unit === "%" ? `${text}%` : unit === "c/gal" ? `${text}${NBSP}¢/gal` : unit ? `${text}${NBSP}${unit}` : text;
};

/** A month at the start of a text, short or in full, with its year or its day after it: "Sep 2026", "November 2026". */
const MONTH_FIRST = /^(Jan(uary)?|Feb(ruary)?|Mar(ch)?|Apr(il)?|May|June?|July?|Aug(ust)?|Sep(tember)?|Oct(ober)?|Nov(ember)?|Dec(ember)?) \d/;
/** A name in the middle of a sentence: "Crude oil" becomes "crude oil". Abbreviations keep their capitals: "ULSD", "Reformulated blendstock (RBOB)". So do months: "November 2026". */
export const inSentence = (name: string) => (/^[A-Z]{2}/.test(name) || MONTH_FIRST.test(name) ? name : name.charAt(0).toLowerCase() + name.slice(1));
/** A phrase at the start of a sentence or a line. */
export const atStart = (phrase: string) => phrase.charAt(0).toUpperCase() + phrase.slice(1);

const PUBLISHERS: Record<string, string> = {
  "U.S. Energy Information Administration": "EIA", "U.S. Department of Energy": "DOE", "U.S. Environmental Protection Agency": "EPA", "National Hurricane Center": "NHC",
  "U.S. Chemical Safety and Hazard Investigation Board": "Chemical Safety Board",
};
/** A publisher by the name that the trade uses, for lines with little room. Put the whole name in a tooltip. */
export const publisher = (name: string) => PUBLISHERS[name] ?? name;

const at = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00Z`);
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** Dates put the day first and name the month, so 7 Sep can never be read as 9 July. */
export const shortDay = (iso: string) => { const d = at(iso); return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}`; };
export const day = (iso: string) => `${shortDay(iso)} ${at(iso).getUTCFullYear()}`;
/** "1 to 14 Jan 2027", or "25 Dec 2026 to 7 Jan 2027". */
export function span(start: string, end: string): string {
  if (start === end) return day(start);
  if (start.slice(0, 7) === end.slice(0, 7)) return `${Number(start.slice(8, 10))} to ${day(end)}`;
  return `${start.slice(0, 4) === end.slice(0, 4) ? shortDay(start) : day(start)} to ${day(end)}`;
}
/** The same without the year, for places that are short of room. */
export const shortSpan = (start: string, end: string) => span(start, end).replace(/ \d{4}(?= to |$)/g, "");
export const shortMonth = (iso: string) => MONTHS[at(iso).getUTCMonth()]!;
export const month = (iso: string) => `${shortMonth(iso)} ${at(iso).getUTCFullYear()}`;
/** A reporting period: "Sep 2026" for monthly data, "18 Dec 2026" for weekly data. */
export const period = (iso: string, freq: string) => (freq === "M" ? month(iso) : freq === "A" ? iso.slice(0, 4) : day(iso));
/** The same period without its year, for column headers under a year. */
export const shortPeriod = (iso: string, freq: string) => (freq === "M" ? shortMonth(iso) : shortDay(iso));

/** A time in a column, without the weekday: "30 Dec, 9:30 AM CST". */
export const shortMoment = (iso: string, zone?: string) => moment(iso, zone).replace(/^\S+ /, "");
/** A release time: "Wed 30 Dec, 9:30 AM CST". It uses the reader's own time zone unless another is given. `year` adds the year. */
export function moment(iso: string, zone?: string, year = false): string {
  const f = new Intl.DateTimeFormat("en-US", { weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short", timeZone: zone });
  const p = Object.fromEntries(f.formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return `${p.weekday} ${p.day} ${p.month}${year ? ` ${p.year}` : ""}, ${p.hour}:${p.minute} ${p.dayPeriod} ${p.timeZoneName}`;
}

/** Time left, to the nearest useful unit: "2 d 4 h", "23 h 12 min", "8 min". */
export function countdown(ms: number): string {
  const minutes = Math.max(0, Math.ceil(ms / 60_000)), h = Math.floor(minutes / 60), d = Math.floor(h / 24);
  return d >= 2 ? `${d} d ${h % 24} h` : h >= 1 ? `${h} h ${minutes % 60} min` : `${minutes} min`;
}

export const ordinal = (n: number) => {
  const r = Math.round(n), tail = r % 100 >= 11 && r % 100 <= 13 ? "th" : (["th", "st", "nd", "rd"][r % 10] ?? "th");
  return `${r}${tail}`;
};
