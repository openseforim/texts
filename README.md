# Texts of the reference popups

The readers of [Open Seforim](https://openseforim.org) show a cited passage when the reader taps the reference. This repository holds those passages,
so that the popups do not depend on Sefaria's API. Published at `https://openseforim.org/texts/`.

- `docs/<book>/<chapter or leaf>.json`: the cited passages, Hebrew and English, each with its version and licence. The popup code
  (`assets/os-verses.js` in [openseforim.github.io](https://github.com/openseforim/openseforim.github.io)) looks here first and asks Sefaria's API for
  what is not here. The popup keeps its link to Sefaria.
- `docs/index.html`: all versions with their licences. `docs/missing.txt`: the cited passages that are not here, and why.
- `scripts/build_texts.py`: makes everything in `docs/`. Run it again when a reader gets new references:
  1. the built pages of the readers must be on disk (`judaica/*/docs/*.html`);
  2. for a book that is new: copy its version files from Sefaria's public export (`gs://sefaria-export/json/`, not `merged.json`: only the
     version files have the licence) to `D:\Claude\judaica\sefaria-versions\`, with the same folders;
  3. `py -3.13 -I scripts/build_texts.py`, then commit and push.

## Licences

Four works that Sefaria does not have come from the [Dicta library](https://library.dicta.org.il/) (CC BY-SA 4.0): *Teshuvot ha-Geonim*, ed. Lyck
1864; *Sha'arei Teshuvah* of the Geonim, Leipzig 1858; *Yad Malakhi*, Przemyśl 1877; *Sefer ha-Rokeaḥ*, Warsaw 1880. Dicta reads the prints by machine,
so these texts have errors. `scripts/dicta_sections.py` cuts them into their numbered sections (`sources/dicta/`); a section whose limits are not certain is
left out. The kit module `oskit.dicta_refs` makes the links in the readers.

The other texts come from [Sefaria](https://www.sefaria.org/). Only versions with an open licence are here (public domain, CC0, CC BY, CC BY-SA, CC BY-NC).
**Each version keeps its own licence**, named in every file and on the index page. Some, such as the William Davidson Talmud and the Koren Jerusalem Bible,
are CC BY-NC: not for commercial use. A version whose licence is unknown is not copied. The code is under the MIT licence.
