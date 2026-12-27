"""Cut the text files of a book of the Dicta library into its numbered sections (simanim).

  py -3.13 -I scripts/dicta_sections.py <file.json>       {"<dicta id>": {"<page file>": "<text>"}}, the content of Dicta's zip files

Writes the list of the numbers for the kit (openseforim-kit/src/oskit/data/dicta_sections.json) and sources/dicta/<id>.json: {"title", "he", "print", "url", "r": {"38": "<text of the section>"}}. The files of Dicta are one a page, and the
number of a section stands in the running text ("סימן קמט וששאלתם", ": שס"א לפני"), sometimes read wrongly. A chain of rising numbers is looked for;
a section is kept only when its own number AND the next number are found, so that no section runs on into another one.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = Path("C:/Users/ezrab/Ezra Brandt/Claude/judaica/openseforim-kit/src/oskit/data/dicta_sections.json")
BOOKS = {
    "teshuvothageonimmusafia": ("Teshuvot ha-Geonim, ed. Lyck", "תשובות הגאונים, ליק, סימן", "Lyck 1864"),
    "teshuvothageonimshaareiteshuvah": ("Teshuvot ha-Geonim, Sha'arei Teshuvah", "תשובות הגאונים שערי תשובה, סימן", "Leipzig 1858"),
    "yadmalakhi1": ("Yad Malakhi", "יד מלאכי, סימן", "Przemyśl 1877"),
    "rokeach": ("Sefer ha-Rokeaḥ", "ספר הרוקח, סימן", "Warsaw 1880"),
}
# read by eye: a section whose number is not in Dicta's text begins with these words; one with no words of its own is not in the text at all
BREAKS = {"teshuvothageonimshaareiteshuvah": {17: "יח וששאלתם אבוה דשמואל", 40: "וששאלתם קהל שהחרימו"}, "rokeach": {220: "לולב ואתרוג ולקחתם לכם"}}
DROP = {"yadmalakhi1": [110, 302], "rokeach": [315, 316, 317, 404, 405, 406]}        # the number is doubtful
VALUE = dict(zip("אבגדהוזחטיכלמנסעפצקרשתךםןףץ", [*range(1, 10), *range(10, 100, 10), 100, 200, 300, 400, 20, 40, 50, 80, 90]))


def value(w: str) -> int | None:
    """A Hebrew numeral ("קמ"ט" -> 149); None for a word whose letters do not go down (but רע"ד, ח"י and the like are used for a better sound)."""
    w = re.sub(r"[\"'׳״]", "", w)
    if not w or len(w) > 5 or any(c not in VALUE for c in w):
        return None
    n = [VALUE[c] for c in w]
    if n != sorted(n, reverse=True) and w not in ("חי", "רעד", "רחצ", "שדמ", "עדר", "ערב", "ערה", "ער", "רחצ", "שדם", "תשדמ"):
        return None
    return sum(n)


START = re.compile(r"(?:^|(?<=\n)|(?<=[.:] )|(?<=\*\* )|(?<=[.:]))[.:]?\s*(סי(?:מן|')\s+)?([א-ת][א-ת\"'׳״]{0,6})[.):]?(?=\s)")


AUTHOR = re.compile(r"\n[:.]? ?((?:[א-ת][א-ת\"']* ?){1,6}(?:ז\"ל|זצ\"ל|זצוק\"ל|גאון))[ :.]*\s*$")
OPENER = re.compile(r"\s*(?:\(\d\) )?(?:ל?רב(?:נו|ינו)?|למר|עוד לו|ועוד לו|ו?ש?שאל(?:ת|ו|תם|תון)?|ו?ש?שא[יל]\w*|ולרב)\b")
NUMBER = re.compile(r"(?<![א-ת\"'׳״(])([א-ת][א-ת\"'׳״]{0,6})[.):]?(?=\s)")


def fill(text: str, c: list, chain: list) -> list:
    """The numbers that are missing between two found ones: any word there that is the number, when there is only one, or only one before the usual
    first words of a responsum ("לרב האיי", "וששאלתם", "עוד לו")."""
    out = [c[chain[0]]]
    for i in chain[1:]:
        a, b = out[-1], c[i]
        for want in range(a[2] + 1, b[2]) if b[2] - a[2] < 8 else ():
            hits = [m for m in NUMBER.finditer(text, out[-1][1], b[0]) if value(m[1]) == want and "(" not in text[max(0, m.start() - 12):m.start()].split(")")[-1]]
            good = [m for m in hits if OPENER.match(text, m.end()) or re.search(r"סי(?:מן|')\s+$", text[:m.start()][-8:])]
            one = good if len(good) == 1 else hits if len(hits) == 1 and want > 10 else []
            if one:
                out.append((one[0].start(1), one[0].end(), want, False))
        out.append(b)
    return out


def cut(pages: dict[str, str], book: str = "") -> tuple[dict[str, str], int]:
    text = "\n".join(re.sub(r"-\n", "", pages[k]) for k in sorted(pages))
    text = re.sub(r"\n\s*(?=[.:])", "\n", text)
    c = [(m.start(2), m.end(), v, bool(m[1]) or text[max(0, m.start(2) - 4):m.start(2)].find("\n") >= 0) for m in START.finditer(text) if (v := value(m[2]))]
    # the best chain: rising numbers; a step of one counts most, a jump costs its length
    best, back = [], []
    for i, (_, _, v, strong) in enumerate(c):
        b, k = (0.0 if v == 1 else -v / 2), -1
        for j in range(max(0, i - 400), i):
            d = v - c[j][2]
            if 0 < d < 40 and best[j] - (d - 1) * .8 > b:
                b, k = best[j] - (d - 1) * .8, j
        opens = bool(OPENER.match(text, c[i][1]))
        best.append(b + (1.5 if strong else 1) + opens - (text[c[i][1] - 1] in "'׳" or text[c[i][1] - 2] in "'׳"))
        back.append(k)
    i, chain = max(range(len(c)), key=best.__getitem__), []
    while i >= 0:
        chain.append(i)
        i = back[i]
    chain.reverse()
    out, found = {}, fill(text, c, chain)
    for n, words in BREAKS.get(book, {}).items():
        assert text.count(words) == 1, (book, n, text.count(words))
        found.append((text.index(words), text.index(words), n, True))
    found.sort(key=lambda x: (x[2], x[0]))
    found.append((len(text), len(text), found[-1][2] + 1, True))              # the last section ends with the book
    head = ""
    for a, b in zip(found, found[1:]):
        if b[2] == a[2] + 1:
            t = re.sub(r"\s*(?:סי(?:מן|'))\s*$", "", text[a[1]:b[0]])
            own, head = head, ""
            if m := AUTHOR.search(t):                                          # ": לרבינו האיי ז"ל" stands above the number of the NEXT responsum
                t, head = t[:m.start()], m[1] + ": "
            t = own + t.strip() if t.strip() else ""
            t = re.sub(r"\s*\*\*\(\*+\)\*\*", "", t)
            t = re.sub(r"\n([.:])", r"\1", t)
            if t and a[2] not in DROP.get(book, []):
                out[str(a[2])] = re.sub(r"\s+", " ", t).strip(" :.") + "."
        else:
            head = ""
    return out, found[-2][2]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    data = json.loads(Path(sys.argv[1]).read_text("utf-8"))
    numbers = {}
    for i, (title, he, print_) in BOOKS.items():
        r, last = cut(data[i], i)
        lengths = sorted(len(x) for x in r.values())
        missing = [n for n in range(1, last + 1) if str(n) not in r]
        print(f"{title}: {len(r)} of {last} sections; length: middle {lengths[len(lengths) // 2]}, longest {lengths[-1]}; not cut: {missing}")
        numbers[title] = {"url": f"https://library.dicta.org.il/book/{i}", "numbers": sorted(map(int, r))}
        p = ROOT / "sources/dicta" / f"{i}.json"
        p.write_text(json.dumps({"title": title, "he": he, "print": print_, "url": f"https://library.dicta.org.il/book/{i}", "r": r}, ensure_ascii=False, indent=0) + "\n", "utf-8", newline="\n")
    KIT.write_text(json.dumps(numbers, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
