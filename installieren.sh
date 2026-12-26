#!/bin/bash
# Richtet die Wochenplan-App auf Unraid ein oder stellt eine ältere Installation um.
# Danach kommen neue Versionen in Unraid unter "Docker" über "Update".
# Pläne, Rezepte und Einstellungen bleiben erhalten.
set -euo pipefail

NAME=Wochenplan
IMAGE=${WOCHENPLAN_IMAGE:-ghcr.io/santamuerte/wochenplan-app:latest}
DIR=${WOCHENPLAN_DIR:-/mnt/user/appdata/wochenplan}
TEMPLATES=${WOCHENPLAN_TEMPLATES:-/boot/config/plugins/dockerMan/templates-user}
CACHE=${WOCHENPLAN_CACHE:-/usr/local/emhttp/state/plugins/dynamix.docker.manager/docker.json}
OLD=$NAME-vorher
HTTPS_PORT=8443
ICON=https://raw.githubusercontent.com/SantaMuerte/wochenplan-app/main/app/static/icon.png
SAFE=

fail() { echo; echo "FEHLER: $*" >&2; exit 1; }
exists() { docker inspect "$1" >/dev/null 2>&1; }
used() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

# Geht nach dem Stoppen der alten App etwas schief, läuft sie mit ihren alten Daten weiter.
rollback() {
  [ -n "$SAFE" ] || return 0
  echo "Ich stelle die bisherige App wieder her ..." >&2
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  rm -rf "$DIR/data" && cp -a "$SAFE" "$DIR/data"
  docker rename "$OLD" "$NAME" && docker start "$NAME" >/dev/null
  SAFE=
}
trap rollback EXIT

[ "$(id -u)" = 0 ] || fail "Bitte im Unraid-Terminal als root ausführen."
command -v docker >/dev/null || fail "Docker wurde nicht gefunden."
docker info >/dev/null 2>&1 || fail "Docker läuft nicht. Schalte es in Unraid unter Einstellungen > Docker ein."
[ -d "$(dirname "$DIR")" ] || fail "Der Ordner $(dirname "$DIR") fehlt. Gibt es die Freigabe appdata?"
exists "$OLD" && fail "Es gibt noch einen Container $OLD von einem abgebrochenen Lauf. Bitte melde dich, bevor du weitermachst."

if exists "$NAME"; then
  [ "$(docker inspect -f '{{index .Config.Labels "wochenplan.app"}}' "$NAME")" = 1 ] ||
    fail "Es gibt schon einen anderen Container mit dem Namen $NAME."
  PORT=$(docker inspect -f '{{(index (index .HostConfig.PortBindings "8080/tcp") 0).HostPort}}' "$NAME")
  DATA=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' "$NAME")
  [ "$DATA" = "$DIR/data" ] || fail "Die Daten der App liegen in $DATA statt in $DIR/data. Ich habe nichts geändert."
  echo "Vorhandene Installation gefunden, ich stelle sie um."
else
  PORT=${WOCHENPLAN_PORT:-8580}
  while used "$PORT"; do PORT=$((PORT + 1)); done
fi

echo "1/4 Lade die App ..."
docker pull -q "$IMAGE" >/dev/null || fail "Die App konnte nicht geladen werden. Hat der Server Internet? Es wurde nichts geändert."

echo "2/4 Sichere deine Daten ..."
mkdir -p "$DIR/data"
if exists "$NAME"; then
  docker stop "$NAME" >/dev/null
  BACKUP="$DIR/sicherung-$(date +%Y%m%d-%H%M%S)"
  cp -a "$DIR/data" "$BACKUP" || { docker start "$NAME" >/dev/null; fail "Die Sicherung hat nicht geklappt."; }
  docker rename "$NAME" "$OLD"
  SAFE=$BACKUP
fi
chown -R 99:100 "$DIR/data"
chmod 700 "$DIR/data"

echo "3/4 Starte die App ..."
docker run -d --name "$NAME" --restart=always --user 99:100 \
  --read-only --tmpfs /tmp --cap-drop=ALL --security-opt=no-new-privileges \
  -e TZ=Europe/Berlin -p "$PORT:8080" -v "$DIR/data:/data" \
  -l wochenplan.app=1 -l net.unraid.docker.managed=dockerman \
  -l "net.unraid.docker.webui=http://[IP]:[PORT:8080]/" \
  -l "net.unraid.docker.icon=$ICON" \
  "$IMAGE" >/dev/null || fail "Der Container startet nicht."

