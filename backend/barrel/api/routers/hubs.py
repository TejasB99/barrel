"""Market hubs for the map: what each place is, and the public price that fits it."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends

from ...analytics import market_hubs as H
from ...core.taxonomy import PRODUCTS, DataClass
from ...store.repo import Repo
from ..deps import ProductId, answer
from ..schemas import Model, Number, Quantity
from .prices import EIA, PriceMissing, _missing, repo_on

router = APIRouter(prefix="/map", tags=["map"])

WHAT = "A hub is a place where barrels change hands. It is neither a region of EIA's statistics nor one site."
NOTE = f"EIA publishes daily spot prices for a few places only. Agencies such as Argus sell the prices of the others, so BARREL has none for them. {WHAT}"
#: The places come from the reference file. Only the prices come from EIA, and the public edition has none.
PUBLIC_SOURCE = "Places from public documents, collected by BARREL"


class HubGap(Model):
    """A price less the one that traders hold it against: the Gulf Coast for products, Brent for WTI."""

    name: str
    difference: Quantity            # DERIVED, in the unit of the spread table


class HubPrice(Model):
    id: str                         # the same id as on the price board
    name: str
    price: Quantity                 # with its day in ``period``
    change: Number                  # on the trading day before, in the same unit
    fit: Literal["hub", "region", "nearest"]        # the price is for this place, for an area that holds it, or for the nearest market that has one
    gap: HubGap | None              # only where the price is for this place
    data_class: DataClass = DataClass.DERIVED  # of the change


class MapHub(Model):
    id: str
    name: str
    kind: Literal["physical_hub", "assessment_location", "storage_hub", "infrastructure"]
    lat: float
    lon: float
    region: str                     # a PADD, or the trade region of a place abroad
    about: str
    price_basis: str | None         # who assesses a price there, and on what terms
    place_note: str | None          # what to know about the point on the map
    source: str
    source_url: str
    prices: list[HubPrice]
    left_out: bool                  # EIA shows a price for this place that the public edition may not pass on: see ``MapHubs.missing``


class MapHubs(Model):
    product: str
    product_name: str
    period: str | None              # day of the newest price
    kinds: dict[str, str]           # what each kind of hub is, in one sentence
    hubs: list[MapHub]              # those with a price of their own first
    missing: PriceMissing | None    # set in the public edition: why it has no spot prices, and where to find them
    source: str
    note: str


@router.get("/hubs", response_model=MapHubs)
def map_hubs(repo: Annotated[Repo, Depends(repo_on)], product: ProductId) -> MapHubs:
    """The places where a product trades, with the public spot price on the chosen day."""
    return _hubs(repo, product)


@answer(64)
def _hubs(repo: Repo, product: str) -> MapHubs:
    found = H.hubs(repo, product)
    days = [p["price"]["period"] for h in found for p in h["prices"]]
    is_public = repo.edition == "public"
    return MapHubs(product=product, product_name=PRODUCTS[product].name, period=max(days, default=None), kinds=H.reference()["types"], hubs=found, missing=_missing() if is_public else None,
                   source=PUBLIC_SOURCE if is_public else EIA, note=WHAT if is_public else NOTE)
