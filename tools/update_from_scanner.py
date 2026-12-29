"""Bring the deal scanner's deals into finds.json.

    python3 tools/update_from_scanner.py SCANNER_FOLDER

New deals come from the scanner's deals.json: everything it found at 30% or more below the usual
price, with its category. Each is read again and added if it still costs that little. Items on the
site are read again too, those not read for longest first, and leave it REMOVE_AFTER days after
their offer ended (items with a photo stay). SCANNER_FOLDER is only read, apart from
website-state.json, which this script keeps there. Reading a product costs one Keepa token, at most
MAX_READS a run. Run tools/build_finds.py afterwards. tools/publish.sh does all of it.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FINDS, SKIP = ROOT / "finds.json", ROOT / "tools" / "skip.txt"
AMAZON, NEW = 0, 1                      # Keepa price types; NEW is the lowest new price from any seller
KEEPA_EPOCH = 21564000                  # minutes
MAX_READS = 60
NEW_DEAL, OFFER = 0.7, 0.85             # a new deal, and an item still on offer, cost at most this much of the usual price
MAX_AGE = timedelta(hours=48)           # of a deal the scanner found, to be added
REMOVE_AFTER = timedelta(days=7)
LISTING_ONLY = "Far below other listings of the same model"     # no earlier price of its own, and often an unknown seller
BY_TYPE = [(r"PHONE$", "phones"), (r"NOTEBOOK", "laptops"), (r"TABLET", "tablets"), (r"CONSOLE", "consoles"),
           (r"HEADPHONE|SPEAKER|SOUND|EARBUD", "audio"), (r"TELEVISION|PROJECTOR", "tv")]
# The scanner's categories. The first three are split by product type.
MIXED = {"Phones and tablets": "phones", "Laptops": "laptops", "TVs, headphones, Dyson and consoles": "home"}
CATEGORIES = {
    "Cameras, watches and PC gear": "cameras", "High-end kids": "kids", "Power tools": "tools",
    "Le Creuset and Smeg": "kitchen", "Smart home": "smarthome", "Networking and storage": "networking", "PC parts": "pcparts",
    "Musical instruments": "music", "Garden": "garden", "Sports and outdoor": "sports", "Luggage": "luggage", "Beauty": "beauty",
    "Perfumes": "perfumes", "Designer": "designer", "Ski equipment": "ski", "Single malt whisky": "whisky", "Fine wine": "wine",
}


def load(path, empty):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else empty


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def key_of(url):
    """'es B0H2WC8CH3' for an Amazon link, None for another shop."""
    found = re.fullmatch(r"https://www\.amazon\.([a-z]{2})/dp/([A-Z0-9]{10})", url)
    return found and f"{found[1]} {found[2]}"


def short(title):
    """The start of a long Amazon title, cut at a natural place."""
    text = re.sub(r"\s+", " ", title).strip()
    text = re.split(r" [-–|] |: | \| ", text)[0] if len(re.split(r" [-–|] |: | \| ", text)[0]) >= 25 else text
    if len(text) > 80:
        text = text[:80].rsplit(",", 1)[0] if "," in text[25:80] else text[:80].rsplit(" ", 1)[0]
    return text.strip(" ,;-–")


def describe(product):
    stats = product["stats"]
    price, usual = stats["current"][NEW], stats["avg90"][NEW]
    # While Amazon is out of stock, another seller's far higher price counts as "new": never call more than
    # Amazon's own usual price the usual price
    shop = (stats.get("avg365") or [-1])[AMAZON]
    if shop > 0 and usual > 0:
        usual = min(usual, shop)
    low = ((stats.get("minInInterval") or [None, None])[NEW] or [0, 0])[1]
    return {
        "title": product.get("title") or "", "type": product.get("type") or "", "family": product.get("parentAsin") or product["asin"],
        "price": price / 100 if price > 0 else None, "usual": usual / 100 if usual > 0 else None,
        "low": min(p for p in (low, price) if p > 0) / 100 if max(low, price) > 0 else None,
        "by_amazon": 0 < price == stats["current"][AMAZON],
        "checked": datetime.fromtimestamp((product["lastUpdate"] + KEEPA_EPOCH) * 60, timezone.utc).isoformat(timespec="minutes"),
    }


def costs(seen, share):
    return bool(seen["price"] and seen["usual"] and seen["price"] <= share * seen["usual"])


def category_of(deal, kind):
    if deal["category"] in MIXED:
        return next((name for pattern, name in BY_TYPE if re.search(pattern, kind)), MIXED[deal["category"]])
    return CATEGORIES.get(deal["category"])


def new_deals(scanner, state, listed, skip):
    """The scanner's recent deals that are not on the site and were not read since they were found."""
    now, new = datetime.now(timezone.utc), {}
    for deal in load(scanner / "deals.json", []):
        key = f"{deal['site']} {deal['asin']}"
        if deal["kind"] == LISTING_ONLY or deal["category"] not in MIXED | CATEGORIES:
            continue
        if key not in listed and deal["asin"] not in skip and now - datetime.fromisoformat(deal["found"]) <= MAX_AGE\
                and state.get(key, {}).get("read", "")[:16] < deal["found"][:16]:
            new[key] = deal
    return new


