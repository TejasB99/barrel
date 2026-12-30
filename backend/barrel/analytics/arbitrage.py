"""What moving a barrel from one place to another would earn, and how far to trust the answer.

Everything is worked out in $/bbl, for one barrel loaded at the origin:

    margin = (destination price + quality adjustment) × (1 − losses)
             − origin price − freight − tariff − storage − terminal fees − other costs − interest

    interest = origin price × yearly rate × days ÷ 365

``days`` runs from loading to sale: transit plus storage. The Treasury quotes bill yields on a
365-day year. Many dollar loans use 360, so the caller can choose. Freight and fees are taken as
paid on delivery, so they carry no interest. Losses are valued at the sale price.

Two different questions share this arithmetic, and the answer always says which one it is:

* A **spot comparison** sets today's price in one place against today's price in another.
  It is not an executable arbitrage, because the barrel is sold days or weeks later at a
  price nobody knows yet.
* A **forward estimate** uses a price the user enters for the delivery date. It is only as
  good as that price, and executable only if the user can deal at it.

Pipelines must publish their tariffs, so the worksheet offers the ones that BARREL has read
(``filed_tariffs``). The freight of one voyage, a terminal's fees and the free space on a line are
not public, so BARREL never fills those in.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from ..core.calendar import EASTERN
from ..core.taxonomy import DataClass
from ..core.units import convert_price
from ..scenario import logistics as L
from ..store.repo import Repo
from .pricing import PRICES, day
from .signal_features import cached

HIGH_COST = 50.0                                     # $/bbl. No normal freight, tariff or fee comes near this, so it is probably a unit mistake
#: Treasury bill terms in the ``rates`` table: length in days and a name for the screen.
BILLS = {"4W": (28, "4-week"), "13W": (91, "13-week"), "26W": (182, "26-week")}


@dataclass(frozen=True)
class Deal:
    """Prices and costs in $/bbl. ``origin`` and ``destination`` can also be arrays, one value for each day."""

    origin: float | np.ndarray
    destination: float | np.ndarray
    freight: float = 0.0
    tariff: float = 0.0
    storage_per_month: float = 0.0      # for each 30 days
    terminal: float = 0.0
    other: float = 0.0
    quality: float = 0.0                # above zero when the cargo is worth more than the quoted grade
    loss_pct: float = 0.0               # share of the loaded volume that does not arrive
    rate_pct: float = 0.0
    transit_days: float = 0.0
    storage_days: float = 0.0
    day_count: int = 365

    @property
    def days(self) -> float:
        return self.transit_days + self.storage_days

    @property
    def storage(self) -> float:
        return self.storage_per_month * self.storage_days / 30

    @property
    def handling(self) -> float:
        return self.freight + self.tariff + self.storage + self.terminal + self.other

    @property
    def delivered(self) -> float:
        """Barrels sold for each barrel loaded."""
        return 1 - self.loss_pct / 100

    @property
    def interest_factor(self) -> float:
        return self.rate_pct / 100 * self.days / self.day_count

    @property
    def interest(self):
        return self.origin * self.interest_factor

    @property
    def losses(self):
        return (self.destination + self.quality) * self.loss_pct / 100

    @property
    def landed(self):
        """What one barrel has cost by the time it is sold, after the quality adjustment and losses."""
        return self.origin + self.handling + self.interest + self.losses - self.quality

    @property
    def margin(self):
        return self.destination - self.landed

    # -- prices and costs at which the margin is exactly zero ------------------
    @property
    def break_even_destination(self):
        return (self.origin + self.interest + self.handling) / self.delivered - self.quality

    @property
    def break_even_origin(self):
        return ((self.destination + self.quality) * self.delivered - self.handling) / (1 + self.interest_factor)

    @property
    def break_even_freight(self):
        """The highest freight that leaves no loss. Below zero, no freight rate makes the move pay."""
        return self.freight + self.margin


#: Products that are one market with different grades. A barrel of one can stand in for the other at a quality cost.
_FAMILY = {"ULSD": "distillate", "DISTILLATE": "distillate"}


def different_products(origin: str | None, destination: str | None) -> bool:
    """True when two published prices are for products that cannot stand in for each other, such as crude and diesel."""
    if origin not in PRICES or destination not in PRICES:
        return False                    # BARREL does not know what an imported price is for
    a, b = PRICES[origin].product, PRICES[destination].product
    return _FAMILY.get(a, a) != _FAMILY.get(b, b)


def mismatch(origin: str | None, destination: str | None) -> str | None:
    """What is wrong with comparing two published prices, or None if they are the same grade."""
    if origin not in PRICES or destination not in PRICES:
        return None
    a, b = PRICES[origin], PRICES[destination]
    if different_products(origin, destination):
        text = f"{a.short} and {b.short} are different products, and moving a barrel does not turn one into the other. So this margin is not a location arbitrage."
        return text + (" To compare a product with crude, use the crack spreads." if "CRUDE" in (a.product, b.product) else "")
    grade = lambda p: p.key.split(".")[2]
    if grade(a) == grade(b):
        return None
    return f"{a.short} and {b.short} are different grades, so part of the gap is quality. Enter what the difference is worth as a quality adjustment."


def check(d: Deal) -> None:
    """Refuse inputs that cannot be right."""
    if not 0 <= d.loss_pct < 20:
        raise ValueError("Losses must be between 0% and 20% of the volume loaded.")
    if not -5 <= d.rate_pct <= 50:
        raise ValueError("The interest rate must be between -5% and 50% a year.")
    if not (0 <= d.transit_days <= 365 and 0 <= d.storage_days <= 730):
        raise ValueError("Transit must be 0 to 365 days and storage 0 to 730 days.")
    if d.day_count not in (360, 365):
        raise ValueError("Choose a year of 360 or 365 days for interest.")
    for name, label in (("freight", "Freight"), ("tariff", "The tariff"), ("storage_per_month", "Storage"), ("terminal", "The terminal fee")):
        if getattr(d, name) < 0:
            raise ValueError(f"{label} cannot be negative. Put a credit under other costs, with a minus sign.")
    if max(abs(float(x)) for x in (d.origin, d.destination)) > 1000:
        raise ValueError("A price above $1,000 a barrel looks like the wrong unit. $1,000 a barrel is about 2,381 c/gal.")


def worksheet(d: Deal) -> list[dict]:
    """The calculation line by line, in $/bbl. The cost lines add up to the landed cost, and the destination price minus that is the margin."""
    line = lambda id_, label, kind, value: {"id": id_, "label": label, "kind": kind, "value": float(value)}
    return [
        line("origin", "Origin price", "price", d.origin),
        line("freight", "Freight", "cost", d.freight),
        line("tariff", "Pipeline tariff", "cost", d.tariff),
        line("terminal", "Terminal fees", "cost", d.terminal),
        line("storage", "Storage", "cost", d.storage),
        line("interest", "Interest", "cost", d.interest),
        line("losses", "Losses", "cost", d.losses),
        line("other", "Other costs", "cost", d.other),
        line("quality", "Quality adjustment", "cost", -d.quality or 0.0),
        line("landed", "Landed cost", "subtotal", d.landed),
        line("destination", "Destination price", "price", d.destination),
        line("margin", "Margin", "result", d.margin),
    ]


@dataclass(frozen=True)
class BillRate:
    pct: float
    date: pd.Timestamp
    term: str

    @property
    def text(self) -> str:
        return f"US Treasury {self.term} bill, {self.pct:.2f}% a year on {day(self.date)}"


def _bill_rows(repo: Repo) -> pd.DataFrame | None:
    """Every bill yield this view can know. The Treasury publishes a day's rate after 3:30 p.m., so a view of the past stops the day before."""
    try:
        table = repo.table("rates")
    except (FileNotFoundError, KeyError):
        return None
    rows = table[(table["basis"] == "coupon_equivalent") & table["tenor"].isin(BILLS)]
    return rows if repo.as_of is None else rows[rows["date"] < pd.Timestamp(repo.as_of.astimezone(EASTERN).date())]


