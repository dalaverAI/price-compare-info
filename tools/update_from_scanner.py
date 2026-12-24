"""Bring the deal scanner's finds into finds.json.

    python3 tools/update_from_scanner.py SCANNER_FOLDER          read prices again, update the items on the site
    python3 tools/update_from_scanner.py SCANNER_FOLDER --new    also add good new finds (no prices are read)

SCANNER_FOLDER is the scanner's keepa-trial folder. It is only read, apart from website-state.json,
which this script keeps there. Reading a product costs one Keepa token, at most MAX_READS a run.
Run tools/build_finds.py afterwards. tools/publish.sh does all of it.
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
OFFER = 0.85                            # an offer costs at most this much of its usual price
NEAR_LOW = 1.05                         # new items must also be this close to their lowest price in a year
MIN_PRICE, MAX_NEW, MAX_AGE_HOURS = 50, 15, 24
CATEGORIES = {
    "CELLULAR_PHONE": "phones", "NOTEBOOK_COMPUTER": "laptops", "TABLET_COMPUTER": "tablets", "VIDEO_GAME_CONSOLE": "consoles",
    "HEADPHONES": "audio", "SPEAKERS": "audio", "TELEVISION": "tv", "MONITOR": "tv", "VIDEO_PROJECTOR": "tv",
    "VACUUM_CLEANER": "home", "ROBOTIC_VACUUM_CLEANER": "home", "AIR_PURIFIER": "home", "HAIR_DRYER": "home", "HAIR_IRON": "home",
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


def reported(site):
    """Products the scanner has sent to Telegram for this site."""
    asins = {a for a, s in load(site.seen, {}).items() if s.get("sent")}
    return asins | {a for a, i in load(site.watchlist, {"items": {}})["items"].items() if i.get("reported")}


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
    low = ((stats.get("minInInterval") or [None, None])[NEW] or [0, 0])[1]
    return {
        "title": product.get("title") or "", "type": product.get("type") or "", "family": product.get("parentAsin") or product["asin"],
        "price": price / 100 if price > 0 else None, "usual": usual / 100 if usual > 0 else None,
        "low": min(p for p in (low, price) if p > 0) / 100 if max(low, price) > 0 else None,
        "by_amazon": 0 < price == stats["current"][AMAZON],
        "checked": datetime.fromtimestamp((product["lastUpdate"] + KEEPA_EPOCH) * 60, timezone.utc).isoformat(timespec="minutes"),
    }


def is_offer(seen):
    return bool(seen["price"] and seen["usual"] and seen["by_amazon"] and seen["price"] <= OFFER * seen["usual"])


def read(scanner, state, listed):
    """Read the products on the site first, then the scanner's other finds, those not read for longest first."""
    sys.path.insert(0, str(scanner))
    sys.dont_write_bytecode = True
    import watch
    from sites import SITES
    wanted = {f"{code} {asin}" for code, site in SITES.items() for asin in reported(site)} | listed
    for key in [k for k in state if k not in wanted]:
        del state[key]
    chosen = sorted((k for k in wanted if k.split()[0] in SITES),
                    key=lambda k: (k not in listed, state.get(k, {}).get("read", "")))[:MAX_READS]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for code, site in SITES.items():
        asins = [k.split()[1] for k in chosen if k.split()[0] == code]
        if not asins:
            continue
        watch.wait_for_tokens(len(asins))
        for product in watch.ask("product", domain=site.domain, asin=",".join(asins), stats=365, history=0)["products"]:
            if product.get("stats") and product.get("lastUpdate"):
                state[f"{code} {product['asin']}"] = {**describe(product), "read": now}
    return len(chosen)


def figures(seen):
    values = {"deal": is_offer(seen), "checked": seen["checked"][:10]}
    if seen["price"]:
        values["price"] = seen["price"]
        if seen["usual"]:
            values["usual"] = seen["usual"]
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
        for name in ("price", "usual"):
            item.pop(name, None)
        item.update(figures(seen))
        changed += item != before
    return changed


def add_new(finds, state, skip, earlier):
    have = {key_of(i["url"]).split()[1] for i in finds if key_of(i["url"])}
    families = {state[k]["family"] for k in state if k.split()[1] in have}
    oldest = (datetime.now(timezone.utc) - timedelta(hours=MAX_AGE_HOURS)).isoformat(timespec="minutes")
    good = [(s["price"] / s["usual"], k, s) for k, s in state.items()
            if s["type"] in CATEGORIES and s["title"] and is_offer(s) and s["price"] >= MIN_PRICE
            and s["price"] <= NEAR_LOW * s["low"] and s["checked"] >= oldest]
    added = 0
    for _, key, seen in sorted(good, key=lambda g: g[:2]):
        code, asin = key.split()
        url = f"https://www.amazon.{code}/dp/{asin}"
        if asin in have or seen["family"] in families or asin in skip or added >= MAX_NEW:
            continue
        old = earlier.get(url, {})      # a name or photo already improved in the waiting change is kept
        extra = {n: old[n] for n in ("name_de", "photo") if n in old}
        finds.append({"category": old.get("category", CATEGORIES[seen["type"]]), "name": old.get("name") or short(seen["title"]), **extra,
                      "shop": f"Amazon.{code}", "url": url, **figures(seen)})
        have.add(asin)
        families.add(seen["family"])
        added += 1
    return added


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
    arguments = [a for a in sys.argv[1:] if a != "--new"]
    if not arguments or not (Path(arguments[0]) / "sites.py").exists():
        sys.exit(__doc__)
    scanner = Path(arguments[0]).resolve()
    store = scanner / "website-state.json"
    finds, state = load(FINDS, []), load(store, {})
    if "--new" in sys.argv:
        skip = set(re.findall(r"\b[A-Z0-9]{10}\b", SKIP.read_text(encoding="utf-8"))) if SKIP.exists() else set()
        waiting = os.environ.get("WAITING_FINDS")
        earlier = {i["url"]: i for i in load(Path(waiting), [])} if waiting else {}
        print(f"{add_new(finds, state, skip, earlier)} new finds added")
    else:
        count = read(scanner, state, {k for k in (key_of(i["url"]) for i in finds) if k})
        save(store, state)
        print(f"{count} products read, {update(finds, state)} items on the site updated")
    choose_best(finds)
    save(FINDS, finds)


if __name__ == "__main__":
    main()
