"""Wochenplan als E-Mail aufbereiten und per SMTP mit STARTTLS verschicken."""

import datetime as dt
import html
import smtplib
import socket
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from planner import DAYS, at, lunches, portions, shopping, warm_meal


class MailError(Exception):
    pass


def euro(value):
    return f"{value:.2f} €".replace(".", ",")


def send(mail, password, subject, text, html_text=None):
    if not (mail["user"] and mail["to"] and password):
        raise MailError("Bitte zuerst iCloud-Adresse, Empfänger und app-spezifisches Passwort eintragen.")
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, mail["user"], ", ".join(mail["to"])
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=mail["user"].split("@")[-1])
    msg.set_content(text)
    if html_text:
        msg.add_alternative(html_text, subtype="html")
    try:
        with smtplib.SMTP(mail["host"], mail["port"], timeout=30) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(mail["user"], password)
            refused = smtp.send_message(msg)
    except smtplib.SMTPAuthenticationError as e:
        raise MailError("Apple hat die Anmeldung abgelehnt. Bitte prüfe die iCloud-Adresse und "
                        "das app-spezifische Passwort. Dein normales Apple-Passwort "
                        "funktioniert hier nicht.") from e
    except smtplib.SMTPRecipientsRefused as e:
        raise MailError("Der Mailserver hat alle Empfänger abgelehnt. Bitte prüfe die Adressen.") from e
    except smtplib.SMTPSenderRefused as e:
        raise MailError("Der Mailserver hat die Absenderadresse abgelehnt.") from e
    except (socket.gaierror, TimeoutError, ConnectionError) as e:
        raise MailError(f"Keine Verbindung zum Mailserver {mail['host']}. "
                        "Hat der Server Internetzugang?") from e
    except (smtplib.SMTPException, OSError) as e:
        raise MailError(f"Der Versand ist fehlgeschlagen: {e}") from e
    if refused:
        raise MailError("Nicht zugestellt an: " + ", ".join(refused))


def plan_mail(data, week):
    """(Betreff, Text, HTML) für den Plan einer Woche."""
    data = at(data, week)
    plan, recipes = data["plans"][week], data["recipes"]
    factors = portions(data, week)
    shop, budget = shopping(data, plan["days"], factors, plan["extras"]), data["settings"]["budget"]
    start = dt.date.fromisoformat(week)
    span = f"{start:%d.%m.} bis {start + dt.timedelta(days=6):%d.%m.%Y}"
    subject = f"Wochenplan {span}"
    diff = budget - shop["total"]
    money = f"Geschätzt {euro(shop['total'])} von {euro(budget)}, " + (
        f"{euro(diff)} Puffer." if diff >= 0 else f"{euro(-diff)} über dem Budget.")
    esc = html.escape
    everyone = len(data["members"])
    text = [subject, money, "", "ESSENSPLAN"]
    rows, second = [], lunches(data, week)
    label = "Abends" if warm_meal(data, week) == "noon" else "Mittags"
    here = factors["warm_people"]
    for i, rid in enumerate(plan["days"]):
        recipe = recipes.get(rid)
        name = recipe["name"] if recipe else ("Kein Gericht geplant" if here[i] else "Niemand da")
        if recipe and here[i] != everyone:
            name += f" (für {here[i]})"
        if second[i] == "Brotzeit" and factors["supper_cost"]:  # nichts vorgegeben, steht einmal unten auf der Liste
            extra = ""
        else:
            extra = f"{label}: {second[i]}"
        text.append(f"{DAYS[i][:2]}: {name}" + (f" ({label.lower()}: {second[i]})" if extra else ""))
        rows.append(f'<tr><td style="padding:7px 14px 7px 0;color:#5c6a62;vertical-align:top">{DAYS[i]}</td>'
                    f'<td style="padding:7px 0;font-weight:600">{esc(name)}'
                    f'<div style="font-weight:400;font-size:14px;color:#5c6a62">{esc(extra)}</div></td></tr>')
    lists = []

    def add(title, items):
        if not items:
            return
        text.extend(["", title.upper()])
        lists.append(f'<h2 style="font-size:18px;margin:28px 0 4px">{esc(title)}</h2>')
        last = None
        for r in items:
            if r.get("cat") and r["cat"] != last:
                last = r["cat"]
                text.append(f"{last}:")
                lists.append(f'<div style="margin:14px 0 2px;color:#5c6a62;font-size:13px">{esc(last)}</div>')
            qty = r.get("qty", "")
            if r.get("check"):
                qty += ", Zutaten auf Milch prüfen"
            text.append(f"- {r['name']} {qty}".rstrip())
            lists.append(f'<div style="padding:4px 0;border-bottom:1px solid #e3e8e4">&#9744;&nbsp; {esc(r["name"])} '
                         f'<span style="color:#5c6a62">{esc(qty)}</span></div>')

    add("Einkaufsliste", [r for r in shop["main"] if not r["stock"] and not r.get("staple")])
    add("Grundzutaten, nur wenn sie knapp werden", [{**r, "cat": ""} for r in shop["main"] if r.get("staple") and not r["stock"]])
    add("Nachkauf zur Wochenmitte", [r for r in shop["mid"] if not r["stock"]])
    add("Außerdem", [{**r, "qty": f"für etwa {euro(r['price'])}"} for r in shop["supper"]] + shop["fixed"] + shop["extras"])
    stock = sorted({r["name"] for r in shop["main"] + shop["mid"] if r["stock"]})
    if stock:
        text += ["", "Aus dem Vorrat: " + ", ".join(stock)]
        lists.append(f'<p style="color:#5c6a62">Aus dem Vorrat: {esc(", ".join(stock))}</p>')
    if shop["stocked"]:
        names = ", ".join(f"{r['name']} {r['qty']}" for r in shop["stocked"])
        text += ["", "Vom Monatsvorrat: " + names]
        lists.append(f'<p style="color:#5c6a62">Vom Monatsvorrat: {esc(names)}</p>')
    link = data["settings"]["mail"]["url"]
    button = ""
    where = "" if link.startswith("https") else " (nur im Heimnetz)"
    if link:
        text += ["", f"In der App öffnen{where}: {link}"]
        button = (f'<p style="margin:24px 0"><a href="{esc(link)}" style="color:#1f6b45">'
                  f"In der App öffnen</a>{where}</p>")
    page = (
        '<!doctype html><html lang="de"><body style="margin:0;padding:20px;background:#ffffff;color:#16241c;'
        'font:16px/1.45 -apple-system,Segoe UI,Roboto,sans-serif"><div style="max-width:560px;margin:auto">'
        f'<h1 style="font-size:22px;margin:0 0 10px">{esc(subject)}</h1>'
        f'<p style="display:inline-block;background:{"#1f6b45" if diff >= 0 else "#b3261e"};color:#ffffff;padding:8px 12px;margin:0 0 14px;'
        f'font-weight:600">{esc(money)}</p>'
        f'<table style="border-collapse:collapse;width:100%">{"".join(rows)}</table>'
        f'{"".join(lists)}{button}</div></body></html>')
    return subject, "\n".join(text) + "\n", page
