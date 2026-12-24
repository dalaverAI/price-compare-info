"""Put the items in finds.json on the front page (best per category) the category pages (all) and the search page (all).

Run after every change to finds.json:  python3 tools/build_finds.py

"deal": true when the item was on offer on the "checked" date, false when it was not.
Optional, shown only when present: "price", "low" (lowest price in EUR), "low_days" (days that covers).
"""
import html, json, re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MONTHS = {"en": "January February March April May June July August September October November December".split(),
          "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()}
CATS = {  # name EN, name DE, "see all" EN, "see all" DE
    "phones": ("Phones", "Smartphones", "See all phones", "Alle Smartphones"),
    "laptops": ("Laptops", "Laptops", "See all laptops", "Alle Laptops"),
    "tablets": ("Tablets", "Tablets", "See all tablets", "Alle Tablets"),
    "consoles": ("Game consoles", "Spielkonsolen", "See all consoles", "Alle Konsolen"),
    "audio": ("Audio", "Audio", "See all audio", "Alle Audio-Funde"),
}
TEXT = {
    "en": dict(front="Best find in each category", lead="One pick per category. Open a category to see everything found so far.",
               h="All finds", top="Top find", on="On offer, checked {d}", old="Offer may have ended, last checked {d}", off="No offer when checked {d}",
               price="Price when checked", low="Best price in {n} days", spotted="Found at {shop}.", link="See today's price", none="No find yet",
               note="Prices change fast. Check the price, seller and condition at the shop before you buy."),
    "de": dict(front="Der beste Fund je Kategorie", lead="Ein Tipp pro Kategorie. Öffnen Sie eine Kategorie, um alle bisherigen Funde zu sehen.",
               h="Alle Funde", top="Top-Fund", on="Im Angebot, geprüft am {d}", old="Angebot evtl. beendet, zuletzt geprüft am {d}", off="Kein Angebot bei Prüfung am {d}",
               price="Preis bei Prüfung", low="Bester Preis in {n} Tagen", spotted="Gefunden bei {shop}.", link="Heutigen Preis ansehen", none="Noch kein Fund",
               note="Preise ändern sich schnell. Prüfen Sie Preis, Verkäufer und Zustand vor dem Kauf im Shop."),
}
# Our own simple drawings, so no shop or brand photos are copied.
ART = {
    "phones": '<rect x="62" y="22" width="76" height="96" rx="8"/><path d="M100 22v96"/><circle cx="119" cy="34" r="2.5"/>',
    "laptops": '<rect x="52" y="30" width="96" height="62" rx="6"/><path d="M36 104h128l-6 10H42z"/>',
    "tablets": '<rect x="45" y="26" width="110" height="88" rx="9"/><path d="M90 106h20"/>',
    "consoles": '<rect x="40" y="42" width="120" height="56" rx="26"/><path d="M68 60v20M58 70h20"/><circle cx="128" cy="63" r="4"/><circle cx="138" cy="76" r="4"/>',
    "audio": '<path d="M58 84V72a42 42 0 0 1 84 0v12"/><rect x="50" y="78" width="18" height="34" rx="8"/><rect x="132" y="78" width="18" height="34" rx="8"/>',
}
START, END = "<!-- finds -->", "<!-- /finds -->"

def day(iso, lang):
    d = date.fromisoformat(iso)
    return f"{d.day}{'.' if lang == 'de' else ''} {MONTHS[lang][d.month - 1]} {d.year}"

def art(cat):
    return f'<svg class="pic" viewBox="0 0 200 140" aria-hidden="true">{ART[cat]}</svg>'

def money(value, lang):
    text = f"{value:,.2f}"
    return text.translate(str.maketrans(",.", ".,")) + " €" if lang == "de" else "€" + text

def status(i, lang):
    t, d = TEXT[lang], day(i["checked"], lang)
    if not i["deal"]:
        return f'<p class="status">{t["off"].format(d=d)}</p>'
    return f'<p class="status on" data-checked="{i["checked"]}" data-old="{t["old"].format(d=d)}">{t["on"].format(d=d)}</p>'

def prices(i, lang):
    t, rows = TEXT[lang], ""
    if "price" in i:
        rows += f'<div><dt>{t["price"]}</dt><dd>{money(i["price"], lang)}</dd></div>'
    if "low" in i:
        rows += f'<div><dt>{t["low"].format(n=i["low_days"])}</dt><dd>{money(i["low"], lang)}</dd></div>'
    return f'<dl class="prices">{rows}</dl>' if rows else ""

def details(i, lang):
    t, shop = TEXT[lang], html.escape(i["shop"])
    name = html.escape(i.get("name_de", i["name"]) if lang == "de" else i["name"])
    return (f'<h3>{name}</h3>{status(i, lang)}{prices(i, lang)}<p>{t["spotted"].format(shop=shop)}</p>'
            f'<p><a href="{html.escape(i["url"])}" rel="nofollow noopener">{t["link"]} →</a></p>')

def results(finds, lang):
    cards = ""
    for i in sorted(finds, key=lambda i: i["checked"], reverse=True):
        c = CATS[i["category"]]
        text = html.escape(" ".join((i["name"], i.get("name_de", ""), c[0], c[1], i["shop"])))
        cards += f'<div class="card find" data-search="{text}">{art(i["category"])}<span class="tag">{c[lang == "de"]}</span>{details(i, lang)}</div>'
    return f'{START}<div class="cards" id="results">{cards}</div><p class="note">{TEXT[lang]["note"]}</p>{END}'

def front(finds, lang):
    t, n, cards = TEXT[lang], lang == "de", ""
    for cat, c in CATS.items():
        best = next((i for i in finds if i["category"] == cat and i.get("best")), None)
        body = details(best, lang) if best else f'<p>{t["none"]}</p>'
        more = f'<a class="more" href="category-{cat}.html">{c[2 + n]}</a>' if best else ""
        cards += f'<div class="card find{"" if best else " empty"}">{art(cat)}<span class="tag">{c[n]}</span>{body}{more}</div>'
    return f'{START}<section><h2>{t["front"]}</h2><p class="lead">{t["lead"]}</p><div class="cards">{cards}</div><p class="note">{t["note"]}</p></section>{END}'

def category(finds, cat, lang):
    t = TEXT[lang]
    items = sorted((i for i in finds if i["category"] == cat), key=lambda i: (bool(i.get("best")), i["checked"]), reverse=True)
    if not items:
        return f'{START}<p class="note">{t["none"]}.</p>{END}'
    cards = "".join(f'<div class="card find">{art(cat)}{"<span class=tag>" + t["top"] + "</span>" if i.get("best") else ""}{details(i, lang)}</div>' for i in items)
    return f'{START}<h2>{t["h"]}</h2><div class="cards">{cards}</div><p class="note">{t["note"]}</p>{END}'

def put(page, block):
    src = page.read_text("utf-8")
    assert src.count(START) == src.count(END) == 1, f"markers missing in {page}"
    page.write_text(re.sub(f"{START}.*?{END}", lambda _: block, src, flags=re.S), "utf-8")

finds = json.loads((ROOT / "finds.json").read_text("utf-8"))
for i in finds:
    assert i["category"] in CATS and i["url"].startswith("https://") and isinstance(i["deal"], bool), i
for cat in CATS:
    n = sum(i["category"] == cat and bool(i.get("best")) for i in finds)
    assert n == 1 or not any(i["category"] == cat for i in finds), f"{cat}: mark exactly one item as best"
for lang, folder in (("en", ROOT), ("de", ROOT / "de")):
    put(folder / "index.html", front(finds, lang))
    put(folder / "search.html", results(finds, lang))
    for cat in CATS:
        put(folder / f"category-{cat}.html", category(finds, cat, lang))
print(len(finds), "finds placed")
