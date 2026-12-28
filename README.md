# Wochenplan

Kleine Web-App für Essensplan und Einkaufsliste im Heimnetz, gedacht für Unraid. Alle Pläne und Einstellungen liegen auf dem eigenen Server. Nur wer Kassenbons auslesen oder eine Monatsauswertung erstellen lässt, schickt die dafür nötigen Daten an die KI von Anthropic. Alles andere läuft ohne KI.

## Einrichten

Im Unraid-Terminal:

    bash <(curl -fsSL https://raw.githubusercontent.com/SantaMuerte/wochenplan-app/main/installieren.sh)

Eine ältere Installation wird dabei umgestellt, die Daten bleiben erhalten und werden vorher gesichert.

## Aktualisieren

In Unraid unter „Docker“ auf „Nach Updates suchen“ und beim Wochenplan auf „Update“ klicken.

## Gut zu wissen

- Die App hat kein eigenes Passwort und gehört nicht ins offene Internet. Den Port nicht im Router freigeben.
- Alle Daten liegen in `appdata/wochenplan/data`.
- Internetzugriff brauchen nur die Preisprüfung (api.aldi-sued.de, prices.openfoodfacts.org), der Mailversand und, falls ein eigener API-Schlüssel eingetragen ist, die KI (api.anthropic.com).
- Mehr dazu steht in der [Anleitung](ANLEITUNG.md).

## Datenquellen

- Marktpreise: `app/marktpreise.py` enthält einen Auszug aus [Open Prices](https://prices.openfoodfacts.org), © Open Food Facts und Mitwirkende, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/), sowie Preise aus dem Sortiment von Aldi Süd.
- Nährwerte: `app/naehrwerte.py` ist ein Auszug aus dem Bundeslebensmittelschlüssel 4.0, Max Rubner-Institut, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