def bill_rate(repo: Repo, days: float, on: pd.Timestamp | None = None) -> BillRate | None:
    """The Treasury bill yield whose term is closest to ``days``, or None if the dataset has no rates. ``on`` picks the last rate up to that date."""
    rows = cached(repo, ("bill rates",), lambda: _bill_rows(repo))          # the table is a file, so read it once
    if rows is None:
        return None
    if on is not None:
        rows = rows[rows["date"] <= on]
    if rows.empty:
        return None
    last = rows[rows["date"] == rows["date"].max()].set_index("tenor")["pct"]
    tenor = min(last.index, key=lambda x: abs(BILLS[x][0] - days))
    return BillRate(float(last[tenor]), rows["date"].max(), BILLS[tenor][1])


# ---------------------------------------------------------------------------
# Pipeline tariffs on file
# ---------------------------------------------------------------------------
#: The place in ``logistics.json`` where a pipeline meets the market of a published price.
PIPELINE_ENDS = {"US Gulf Coast": ("houston", "beaumont", "baton_rouge"), "New York Harbor": ("linden",), "Cushing, Oklahoma": ("cushing",), "Los Angeles": ("los_angeles",)}


@dataclass(frozen=True)
class FiledTariff:
    """One pipeline trip whose tariff is public. Costs are in $/bbl."""

    route: L.Route
    name: str                           # pipeline and both ends
    fits: bool                          # it joins the markets of the two chosen prices
    loss_charge: float                  # a fixed charge for losses, on top of the tariff
    loss_pct: float | None              # or the share of the barrels that the pipeline keeps for losses

    @property
    def cost(self) -> float:
        """What a typical shipper pays: the tariff and the charge for losses."""
        return self.route.cost.span.mid + self.loss_charge

    @property
    def data_class(self) -> DataClass:
        """The tariff alone is a published figure. With the charge for losses added, no document shows it."""
        return DataClass.DERIVED if self.loss_charge else self.route.cost.data_class

    @property
    def effective(self) -> pd.Timestamp:
        return pd.Timestamp(self.route.cost.as_of)

    @property
    def text(self) -> str:
        extra = f" plus ${self.loss_charge:.2f} for losses" if self.loss_charge else ""
        return f"{self.name}: filed tariff of ${self.route.cost.span.mid:.2f} a barrel{extra}, in force from {day(self.effective)}"


