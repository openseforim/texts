"""The texts behind the reference popups, as small files of our own (issue 44 of openseforim/openseforim.github.io).

  py -3.13 -I scripts/build_texts.py            (about a minute)

1. Reads the built pages of every reader beside this folder's workspace (judaica/*/docs/*.html) and collects the passages that they cite:
   links to sefaria.org, and the references inside span.ref that assets/os-verses.js turns into buttons (its own tables are read).
2. Finds each passage in Sefaria's version files (sefaria-versions/, a copy of gs://sefaria-export/json, one file for each version, each with
   its licence). Only a version with an open licence is used (LICENCES); the one with the highest priority at Sefaria comes first, as in the API.
   The works that Sefaria does not have come from the Dicta library (sources/dicta/, made by scripts/dicta_sections.py): the links that oskit.dicta_refs
   puts in the pages (a.ref with data-ref).
3. Writes docs/<book>/<section>.json with the cited passages of that chapter or leaf, docs/index.html with the versions and their licences,
   and docs/missing.txt: what is not here; the popup asks Sefaria's API for it.

A file: {"b": title, "v": [[version title, licence], ...], "r": {"2a:5": [Hebrew version, Hebrew, English version, English, Hebrew reference]}}.
"""
import collections
import html
import json
import re
import shutil
import sys
import urllib.parse
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JUDAICA = Path("C:/Users/ezrab/Ezra Brandt/Claude/judaica")
VERSIONS = Path("D:/Claude/judaica/sefaria-versions")
JS = JUDAICA / "openseforim-site/assets/os-verses.js"
OUT = ROOT / "docs"
LICENCES = {"Public Domain": "public domain", "PD": "public domain", "CC0": "CC0", "CC-BY": "CC BY", "CC-BY-SA": "CC BY-SA", "CC-BY-NC": "CC BY-NC"}
HE_BIBLE, EN_BIBLE = "Miqra according to the Masorah", ["The Koren Jerusalem Bible", "The Holy Scriptures: A New Translation (JPS 1917)"]
DICTA = {d["title"]: d for d in (json.loads(f.read_text("utf-8")) for f in sorted((ROOT / "sources/dicta").glob("*.json")))}
OTHER_LANGUAGE = re.compile(r"\[[a-zA-Z]{2,3}\]")


# ---- 1. the references ----

def tables() -> tuple[dict, dict, dict]:
    js = JS.read_text("utf-8")

    def table(name: str) -> dict:
        body = re.search(rf"var {name} = \{{(.*?)\n  \}};", js, re.S).group(1)
        return dict(re.findall(r'"([^"]+)": "([^"]+)"', re.sub(r"//.*", "", body)))
    books = table("BOOKS")
    return books | {v: v for v in books.values()}, table("TRACT"), table("MIDRASH")


BOOKS, TRACT, MIDRASH = tables()
BIBLE = set(BOOKS.values())
VERSES = {b: [int(x) for x in v.split()] for b, v in re.findall(r'"([^"]+)": "([\d ]+)"', JS.read_text("utf-8").split("var VERSES = {")[1].split("};")[0])}


def place(book: str, ch: str, v: str, end: str, before: str) -> str | None:
    """The same as verseRef() in os-verses.js."""
    n = VERSES[book]
    if book == "Ezra" and re.search(r"(?:\d|I|V)\s*$", before):
        return None
    if not 0 < int(ch) <= len(n):
        return f"Yalkut Shimoni on Nach {ch}" if "Yalkut" in before and not v and list(VERSES).index(book) > 4 else None
    if v and not 0 < int(v) <= n[int(ch) - 1]:
        return None
    end = min(int(end), n[int(ch) - 1]) if end else 0
    return f"{book} {ch}" + (f":{v}" + (f"-{end}" if end > int(v) else "") if v else "")


def one_of(d: dict) -> str:
    return "|".join(re.escape(k) for k in sorted(d, key=len, reverse=True))


