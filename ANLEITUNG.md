# Wochenplan auf Unraid einrichten

Für die Offline-Liste brauchst du Unraid 7 oder neuer. Fange mit Teil 1 an, die Teile 2 und 3 kannst du später machen.

## 1. App installieren

1. Öffne in Unraid oben rechts das Terminal (Symbol `>_`).
2. Gib diesen Befehl ein:
   `bash <(curl -fsSL https://raw.githubusercontent.com/SantaMuerte/wochenplan-app/main/installieren.sh)`
3. Am Ende steht die Adresse der App, zum Beispiel `http://192.168.1.20:8580`. Öffne sie im Heimnetz.

Der erste Plan ist dann schon fertig. Eine ältere Installation stellt der Befehl um: Er sichert vorher deine Daten, und Pläne, Rezepte und Einstellungen bleiben erhalten.

**Neue Versionen:** Öffne in Unraid „Docker“, klicke unten auf „Nach Updates suchen“ und dann beim Wochenplan auf „Update“. Die Versionsnummer steht in der App unter „Mehr“.

## 2. Einkaufsliste offline im Laden

iPhones speichern eine App nur, wenn die Adresse mit https beginnt. Das übernimmt Tailscale, eine kostenlose private Verbindung zwischen deinem Server und euren Handys.

1. Lege ein Konto auf tailscale.com an. Schalte dort in der Verwaltung unter „DNS“ die Punkte „MagicDNS“ und „HTTPS Certificates“ ein. Der Name deines Servers wird dabei in einem öffentlichen Verzeichnis sichtbar, die App selbst nicht.
2. Installiere in Unraid unter „Apps“ das Plugin „Tailscale“ und melde den Server dort an. Öffne danach in der Tailscale-Verwaltung „Machines“ und wähle im Menü (drei Punkte) deines Servers „Disable key expiry“. Sonst läuft seine Anmeldung nach etwa 180 Tagen ab, und die sichere Adresse funktioniert nicht mehr.
3. Führe den Befehl aus Teil 1 noch einmal aus. Beantworte die Frage nach der sicheren Adresse mit J. Danach steht dort eine Adresse, die mit `https://` beginnt.
4. Installiere auf euren iPhones die App „Tailscale“ und melde dich an.
5. Öffne die https-Adresse in Safari, tippe auf „Teilen“ und dann auf „Zum Home-Bildschirm“. Öffne die App einmal von dort.

Öffne die App vor dem Einkauf kurz mit Verbindung, damit der neueste Stand gespeichert ist. Häkchen ohne Netz werden später übertragen. Haken zwei Personen etwas ab, bleiben alle Häkchen erhalten. Setzt ihr beim selben Artikel Verschiedenes, gilt, was zuletzt beim Server ankommt. Wird nach dem Abhaken mehr gebraucht, öffnet sich der Artikel wieder und zeigt, was noch fehlt.

## 3. Plan per iCloud-Mail

1. Öffne account.apple.com und gehe zu „Anmeldung und Sicherheit“, dann „App-spezifische Passwörter“. Erstelle eins mit dem Namen „Wochenplan“.
2. Öffne in der App „Mehr“ und dann „Mailversand“. Trage deine iCloud-Adresse, dieses Passwort und die Empfänger ein.
3. Tippe auf „Speichern und Testmail senden“.

Danach kommt der Plan jeden Sonntag um 8:30 Uhr. War der Server zu der Zeit aus, holt er das bis zu 24 Stunden lang nach. Das Passwort bleibt auf deinem Server und gehört nicht in den Chat.

## So funktioniert die App

