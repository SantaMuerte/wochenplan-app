"""Erzeugt app/marktpreise.py: die Marktpreise, mit denen eine neue Installation startet.

Aufruf: python3 werkzeug/marktpreise_erzeugen.py   (braucht Internet, dauert etwa zwei Minuten)
"""
import datetime as dt
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))
import preise
import seed

today = dt.date.today()
found, errors = preise.collect(seed.articles(), today)
if errors:
    sys.exit("\n".join(errors))
rows = []
for aid in seed.articles():
    quotes = {m: quotes[aid] for m, quotes in found.items() if aid in quotes}
    if quotes:
        rows.append(f'    "{aid}": {{\n' + "".join(f'        "{m}": {q},\n' for m, q in quotes.items()) + "    },")
APP.joinpath("marktpreise.py").write_text(f'''"""Marktpreise vom {today:%d.%m.%Y}. Erzeugt mit werkzeug/marktpreise_erzeugen.py, nicht von Hand ändern.

source "aldi": Sortiment auf aldi-sued.de. source "open": Auszug aus Open Prices (https://prices.openfoodfacts.org),
© Open Food Facts und Mitwirkende, Lizenz ODbL 1.0 (https://opendatacommons.org/licenses/odbl/1-0/).
"""

QUOTES = {{
{chr(10).join(rows)}
}}
''', "utf-8")
print({m: len(q) for m, q in found.items()})