FIND = re.compile(rf"((?:Rashi|Ibn Ezra|Ramban|Radak) on )?\b({one_of(BOOKS)}) (\d+)(?::(\d+)(?:[–-](\d+))?)?(?![\w:])"
                  r"|\b([bmyt])\. ([A-ZḤ][\w'ḥḤ.]*(?: [A-Z][\w'.]*)?) (\d+[ab]?(?::\d+)?(?:[–-]\d+[ab]?|[–-][ab])?)(?![\w:])"
                  rf"|\b({one_of(MIDRASH)}) (\d+(?::\d+)?)(?![\w:])")


def refs_in_text(t: str):
    """The same as sefariaRef() in os-verses.js."""
    for m in FIND.finditer(t):
        if m[2]:
            one = m[2] == "Obad" and not m[4]
            before = t[:m.start()]
            r = place(BOOKS[m[2]], "1", m[3], "", before) if one else place(BOOKS[m[2]], m[3], m[4], m[5], before)
            if r:
                yield r if r.startswith("Yalkut") else (m[1] or "") + r
        elif m[6] and m[7] != "Yoḥai":
            t_, loc = TRACT.get(m[7], m[7]), m[8].replace("–", "-")
            loc = re.sub(r"^(\d+)([ab])-([ab])$", r"\1\2-\1\3", loc)
            pre = "" if t_ == "Pirkei Avot" else {"b": "", "m": "Mishnah ", "y": "Jerusalem Talmud ", "t": "Tosefta "}[m[6]]
            yield pre + t_ + " " + loc
        elif m[9]:
            yield MIDRASH[m[9]] + " " + m[10]


def norm(ref: str) -> str:
    """One spelling for each address, the same as key() in os-verses.js: "Shabbat.2a.5" and "Shabbat 2a:5" are "Shabbat 2a:5"."""
    ref = ref.replace("_", " ").replace("–", "-").strip()
    m = re.match(r"^(.*?)[ .](\d+[ab]?(?:[.:]\d+[ab]?)*(?:-\d+[ab]?(?:[.:]\d+[ab]?)*)?)$", ref)
    return m[1].strip() + " " + m[2].replace(".", ":") if m else ref


def collect() -> dict[str, set]:
    refs = collections.defaultdict(set)
    for d in sorted(JUDAICA.iterdir()):
        if d.name.startswith("openseforim") or not (d / "docs").is_dir():
            continue
        for f in (d / "docs").glob("*.html"):
            t = f.read_text("utf-8", "ignore").replace("&#x27;", "'")
            for m in re.findall(r'href="https://www\.sefaria\.org/([^"?#]+)', t):
                refs[norm(urllib.parse.unquote(html.unescape(m)))].add(d.name)
            for m in re.findall(r'<a class="ref" href="https://library\.dicta\.org\.il/[^"]*" data-ref="([^"]+)"', t):
                refs[html.unescape(m)].add(d.name)
            for m in re.findall(r'<span class="ref"[^>]*>(.*?)</span>', t, re.S):
                if "<a" not in m and "<button" not in m:
                    for r in refs_in_text(html.unescape(re.sub(r"<[^>]+>", "", m))):
                        refs[norm(r)].add(d.name)
    return {r: v for r, v in refs.items() if "$" not in r}


def no_such_verse(ref: str) -> bool:
    """A link that the readers' data has as printed; os-verses.js shows it without a link."""
    m = re.fullmatch(r"(.+?) (\d+)(?::(\d+))?(?:-(\d+))?", ref)
    return bool(m and m[1] in VERSES and not place(m[1], m[2], m[3] or "", m[4] or "", ""))


# ---- 2. the texts ----

def flat(t) -> str:
    return " ".join(x for x in map(flat, t) if x) if isinstance(t, list) else (t or "").strip() if isinstance(t, str) else ""