def _ends(price: str | None) -> tuple[str, ...] | None:
    """Where a pipeline can start or end for this price. None when BARREL does not know the place, as for an imported price."""
    return PIPELINE_ENDS.get(PRICES[price].place, ()) if price in PRICES else None


def filed_tariffs(repo: Repo, origin: str | None = None, destination: str | None = None) -> list[FiledTariff]:
    """Pipeline trips with a tariff on file, first the ones that join the two prices. A view of the past leaves out tariffs that came later.

    Only products that a chosen price is for are kept. The reference file also has estimates for ships and rail. They are
    not offered here, because no source publishes what one voyage costs.
    """
    b, view = L.book(), repo.as_of.date() if repo.as_of else None
    kinds = {L.FAMILY.get(PRICES[x].product, PRICES[x].product) for x in (origin, destination) if x in PRICES}
    starts, stops = _ends(origin), _ends(destination)
    found = []
    for r in b.routes.values():
        if r.mode != "pipeline" or r.cost.basis != "tariff" or not kinds <= set(r.products) or not L.published_by(r.cost.as_of, view):
            continue
        loss = r.loss or {}
        found.append(FiledTariff(r, f"{' and '.join(b.system_names(r))}, {b.place_name(r.origin)} to {b.place_name(r.destination)}",
                                 bool(starts and stops and r.origin in starts and r.destination in stops), float(loss.get("usd_per_bbl") or 0.0), loss.get("pct")))
    return sorted(found, key=lambda x: (not x.fits, x.name))


def wrong_place(tariff: FiledTariff, origin: str | None, destination: str | None) -> str | None:
    """A warning when the pipeline starts or ends somewhere else than the two prices."""
    b, r = L.book(), tariff.route
    for what, price, at, ends in (("origin", origin, r.origin, _ends(origin)), ("destination", destination, r.destination, _ends(destination))):
        if ends is not None and at not in ends:
            verb = "starts" if what == "origin" else "ends"
            return f"The pipeline {verb} in {b.place_name(at)}, but the {what} price is for {PRICES[price].place}. Part of the way is missing from the cost."
    return None