- **Woche:** Tippe auf einen Tag, um das Gericht zu tauschen oder „Schmeckt uns nicht“ zu wählen.
- **Wer ist da?** Stelle für jeden Tag ein, wer mittags und abends mitisst. Mengen und Preise rechnen sich um. Eure übliche Woche speicherst du als Standardwoche.
- **Mehr, Warme Hauptmahlzeit:** Stelle ein, ob es mittags oder abends warm gibt. Bei „Mittags“ plant die App das Gericht ohne Reste und für jeden Abend eine Brotzeit aus Brot, Käse, Gemüse, Obst und etwas zum Knabbern, ein- bis zweimal pro Woche auch mit Wurst. Die Sorten wechseln, und alles steht auf der Einkaufsliste. Tippe auf einen Tag und dann auf „Andere Brotzeit“, um einen Abend zu tauschen. Liegt eine Woche über dem Budget, nimmt die App abends günstigere Sorten. Selbst getauschte Abende und Wochen, in denen schon etwas abgehakt ist, ändert sie nicht. Das Obst kommt aus dem Grundeinkauf. Bei „Abends“ gibt es mittags die Reste vom Vorabend.
- **Mehr, Was nicht schmeckt:** Zutaten antippen, die ihr nicht mögt. Kommende Pläne ändern sich sofort, außer du hast schon Artikel abgehakt.
- **Mehr, Artikel, Preise und Vorrat:** Preise anpassen und markieren, was ihr zum Beispiel aus dem Großmarkt schon zu Hause habt.
- **Mehr, Preise der Märkte:** Das Budget rechnet mit dem Mittelwert von Aldi Süd, Lidl, Penny, Rewe und Edeka. Die App prüft die Preise jede Woche selbst, mit „Preise jetzt prüfen“ auch sofort. Du wählst, welche Märkte mitzählen, und trägst Preise aus dem Laden ein. Ein eigener Eintrag gilt 90 Tage lang vor dem Preis aus dem Netz.
- **Mehr, Haushalt und Unverträglichkeiten:** Stelle ein, wer keine Laktose oder kein Kuhmilcheiweiß verträgt. Gemeinsame Gerichte werden dann mit Ersatzprodukten geplant. Bei Kuhmilcheiweiß kommt im Grundeinkauf die Hälfte der Milchprodukte als pflanzlicher Ersatz auf die Liste, den Anteil kannst du ändern. Bei Brot, Wurst und Ähnlichem erinnert die Liste daran, die Zutaten auf Milch zu prüfen.
- **Mehr, Feste Posten:** Diese Beträge, zum Beispiel für Drogerie oder Windeln, zählen jede Woche ins Budget. Trage hier eure echten Beträge ein.
- **Rezept eines Tages:** Die Mengen gelten für die Personen, die an dem Tag mitessen. Darunter stehen die Nährwerte pro Portion.
- **Grundzutaten:** Mehl, Öl und Ähnliches stehen mit der Menge auf der Liste, die ihr diese Woche braucht. Nur dieser Anteil zählt beim Preis.

## Daten sichern und zurückholen

Die App sichert jeden Tag alle Daten auf dem Server und vor jedem größeren Update noch einmal. Unter „Mehr“, „Sicherung“ kannst du:

- mit „Jetzt sichern“ sofort eine Sicherung anlegen,
- mit „Zurückholen“ einen früheren Stand wiederherstellen. Der jetzige Stand wird vorher gesichert,
- mit „Herunterladen“ eine Sicherung auf deinem PC ablegen. Mach das ab und zu, denn sonst liegt alles auf demselben Server. Die Datei enthält auch eure Mailadressen, aber nie das Mailpasswort,
- mit „Datei vom Gerät zurückholen“ eine heruntergeladene Sicherung einspielen, zum Beispiel nach einer Neuinstallation. Das Mailpasswort trägst du danach neu ein.

## Gut zu wissen

- Die Preise von Aldi Süd stammen aus dem Sortiment auf aldi-sued.de, dort fehlen Obst und Gemüse. Die Preise der anderen Märkte stammen aus Open Prices von Open Food Facts (Lizenz ODbL). Freiwillige melden sie, deshalb gibt es Lücken und manche Preise sind Monate alt. Sonderangebote zählen nicht mit. Artikel ohne Marktpreis behalten einen Schätzpreis.
- Die App ersetzt keine ärztliche Beratung. Prüfe bei einer Allergie immer die Zutatenliste auf der Packung.
- Die Nährwerte sind Richtwerte aus den rohen Zutaten. Quelle ist der Bundeslebensmittelschlüssel 4.0 des Max Rubner-Instituts (CC BY 4.0).
- Die App hat kein eigenes Passwort. Jeder in deinem Heimnetz kann sie öffnen. Gib den Port nicht im Router frei.
- Alle Daten liegen auf dem Server im Ordner `appdata/wochenplan/data`. Nimm ihn in deine Sicherung auf.