class Lean(HTMLParser):
    """The text without what the popup leaves out: footnotes and their marks, and all tags but bold, italic and line breaks."""
    KEEP = {"b": "b", "strong": "b", "i": "i", "em": "i"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.open = [], []

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "p", "div"):
            self.out.append(" ")
        if tag in ("br", "img", "hr"):
            return
        c = dict(attrs).get("class") or ""
        off = tag == "sup" or "footnote" in c or any(x[1] is None for x in self.open)
        self.open.append((tag, None if off else self.KEEP.get(tag, "")))
        if self.open[-1][1]:
            self.out.append(f"<{self.open[-1][1]}>")

    def handle_endtag(self, tag):
        if any(t == tag for t, _ in self.open):
            while self.open:
                t, k = self.open.pop()
                if k:
                    self.out.append(f"</{k}>")
                if t == tag:
                    break

    def handle_data(self, d):
        if not any(k is None for _, k in self.open):
            self.out.append(html.escape(d, quote=False))


def lean(t: str) -> str:
    if "<" not in t and "&" not in t:
        return re.sub(r"\s+", " ", t).strip()
    p = Lean()
    p.feed(t)
    p.close()
    while p.open:
        p.handle_endtag(p.open[-1][0])
    return re.sub(r"\s+", " ", re.sub(r"<([bi])>(\s*)</\1>", r"\2", "".join(p.out))).strip()


def index_of(part: str) -> int:
    """"5" -> 4; a leaf "2a" -> 2, "2b" -> 3 (the lists of Sefaria begin with 1a)."""
    m = re.fullmatch(r"(\d+)([ab]?)", part)
    return (int(m[1]) - 1) * 2 + (m[2] == "b") if m[2] else int(m[1]) - 1


def get(t, parts: list[str]):
    for p in parts:
        i = index_of(p)
        if not isinstance(t, list) or i < 0 or i >= len(t):
            return None
        t = t[i]
    return t


def passage(t, address: str) -> str:
    a, _, b = address.partition("-")
    first = a.split(":")
    if not b:
        return flat(get(t, first))
    last = b.split(":")
    last = first[:len(first) - len(last)] + last                     # "2:5-7" ends at 2:7
    if len(last) != len(first):
        return ""
    k = next((i for i, (x, y) in enumerate(zip(first, last)) if x != y), len(first) - 1)
    out = []
    for i in range(index_of(first[k]), index_of(last[k]) + 1):       # the units between, whole; the first and the last one cut
        whole = get(t, first[:k])
        if not isinstance(whole, list) or i >= len(whole):
            break
        x = whole[i]
        if k + 1 < len(first) and isinstance(x, list):
            lo = index_of(first[k + 1]) if i == index_of(first[k]) else 0
            hi = index_of(last[k + 1]) + 1 if i == index_of(last[k]) else len(x)
            x = x[lo:hi]
        out.append(flat(x))
    return " ".join(x for x in out if x)


class Book:
    def __init__(self, files: list[Path]):
        self.versions = []
        self.he = ""
        for f in files:
            d = json.loads(f.read_text("utf-8"))
            self.he = self.he or d.get("heTitle") or (d.get("schema") or {}).get("heTitle", "")
            self.schema = d.get("schema") or getattr(self, "schema", None)
            if d.get("license") in LICENCES and not OTHER_LANGUAGE.search(d["versionTitle"]) and d.get("actualLanguage", d["language"]) == d["language"]:
                self.versions.append(d)
        self.versions.sort(key=lambda d: -(d.get("priority") or 0))

    def find(self, lang: str, node: list[str], address: str, bible: bool):
        vs = [v for v in self.versions if v["language"] == lang]
        if bible:
            want = [HE_BIBLE] if lang == "he" else EN_BIBLE
            vs = sorted((v for v in vs if v["versionTitle"] in want), key=lambda v: want.index(v["versionTitle"]))
        for v in vs:
            t = v["text"]
            for n in node:
                t = t.get(n) if isinstance(t, dict) else None
            if isinstance(t, dict):
                t = t.get("")
            s = passage(t, address) if t else ""
            if re.sub(r"<[^>]+>|\W", "", s):
                return v, s
        return None, ""

    def he_node(self, node: list[str]) -> str:
        s, out = self.schema or {}, [self.he]
        for n in node:
            s = next((x for x in s.get("nodes", []) if x.get("enTitle") == n), {})
            out.append(s.get("heTitle", ""))
        return ", ".join(x for x in out if x)