#: One small step of a price in each unit, and how to say it.
PRICE_STEP = {"$/bbl": (1.0, "$1 a barrel"), "$/gal": (0.01, "$0.01 a gallon"), "c/gal": (1.0, "1 c/gal")}


def sensitivities(d: Deal, unit: str = "c/gal") -> list[dict]:
    """Change in margin when one input moves and the rest stay put, in $/bbl. Prices move by one round step in ``unit``. Each one is recalculated in full."""
    size, words = PRICE_STEP[unit]
    step = convert_price(size, unit, "$/bbl")
    changes = (                                          # input to change, label, size of the change in the input's own unit
        ("destination", f"Destination price falls by {words}", -step),
        ("origin", f"Origin price rises by {words}", step),
        ("freight", f"Freight rises by {words}", step),
        ("rate_pct", "Interest rate rises by 1 percentage point", 1.0),
        ("transit_days", "Transit takes 5 days longer", 5.0),
        ("loss_pct", "Losses rise by 0.1% of the volume", 0.1),
    )
    return [{"id": name, "label": label, "value": float(replace(d, **{name: getattr(d, name) + by}).margin - d.margin)} for name, label, by in changes]


#: Round steps for the two-way table in each unit: destination price, then freight.
STEPS = {
    "$/bbl": ((-5, -2.5, -1, 0, 1, 2.5, 5), (-2, -1, 0, 1, 2)),
    "$/gal": ((-0.10, -0.05, -0.025, 0, 0.025, 0.05, 0.10), (-0.04, -0.02, 0, 0.02, 0.04)),
    "c/gal": ((-10, -5, -2.5, 0, 2.5, 5, 10), (-4, -2, 0, 2, 4)),
}


def grid(d: Deal, unit: str = "c/gal") -> dict:
    """Margin in $/bbl for a range of destination prices (across) and freight rates (down). Steps are round numbers in ``unit``.

    Freight stops at zero. The steps lost there are added at the top, so a move without freight still shows how much it can bear.
    """
    prices, steps = ([convert_price(s, unit, "$/bbl") for s in steps] for steps in STEPS[unit])
    prices = [float(d.destination + s) for s in prices]
    freights = sorted({round(max(0.0, float(d.freight + s)), 9) for s in steps})
    while len(freights) < len(steps):
        freights.append(freights[-1] + steps[-1] - steps[-2])
    return {"destination": prices, "freight": freights, "margin": [[float(replace(d, destination=p, freight=f).margin) for p in prices] for f in freights]}


# ---------------------------------------------------------------------------
# History as context
# ---------------------------------------------------------------------------
def price_on_sale(s: pd.Series, days: float) -> pd.Series:
    """For each day, the price on the first trading day at least ``days`` later. Missing where that day has not come yet."""
    at = s.index.searchsorted(s.index + pd.Timedelta(days=days))
    known = at < len(s)
    out = np.full(len(s), np.nan)
    out[known] = s.to_numpy()[at[known]]
    return pd.Series(out, index=s.index)


def room_to_fall(d: Deal, spot: float | None = None) -> float | None:
    """How far the destination price can fall before the barrel loses money. None if the deal already loses money.

    The fall starts from ``spot``, the price in the market now. A spot comparison uses that price
    already, so leave ``spot`` out. A forward estimate must pass it, because an unsold barrel moves
    with the market and not with the price someone typed. Below zero, the price has to rise first.
    """
    if d.margin <= 0:
        return None
    return float((d.destination if spot is None else spot) - d.break_even_destination)