echo "4/4 Prüfe, ob die App antwortet ..."
READY=
for _ in $(seq 30); do
  docker exec "$NAME" python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/api/state', timeout=5)" >/dev/null 2>&1 && READY=1 && break
  sleep 1
done
[ -n "$READY" ] || { docker logs --tail 20 "$NAME"; fail "Die App antwortet nicht. Bitte schick mir die Zeilen darüber."; }

# Vorlage, aus der Unraid den Container bei "Update" neu anlegt.
if [ -d "$(dirname "$TEMPLATES")" ]; then
  mkdir -p "$TEMPLATES"
  cat >"$TEMPLATES/my-$NAME.xml" <<XML
<?xml version="1.0"?>
<Container version="2">
  <Name>$NAME</Name>
  <Repository>$IMAGE</Repository>
  <Registry>https://github.com/SantaMuerte/wochenplan-app</Registry>
  <Network>bridge</Network>
  <Shell>bash</Shell>
  <Privileged>false</Privileged>
  <Project>https://github.com/SantaMuerte/wochenplan-app</Project>
  <Overview>Essensplan und Einkaufsliste.</Overview>
  <Category>HomeAutomation:</Category>
  <WebUI>http://[IP]:[PORT:8080]/</WebUI>
  <Icon>$ICON</Icon>
  <ExtraParams>--restart=always --user 99:100 --read-only --tmpfs /tmp --cap-drop=ALL --security-opt=no-new-privileges --label wochenplan.app=1</ExtraParams>
  <PostArgs/>
  <Config Name="Port" Target="8080" Default="8580" Mode="tcp" Description="Adresse der App" Type="Port" Display="always" Required="true" Mask="false">$PORT</Config>
  <Config Name="Daten" Target="/data" Default="" Mode="rw" Description="Pläne und Einstellungen" Type="Path" Display="advanced" Required="true" Mask="false">$DIR/data</Config>
  <Config Name="Zeitzone" Target="TZ" Default="Europe/Berlin" Mode="" Description="" Type="Variable" Display="advanced" Required="true" Mask="false">Europe/Berlin</Config>
</Container>
XML
fi

# Unraid merkt sich je Container Symbol und Adresse. Ohne diesen Schritt bliebe das alte Fragezeichen stehen.
if [ -f "$CACHE" ] && command -v php >/dev/null; then
  php -r '$f = $argv[1]; $d = json_decode(file_get_contents($f), true);
    if (is_array($d) && isset($d[$argv[2]])) { unset($d[$argv[2]]); file_put_contents($f, json_encode($d, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES)); }' \
    -- "$CACHE" "$NAME" || true
fi

if [ -n "$SAFE" ]; then
  SAFE=
  docker rm "$OLD" >/dev/null
  rm -rf "$DIR/app"
  echo "Eine Sicherung deiner bisherigen Daten liegt in $BACKUP."
fi

IP=$(ip route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1 || true)
echo
echo "Fertig. Die App läuft im Heimnetz unter:  http://${IP:-IP-DEINES-SERVERS}:$PORT"
echo "Neue Versionen holst du ab jetzt in Unraid unter Docker mit einem Klick auf Update."

if ! command -v tailscale >/dev/null; then
  echo "Für die Liste ohne Netz im Laden fehlt noch Tailscale. Die Schritte stehen in der Anleitung."
elif [ -t 0 ]; then
  echo
  read -r -p "Tailscale ist installiert. Sichere Adresse für die Offline-Liste einrichten? [J/n] " ANSWER
  if [[ ! "$ANSWER" =~ ^[nN] ]]; then
    STATUS=$(tailscale serve status 2>/dev/null || true)
    if grep -q ":$HTTPS_PORT" <<<"$STATUS" && ! grep -q "127.0.0.1:$PORT" <<<"$STATUS"; then
      echo "Port $HTTPS_PORT wird bei Tailscale schon anders genutzt. Ich habe nichts geändert."
    elif timeout 180 tailscale serve --bg --https=$HTTPS_PORT "http://127.0.0.1:$PORT"; then
      echo "Öffne auf dem iPhone die Adresse mit https, die hier darüber steht."
    else
      echo "Das hat nicht geklappt. Prüfe, ob HTTPS-Zertifikate in Tailscale eingeschaltet sind, und starte das Skript erneut."
    fi
  fi
fi
exit 0