def gematria(n: int) -> str:
    s = "ת" * (n // 400)
    n %= 400
    for v, c in ((300, "ש"), (200, "ר"), (100, "ק")):
        if n >= v:
            s, n = s + c, n - v
    if n in (15, 16):
        s, n = s + "ט", n - 9
    elif n >= 10:
        s, n = s + "יכלמנסעפצ"[n // 10 - 1], n % 10
    s += "אבגדהוזחט"[n - 1] if n else ""
    return s + "׳" if len(s) == 1 else s[:-1] + "״" + s[-1]


def he_address(a: str) -> str:
    def one(p):
        m = re.fullmatch(r"(\d+)([ab]?)", p)
        return gematria(int(m[1])) + ({"a": " א", "b": " ב"}.get(m[2], ""))
    return "-".join(":".join(one(p) for p in part.split(":")) for part in a.split("-"))


def slug(t: str) -> str:
    """The same as in os-verses.js."""
    return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-")


# ---- 3. the files ----

def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    refs = collect()
    folders = collections.defaultdict(list)
    for f in VERSIONS.rglob("*.json"):
        folders[f.parent.parent.name].append(f)
    names = {n.lower().replace("_", "?"): n for n in folders}
    names |= {k: names[v] for k, v in {"mishnah taanit": "mishnah ta'anit", "eichah rabbah": "eikhah rabbah", "genesis rabbah": "bereshit rabbah",
                                              "tosefta taanit": "tosefta taanit (lieberman)", "tosefta oktzin": "tosefta oktsin"}.items() if v in names}
    print(f"{len(refs):,} passages in {len(set().union(*refs.values()))} readers; {len(folders)} books on disk", flush=True)

    by_dicta = collections.defaultdict(list)
    by_book, missing = collections.defaultdict(list), []
    for r in sorted(refs):
        m = re.match(r"^(.*?) (\d+[ab]?(?:[:\-]\d+[ab]?)*)$", r)
        title = m[1] if m else r
        low, name = title.lower(), None
        for i in range(len(low), 2, -1):                             # the longest title: "Sefer HeArukh, Letter Alef"
            if low[:i] in names and (i == len(low) or low[i] == ","):
                name, node = names[low[:i]], [x.strip() for x in title[i:].strip(", ").split(", ") if x.strip()]
                break
        if m and title in DICTA:
            by_dicta[title].append((r, m[2]))
        elif m and name:
            by_book[name].append((r, title, node, m[2]))
        else:
            missing.append((r, "no address" if not m else "book not on disk"))

    if OUT.exists():
        for d in OUT.iterdir():
            if d.is_dir():
                shutil.rmtree(d)
    OUT.mkdir(exist_ok=True)
    used, n, size, count = collections.defaultdict(collections.Counter), 0, 0, 0
    for k, (name, items) in enumerate(sorted(by_book.items()), 1):
        book = Book(folders[name])
        files = collections.defaultdict(lambda: {"b": "", "v": [], "r": {}})
        for r, title, node, address in items:
            bible = title in BIBLE
            hv, he = book.find("he", node, address, bible)
            ev, en = book.find("en", node, address, bible)
            if not he:                                               # the popup without the original is no popup: Sefaria's API has perhaps a version that we may not copy
                missing.append((r, "no such verse, shown without a link" if no_such_verse(r) else "no Hebrew text in an open version"))
                continue
            f = files[(slug(title), re.match(r"\d+[ab]?", address)[0])]
            f["b"] = title
            num = []
            for v in (hv, ev):
                if v is None:
                    num.append(-1)
                    continue
                x = [v["versionTitle"], LICENCES[v["license"]]]
                if x not in f["v"]:
                    f["v"].append(x)
                num.append(f["v"].index(x))
                used[(v["versionTitle"], LICENCES[v["license"]], v.get("versionSource") or "")][name] += 1
            f["r"][address] = [num[0], lean(he), num[1], lean(en), f"{book.he_node(node)} {he_address(address)}"]
            n += 1
        for (s, sec), f in files.items():
            p = OUT / s / f"{sec}.json"
            p.parent.mkdir(exist_ok=True)
            t = json.dumps(f, ensure_ascii=False, separators=(",", ":"))
            p.write_text(t, "utf-8", newline="\n")
            size, count = size + len(t.encode("utf-8")), count + 1
        if k % 60 == 0:
            print(f"{k}/{len(by_book)} books", flush=True)
    for title, items in sorted(by_dicta.items()):
        d = DICTA[title]
        version, there = [f"Dicta Library, machine-read from the print {d['print']}, not corrected", "CC BY-SA 4.0"], 0
        for r, no in items:
            if no not in d["r"]:
                missing.append((r, "section not found in Dicta's text"))
                continue
            p = OUT / slug(title) / f"{no}.json"
            p.parent.mkdir(exist_ok=True)
            t = json.dumps({"b": title, "s": ["Dicta", d["url"]], "v": [version], "r": {no: [0, html.escape(d["r"][no], quote=False), -1, "", f"{d['he']} {gematria(int(no))}"]}},
                           ensure_ascii=False, separators=(",", ":"))
            p.write_text(t, "utf-8", newline="\n")
            size, count, n, there = size + len(t.encode("utf-8")), count + 1, n + 1, there + 1
        used[(version[0], version[1], d["url"])][title] += there
    (OUT / "missing.txt").write_text("".join(f"{r}\t{w}\t{', '.join(sorted(refs[r]))}\n" for r, w in sorted(missing)), "utf-8", newline="\n")
    page(used, n)
    print(f"{n:,} passages written, {len(missing):,} missing {collections.Counter(w for _, w in missing)}; {count:,} files, {size / 1e6:.1f} MB")


def page(used: dict, n: int) -> None:
    rows = "".join(
        f'<tr><td>{f"<a href={chr(34)}{html.escape(src)}{chr(34)}>" if src.startswith("http") else ""}{html.escape(t)}{"</a>" if src.startswith("http") else ""}</td>'
        f'<td>{lic}</td><td>{html.escape(", ".join(sorted(b)[:6]))}{f" and {len(b) - 6} more" if len(b) > 6 else ""}</td></tr>\n'
        for (t, lic, src), b in sorted(used.items(), key=lambda x: -sum(x[1].values())))
    about = (JUDAICA / "openseforim-site/about/index.html").read_text("utf-8")          # the design of the site: its head, header (os.js) and footer
    early, foot = re.search(r"<!--os:early-->.*?<!--/os:early-->", about, re.S)[0], re.search(r'<footer class="os-foot">.*?</footer>', about, re.S)[0]
    (OUT / "index.html").write_text(f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">{early}
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Texts of the reference popups · Open Seforim</title><meta name="robots" content="noindex">
<link rel="stylesheet" href="/assets/os.css">
<script src="/assets/os.js" defer></script>
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<style>
.versions{{border-collapse:collapse;width:100%;font-size:.95rem}}
.versions th,.versions td{{text-align:left;vertical-align:top;padding:.45rem .7rem .45rem 0;border-bottom:1px solid var(--os-line,#8884);overflow-wrap:break-word}}
.versions th:nth-child(2),.versions td:nth-child(2){{white-space:nowrap}}
@media(max-width:600px){{.versions{{font-size:.85rem}}}}
</style>
</head><body class="os-landing">
<main class="wrap prose">
  <section class="hero">
    <h1>Texts of the reference popups</h1>
    <p>A tap on a reference in the readers shows the cited passage. The {n:,} passages here come from <a href="https://www.sefaria.org/">Sefaria</a>, which
    publishes each version of a text with its licence, and, for works that Sefaria does not have, from the <a href="https://library.dicta.org.il/">Dicta
    Library</a>, whose texts are read from the prints by machine and have errors. Each version below keeps its own licence; the licence of Open Seforim’s translations does not
    apply to it.</p>
  </section>
<table class="versions"><thead><tr><th>Version</th><th>Licence</th><th>Books</th></tr></thead><tbody>
{rows}</tbody></table>
</main>
{foot}
</body></html>
""", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