def price_risk(destination: pd.Series, days: float, room: float | None, years: int = 5) -> dict | None:
    """How much the destination price moved over ``days`` in the past, and how often it fell by more than ``room``.

    The daily starting points overlap, so this describes the past. It is not a probability forecast.
    """
    if days <= 0 or destination.empty:
        return None
    moves = (price_on_sale(destination, days) - destination).dropna()
    moves = moves[moves.index >= destination.index[-1] - pd.DateOffset(years=years)]
    if len(moves) < 250:
        return None
    q = {f"p{p}": float(np.quantile(moves, p / 100)) for p in (10, 50, 90)}
    return {"days": float(days), "observations": int(len(moves)), "start": f"{moves.index[0]:%Y-%m-%d}", **q,
            "share_wiped_out": None if room is None else float(100 * (moves < -room).mean())}


def compare_history(origin: pd.Series, destination: pd.Series, d: Deal, years: int = 5) -> dict | None:
    """The same costs applied to every day of the last few years.

    ``spot`` uses both prices on the day. ``sold`` uses the price on the day the barrel would
    have been sold. The gap between them is what a spot comparison leaves out.
    """
    common = origin.index.intersection(destination.index)
    if len(common) < 250:
        return None
    a, b = origin.reindex(common), destination.reindex(common)
    recent = common >= common[-1] - pd.DateOffset(years=years)
    spot = pd.Series(replace(d, origin=a.to_numpy(), destination=b.to_numpy()).margin, index=common)[recent]
    sold = pd.Series(replace(d, origin=a.to_numpy(), destination=price_on_sale(destination, d.days).reindex(common).to_numpy()).margin, index=common)[recent].dropna()
    looked_good = spot.reindex(sold.index) > 0
    return {"spot": spot, "days": int(len(spot)), "start": f"{spot.index[0]:%Y-%m-%d}", "share_positive": float(100 * (spot > 0).mean()), "median": float(spot.median()),
            "sold_share_positive": float(100 * (sold > 0).mean()) if len(sold) else None,
            "held_up": float(100 * (sold[looked_good] > 0).mean()) if looked_good.sum() >= 30 else None, "looked_good_days": int(looked_good.sum())}


def outcome(destination: pd.Series, d: Deal, sale_date: pd.Timestamp) -> dict | None:
    """For a past date: the published price on the sale date and the margin at that price."""
    later = destination[destination.index >= sale_date]
    if later.empty or (later.index[0] - sale_date).days > 7:
        return None
    price = float(later.iloc[0])
    return {"date": f"{later.index[0]:%Y-%m-%d}", "price": price, "margin": float(replace(d, destination=price).margin)}


def statement(forward: bool, d: Deal, loading: pd.Timestamp, latest: bool) -> str:
    """What the margin does and does not mean. Shown above the result."""
    sale = loading + pd.Timedelta(days=round(d.days))
    when = f"around {day(sale)}" if d.days else "the same day"
    if forward:
        return f"This uses the sale price you entered. The margin is real only if you can sell, or hedge, at that price {when}."
    if not d.days:
        return (f"This compares spot prices on {day(loading)}. You have not entered transit days, so it assumes the barrel arrives at once. "
                "It is not an arbitrage you can execute.")
    unknown = "at a price nobody knows yet" if latest else "at a price nobody knew then"
    return (f"This compares spot prices on {day(loading)}. It is not an arbitrage you can execute: a barrel loaded that day is sold {when}, {unknown}. "
            "Enter a forward price for the sale date to test a deal.")


LIMITATIONS = [
    "The prices are for the grades EIA publishes. If your cargo is a different grade, enter the difference in value as a quality adjustment.",
    "You can use a pipeline tariff that is on file. The freight of one voyage, terminal fees and free space on a pipeline are not public. "
    "You enter those costs, and anything you leave out counts as zero.",
    "Interest is charged on the origin price only. Freight and fees are taken as paid on delivery.",
    "A Treasury bill rate is close to the lowest cost of money. Add the margin your lender charges.",
    "The result leaves out hedging costs, demurrage, minimum batch sizes and taxes.",
    "If you hedge the outright price with futures, the change in the destination's price against futures is still a risk. "
    "BARREL cannot measure it, because EIA stopped publishing futures prices in April 2024.",
    "If you import gasoline or diesel, you may owe renewable fuel credits (RINs). Enter that cost under other costs.",
]