def read(scanner, state, listed, new):
    """Read the new deals first, then the products on the site, those not read for longest first."""
    sys.path.insert(0, str(scanner))
    sys.dont_write_bytecode = True
    import watch
    from sites import SITES
    chosen = [*new, *sorted((k for k in listed if k.split()[0] in SITES), key=lambda k: state.get(k, {}).get("read", ""))][:MAX_READS]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for code, site in SITES.items():
        asins = [k.split()[1] for k in chosen if k.split()[0] == code]
        if not asins:
            continue
        watch.wait_for_tokens(len(asins))
        for product in watch.ask("product", domain=site.domain, asin=",".join(asins), stats=365, history=0)["products"]:
            if product.get("stats") and product.get("lastUpdate"):
                state[f"{code} {product['asin']}"] = {**describe(product), "read": now}
    return set(chosen)


def figures(seen):
    values = {"deal": costs(seen, OFFER), "checked": seen["checked"][:10]}
    if seen["price"]:
        values["price"] = seen["price"]
        if seen["usual"]:
            values["usual"] = seen["usual"]
    if seen["price"] and not seen["by_amazon"]:
        values["other_seller"] = True
    if seen["low"]:
        values.update(low=seen["low"], low_days=365)
    return values


def update(finds, state):
    changed = 0
    for item in finds:
        seen = state.get(key_of(item["url"]) or "")
        if not seen or seen["checked"][:10] < item["checked"]:
            continue
        before = dict(item)
        if "usual_cap" in item and seen["usual"]:
            seen = {**seen, "usual": min(seen["usual"], item["usual_cap"])}
        for name in ("price", "usual", "other_seller"):
            item.pop(name, None)
        item.update(figures(seen))
        if item["deal"]:
            item.pop("ended", None)
        else:
            item.setdefault("ended", item["checked"])
        changed += item != before
    return changed


def add_new(finds, state, new):
    """Add the new deals that still cost at most 70% of their usual price, one colour of each product and shop."""
    families = {(key.split()[0], state[key]["family"]) for key in (key_of(i["url"]) for i in finds) if key in state}
    added = 0
    for key, deal in new.items():
        seen, code = state.get(key), key.split()[0]
        cap = deal.get("usual")         # the scanner's own, lower usual price, when the average isn't real
        if seen and cap and seen["usual"] and seen["usual"] > 1.2 * cap:
            seen, cap = {**seen, "usual": cap}, {"usual_cap": cap}
        else:
            cap = {}
        category = seen and category_of(deal, seen["type"])
        if not category or not seen["title"] or not costs(seen, NEW_DEAL) or (code, seen["family"]) in families:
            continue
        finds.append({"category": category, "name": short(seen["title"]), "shop": f"Amazon.{code}",
                      "url": f"https://www.amazon.{code}/dp/{deal['asin']}", **cap, **figures(seen)})
        families.add((code, seen["family"]))
        added += 1
    return added


def remove_ended(finds):
    oldest = str((datetime.now(timezone.utc) - REMOVE_AFTER).date())
    gone = [i for i in finds if i.get("ended", "9") < oldest and "photo" not in i]
    for item in gone:
        finds.remove(item)
    return len(gone)


def choose_best(finds):
    """The biggest discount on offer in each category, or the last one checked when nothing is on offer."""
    def rank(item):
        discount = 1 - item["price"] / item["usual"] if item["deal"] and "price" in item and "usual" in item else 0
        return item["deal"], discount, item["checked"]
    for category in {i["category"] for i in finds}:
        group = [i for i in finds if i["category"] == category]
        best = max(group, key=rank)
        for item in group:
            item.pop("best", None)
        best["best"] = True


def main():
    if len(sys.argv) != 2 or not (Path(sys.argv[1]) / "sites.py").exists():
        sys.exit(__doc__)
    scanner = Path(sys.argv[1]).resolve()
    store = scanner / "website-state.json"
    finds, state = load(FINDS, []), load(store, {})
    skip = set(re.findall(r"\b[A-Z0-9]{10}\b", SKIP.read_text(encoding="utf-8"))) if SKIP.exists() else set()
    finds[:] = [i for i in finds if not (key_of(i["url"]) and key_of(i["url"]).split()[1] in skip)]
    listed = {k for k in (key_of(i["url"]) for i in finds) if k}
    new = new_deals(scanner, state, listed, skip)
    chosen = read(scanner, state, listed, new)
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    state = {k: v for k, v in state.items() if k in listed or k in new or v.get("read", "") >= week_ago}
    changed, removed = update(finds, state), remove_ended(finds)
    added = add_new(finds, state, {k: d for k, d in new.items() if k in chosen})
    choose_best(finds)
    save(FINDS, finds)
    save(store, state)
    print(f"{len(chosen)} products read, {changed} items updated, {added} new deals added, {removed} ended ones removed")


if __name__ == "__main__":
    main()
