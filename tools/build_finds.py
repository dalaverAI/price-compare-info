"""Put the items in finds.json on the front page (best per category) the category pages (all) and the search page (all).

Run after every change to finds.json:  python3 tools/build_finds.py

"deal": true when the item was on offer on the "checked" date, false when it was not.
Optional, shown only when present:
  "other_seller": true when it is sold on Amazon by another seller
  "price" (EUR on the "checked" date), "usual" (usual price, for the discount), "low" and "low_days" (best price in that many days)
  "photo": a file in assets/finds with its author, license and source. Only use photos whose licence allows it.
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
    "tv": ("TVs and monitors", "TVs und Monitore", "See all TVs and monitors", "Alle TVs und Monitore"),
    "home": ("Home", "Haushalt", "See all home finds", "Alle Haushalts-Funde"),
    "cameras": ("Cameras, watches and PCs", "Kameras, Uhren und PCs", "See all cameras, watches and PCs", "Alle Funde: Kameras, Uhren und PCs"),
    "kids": ("Kids", "Kinder", "See all kids", "Alle Funde: Kinder"),
    "tools": ("Power tools", "Elektrowerkzeuge", "See all power tools", "Alle Funde: Elektrowerkzeuge"),
    "kitchen": ("Le Creuset and Smeg", "Le Creuset und Smeg", "See all Le Creuset and Smeg", "Alle Funde: Le Creuset und Smeg"),
    "smarthome": ("Smart home", "Smart Home", "See all smart home", "Alle Funde: Smart Home"),
    "networking": ("Networking and storage", "Netzwerk und Speicher", "See all networking and storage", "Alle Funde: Netzwerk und Speicher"),
    "pcparts": ("PC parts", "PC-Komponenten", "See all PC parts", "Alle Funde: PC-Komponenten"),
    "music": ("Musical instruments", "Musikinstrumente", "See all musical instruments", "Alle Funde: Musikinstrumente"),
    "garden": ("Garden", "Garten", "See all garden", "Alle Funde: Garten"),
    "sports": ("Sports and outdoor", "Sport und Outdoor", "See all sports and outdoor", "Alle Funde: Sport und Outdoor"),
    "luggage": ("Luggage", "Reisegepäck", "See all luggage", "Alle Funde: Reisegepäck"),
    "beauty": ("Beauty", "Beauty", "See all beauty", "Alle Funde: Beauty"),
    "perfumes": ("Perfumes", "Parfum", "See all perfumes", "Alle Parfums"),
    "designer": ("Designer", "Designer", "See all designer finds", "Alle Designer-Funde"),
    "ski": ("Ski equipment", "Skiausrüstung", "See all ski equipment", "Alle Skiausrüstungs-Funde"),
    "whisky": ("Single malt whisky", "Single-Malt-Whisky", "See all single malts", "Alle Single Malts"),
    "wine": ("Fine wine", "Feine Weine", "See all fine wine", "Alle feinen Weine"),
}
TEXT = {
    "en": dict(front="Best find in each category", lead="One pick per category. Open a category to see everything found so far.",
               h="All finds", top="Top find", on="On offer, checked {d}", old="Offer may have ended, last checked {d}", off="No offer when checked {d}",
               usual="Usual price", low="Best price in {n} days", year="Best price in a year", seen="Price at {shop} on {d}. It may have changed.",
               photo="Photo", cut="background removed", empty="No offers right now:", spotted="Found at {shop}.", link="See today's price", none="No find yet",
               other="Not sold by {shop} itself, see the seller at the shop.",
               note="Prices change fast. Check the price, seller and condition at the shop before you buy."),
    "de": dict(front="Der beste Fund je Kategorie", lead="Ein Tipp pro Kategorie. Öffnen Sie eine Kategorie, um alle bisherigen Funde zu sehen.",
               h="Alle Funde", top="Top-Fund", on="Im Angebot, geprüft am {d}", old="Angebot evtl. beendet, zuletzt geprüft am {d}", off="Kein Angebot bei Prüfung am {d}",
               usual="Üblicher Preis", low="Bester Preis in {n} Tagen", year="Bester Preis in einem Jahr", seen="Preis bei {shop} am {d}. Er kann sich geändert haben.",
               photo="Foto", cut="freigestellt", empty="Zurzeit keine Angebote:", spotted="Gefunden bei {shop}.", link="Heutigen Preis ansehen", none="Noch kein Fund",
               other="Nicht von {shop} selbst verkauft, siehe Händler im Shop.",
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
ART["tv"] = '<rect x="35" y="26" width="130" height="76" rx="5"/><path d="M75 116h50M100 102v14"/>'
ART["home"] = '<circle cx="100" cy="70" r="46"/><circle cx="100" cy="58" r="13"/><path d="M62 92h76"/>'
ART.update({
    "cameras": '<rect x="48" y="42" width="104" height="66" rx="9"/><path d="M78 42l8-14h28l8 14"/><circle cx="100" cy="75" r="20"/>',
    "kids": '<rect x="58" y="72" width="38" height="38" rx="4"/><rect x="104" y="72" width="38" height="38" rx="4"/><rect x="81" y="28" width="38" height="38" rx="4"/>',
    "tools": '<path d="M52 40h72v28H98l-6 44H68l6-44H52z"/><path d="M124 48h14v12h-14M138 54h26"/>',
    "kitchen": '<path d="M52 66h96v34a14 14 0 0 1-14 14H66a14 14 0 0 1-14-14z"/><path d="M46 66h108M58 66c4-20 22-26 42-26s38 6 42 26M52 80H38M148 80h14"/><circle cx="100" cy="33" r="7"/>',
    "smarthome": '<path d="M44 70l56-44 56 44"/><path d="M58 62v52h84V62"/><path d="M82 88a26 26 0 0 1 36 0M91 98a13 13 0 0 1 18 0"/>',
    "networking": '<rect x="46" y="74" width="108" height="34" rx="7"/><path d="M66 74V34M134 74V34"/><circle cx="66" cy="91" r="3"/><circle cx="80" cy="91" r="3"/>',
    "pcparts": '<rect x="66" y="36" width="68" height="68" rx="5"/><rect x="84" y="54" width="32" height="32" rx="3"/><path d="M80 36V22M100 36V22M120 36V22M80 118v-14M100 118v-14M120 118v-14M66 50H52M66 70H52M66 90H52M148 50h-14M148 70h-14M148 90h-14"/>',
    "music": '<path d="M82 100V34l54-10v64"/><ellipse cx="70" cy="101" rx="13" ry="10"/><ellipse cx="124" cy="89" rx="13" ry="10"/>',
    "garden": '<path d="M100 116V62"/><path d="M100 72c-34 0-42-20-42-36 28 0 42 12 42 36zM100 62c0-24 12-36 40-38 0 20-8 38-40 38z"/>',
    "sports": '<path d="M74 70h52"/><rect x="58" y="44" width="16" height="52" rx="5"/><rect x="126" y="44" width="16" height="52" rx="5"/><path d="M46 58v24M154 58v24"/>',
    "luggage": '<rect x="64" y="40" width="72" height="74" rx="8"/><path d="M84 40V22h32v18M84 54v46M100 54v46M116 54v46"/>',
    "beauty": '<rect x="78" y="60" width="44" height="56" rx="7"/><rect x="88" y="42" width="24" height="18"/><path d="M94 42V26h22"/>',
    "perfumes": '<rect x="66" y="56" width="68" height="60" rx="8"/><rect x="88" y="38" width="24" height="18"/><rect x="84" y="22" width="32" height="16" rx="3"/><path d="M80 84h40"/>',
    "designer": '<path d="M54 56h92l10 58H44z"/><path d="M76 56V44a24 24 0 0 1 48 0v12"/>',
    "ski": '<path d="M62 22l66 92M138 22l-66 92"/><path d="M128 114c6 4 12 2 14-4M72 114c-6 4-12 2-14-4"/><circle cx="62" cy="22" r="3"/><circle cx="138" cy="22" r="3"/>',
    "whisky": '<path d="M62 42h76l-8 70H70z"/><path d="M66 76h68"/><rect x="82" y="84" width="16" height="16" rx="2"/><rect x="103" y="82" width="16" height="16" rx="2"/>',
    "wine": '<path d="M76 22h48c4 34-4 52-24 52s-28-18-24-52z"/><path d="M75 44h50"/><path d="M100 74v40M80 116h40"/>',
})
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

def picture(i, lang):
    """Photo, or our own drawing when there is none."""
    if "photo" not in i:
        return f'<div class="shot">{art(i["category"])}</div>'
    ph, up = i["photo"], "../" if lang == "de" else ""
    assert (ROOT / "assets/finds" / ph["file"]).exists(), ph["file"]
    name = html.escape(i.get("name_de", i["name"]) if lang == "de" else i["name"])
    return (f'<div class="shot"><img src="{up}assets/finds/{ph["file"]}" width="{ph["size"][0]}" height="{ph["size"][1]}" alt="{name}"></div>')

def credit(i, lang):
    if "photo" not in i:
        return ""
    t, ph = TEXT[lang], i["photo"]
    note = ph.get("note_de" if lang == "de" else "note", "")
    return (f'<p class="credit">{html.escape(note)} {t["photo"]}: <a href="{html.escape(ph["source"])}">{html.escape(ph["author"])}</a>, '
            f'<a href="{ph["license_url"]}">{ph["license"]}</a>, {t["cut"]}.</p>')

def prices(i, lang):
    if "price" not in i:
        return ""
    t = TEXT[lang]
    off = round((1 - i["price"] / i["usual"]) * 100) if i["deal"] and "usual" in i else 0
    badge = f'<span class="off">−{off}%</span>' if off > 0 else ""
    was = f'<span class="was">{t["usual"]} <s>{money(i["usual"], lang)}</s></span>' if off > 0 else ""
    low = ""
    if "low" in i:
        label = t["year"] if i["low_days"] == 365 else t["low"].format(n=i["low_days"])
        low = f'<p class="low">{label}: <strong>{money(i["low"], lang)}</strong></p>'
    return f'<p class="price"><strong>{money(i["price"], lang)}</strong>{badge}{was}</p>{low}'

def details(i, lang):
    t, shop = TEXT[lang], html.escape(i["shop"])
    name = html.escape(i.get("name_de", i["name"]) if lang == "de" else i["name"])
    seen = t["seen"].format(shop=shop, d=day(i["checked"], lang)) if "price" in i else t["spotted"].format(shop=shop)
    return (f'<h3>{name}</h3>{prices(i, lang)}{status(i, lang)}'
            f'<a class="go" href="{html.escape(i["url"])}" rel="nofollow noopener">{t["link"]} →</a><p class="seen">{seen}{" " + t["other"].format(shop=shop) if i.get("other_seller") else ""}</p>')

def results(finds, lang):
    cards = ""
    for i in sorted(finds, key=lambda i: i["checked"], reverse=True):
        c = CATS[i["category"]]
        text = html.escape(" ".join((i["name"], i.get("name_de", ""), c[0], c[1], i["shop"])))
        cards += f'<div class="card find" data-search="{text}">{picture(i, lang)}<span class="tag">{c[lang == "de"]}</span>{details(i, lang)}{credit(i, lang)}</div>'
    return f'{START}<div class="cards" id="results">{cards}</div><p class="note">{TEXT[lang]["note"]}</p>{END}'

def front(finds, lang):
    t, n, cards, empty = TEXT[lang], lang == "de", "", []
    for cat, c in CATS.items():
        best = next((i for i in finds if i["category"] == cat and i.get("best") and i["deal"]), None)
        if best:
            cards += (f'<div class="card find">{picture(best, lang)}<span class="tag">{c[n]}</span>{details(best, lang)}'
                      f'<a class="more" href="category-{cat}.html">{c[2 + n]}</a>{credit(best, lang)}</div>')
        else:
            empty.append(f'<a href="category-{cat}.html">{c[n]}</a>')
    rest = f'<p class="empty-cats">{t["empty"]} {", ".join(empty)}</p>' if empty else ""
    return f'{START}<section><h2>{t["front"]}</h2><p class="lead">{t["lead"]}</p><div class="cards">{cards}</div>{rest}<p class="note">{t["note"]}</p></section>{END}'

def category(finds, cat, lang):
    t = TEXT[lang]
    items = sorted((i for i in finds if i["category"] == cat), key=lambda i: (bool(i.get("best")), i["checked"]), reverse=True)
    if not items:
        return f'{START}<p class="note">{t["none"]}.</p>{END}'
    cards = "".join(f'<div class="card find">{picture(i, lang)}{"<span class=tag>" + t["top"] + "</span>" if i.get("best") else ""}{details(i, lang)}{credit(i, lang)}</div>' for i in items)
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
