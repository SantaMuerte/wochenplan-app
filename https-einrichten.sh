#!/bin/bash
# Stellt die Wochenplan-App im Heimnetz unter https bereit. Das Zertifikat stellt der Server selbst aus.
# Aufruf auf Unraid als root:  bash https-einrichten.sh <IP des Servers>
# Ein zweiter Lauf ist erlaubt: Die Zertifizierungsstelle bleibt, damit die iPhones weiter vertrauen,
# und das Serverzertifikat wird erneuert, wenn es in weniger als 90 Tagen abläuft.
set -euo pipefail

NAME=Wochenplan-HTTPS
OLD=HTTPS # So hieß der Container zuerst.
ICON=https://raw.githubusercontent.com/SantaMuerte/wochenplan-app/main/app/static/icon.png
IMAGE=nginx:stable-alpine
IP=${1:-}
APP_PORT=${WOCHENPLAN_PORT:-8580}
CERT_PORT=8581
DIR=${HTTPS_DIR:-/mnt/user/appdata/https}
TEMPLATES=${WOCHENPLAN_TEMPLATES:-/boot/config/plugins/dockerMan/templates-user}
CACHE=${WOCHENPLAN_CACHE:-/usr/local/emhttp/state/plugins/dynamix.docker.manager/docker.json}

fail() { echo; echo "FEHLER: $*" >&2; exit 1; }
ours() { [ "$(docker inspect -f '{{index .Config.Labels "wochenplan.https"}}' "$1" 2>/dev/null)" = 1 ]; }
used() { (exec 3<>"/dev/tcp/$IP/$1") 2>/dev/null; }

[ "$(id -u)" = 0 ] || fail "Bitte im Unraid-Terminal als root ausführen."
[[ "$IP" =~ ^([0-9]+\.[0-9]+\.[0-9]+)\.[0-9]+$ ]] || fail "Bitte die IP-Adresse des Servers angeben."
NET=${BASH_REMATCH[1]}.0
command -v openssl >/dev/null || fail "openssl wurde nicht gefunden."
docker info >/dev/null 2>&1 || fail "Docker läuft nicht."
[ -d "$(dirname "$DIR")" ] || fail "Der Ordner $(dirname "$DIR") fehlt."
used "$APP_PORT" || fail "Der Wochenplan antwortet nicht auf $IP:$APP_PORT. Läuft der Container?"

if docker inspect "$NAME" >/dev/null 2>&1 && ! ours "$NAME"; then
  fail "Es gibt schon einen anderen Container mit dem Namen $NAME. Ich habe nichts geändert."
fi
if ! ours "$NAME" && ! ours "$OLD"; then
  for p in 443 $CERT_PORT; do
    used "$p" && fail "Port $p ist auf $IP schon belegt. Ich habe nichts geändert."
  done
fi

echo "1/3 Lade den Webserver ..."
docker pull -q "$IMAGE" >/dev/null || fail "Der Webserver konnte nicht geladen werden."

echo "2/3 Erstelle die Zertifikate ..."
umask 077
mkdir -p "$DIR/ca" "$DIR/tls" "$DIR/public" "$DIR/conf"
chmod 700 "$DIR" "$DIR/ca" "$DIR/tls"
if [ ! -s "$DIR/ca/ca.crt" ]; then
  # Die Stelle darf nur für das eigene Heimnetz gelten, nicht für Webseiten im Internet.
  cat >"$DIR/ca/ca.cnf" <<CNF
[req]
distinguished_name = dn
x509_extensions = ext
prompt = no
utf8 = yes
[dn]
CN = Heimnetz $IP
O = Heimnetz
[ext]
basicConstraints = critical,CA:TRUE,pathlen:0
keyUsage = critical,keyCertSign,cRLSign
subjectKeyIdentifier = hash
nameConstraints = critical,permitted;IP:$NET/255.255.255.0,permitted;DNS:home.arpa
CNF
  openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 3650 -config "$DIR/ca/ca.cnf" \
    -keyout "$DIR/ca/ca.key" -out "$DIR/ca/ca.neu" 2>/dev/null || fail "Das Zertifikat konnte nicht erstellt werden."
  mv "$DIR/ca/ca.neu" "$DIR/ca/ca.crt"
fi
if ! openssl x509 -in "$DIR/tls/server.crt" -noout -checkend $((90 * 86400)) >/dev/null 2>&1 ||
  ! openssl verify -CAfile "$DIR/ca/ca.crt" -verify_ip "$IP" "$DIR/tls/server.crt" >/dev/null 2>&1; then
  # iPhones nehmen höchstens 825 Tage an.
  printf '%s\n' "basicConstraints=critical,CA:FALSE" "keyUsage=critical,digitalSignature,keyEncipherment" \
    "extendedKeyUsage=serverAuth" "subjectAltName=IP:$IP" \
    "subjectKeyIdentifier=hash" "authorityKeyIdentifier=keyid" >"$DIR/ca/server.ext"
  openssl req -newkey rsa:2048 -nodes -sha256 -subj "/O=Heimnetz/CN=Wochenplan" \
    -keyout "$DIR/ca/server.key" -out "$DIR/ca/server.csr" 2>/dev/null
  openssl x509 -req -sha256 -days 820 -in "$DIR/ca/server.csr" -CA "$DIR/ca/ca.crt" -CAkey "$DIR/ca/ca.key" \
    -set_serial "0x$(openssl rand -hex 15)" -extfile "$DIR/ca/server.ext" -out "$DIR/ca/server.crt" 2>/dev/null
  openssl verify -CAfile "$DIR/ca/ca.crt" -verify_ip "$IP" "$DIR/ca/server.crt" >/dev/null ||
    fail "Das Zertifikat ist nicht gültig."
  mv "$DIR/ca/server.key" "$DIR/ca/server.crt" "$DIR/tls/"
fi
cp "$DIR/ca/ca.crt" "$DIR/public/heimnetz.crt"
chmod 755 "$DIR/public"; chmod 644 "$DIR/public/heimnetz.crt"

cat >"$DIR/conf/wochenplan.conf" <<CONF
server_tokens off;
server {
  listen 443 ssl;
  http2 on;
  ssl_certificate /etc/nginx/tls/server.crt;
  ssl_certificate_key /etc/nginx/tls/server.key;
  ssl_protocols TLSv1.2 TLSv1.3;
  client_max_body_size 50m;
  location / {
    proxy_pass http://$IP:$APP_PORT;
    proxy_http_version 1.1;
    proxy_set_header Host \$http_host;
    proxy_set_header X-Forwarded-Proto https;
    proxy_set_header X-Forwarded-For \$remote_addr;
    proxy_read_timeout 300s;
  }
}
# Hier holen sich die iPhones einmal das öffentliche Zertifikat, der geheime Schlüssel liegt woanders.
server {
  listen 8581;
  root /public;
  location / {
    types { }
    default_type application/x-x509-ca-cert;
    try_files /heimnetz.crt =404;
  }
}
CONF

echo "3/3 Starte den Webserver ..."
if ours "$NAME"; then docker rm -f "$NAME" >/dev/null; fi
if ours "$OLD"; then
  docker rm -f "$OLD" >/dev/null
  rm -f "$TEMPLATES/my-$OLD.xml"
fi
# Fest an die Heimnetz-Adresse gebunden, weil Unraid Port 443 intern selbst nutzt.
OPTS="--restart=always -p $IP:443:443 -p $IP:$CERT_PORT:8581 --read-only --tmpfs /run --tmpfs /tmp --tmpfs /var/cache/nginx --cap-drop=ALL --cap-add=CHOWN --cap-add=SETUID --cap-add=SETGID --cap-add=NET_BIND_SERVICE --security-opt=no-new-privileges --label wochenplan.https=1"
# shellcheck disable=SC2086
docker run -d --name "$NAME" $OPTS -e TZ=Europe/Berlin \
  -v "$DIR/conf:/etc/nginx/conf.d:ro" -v "$DIR/tls:/etc/nginx/tls:ro" -v "$DIR/public:/public:ro" \
  -l net.unraid.docker.managed=dockerman -l "net.unraid.docker.webui=https://$IP/" \
  -l "net.unraid.docker.icon=$ICON" \
  "$IMAGE" >/dev/null || fail "Der Webserver startet nicht."

if [ -d "$(dirname "$TEMPLATES")" ]; then
  mkdir -p "$TEMPLATES"
  cat >"$TEMPLATES/my-$NAME.xml" <<XML
<?xml version="1.0"?>
<Container version="2">
  <Name>$NAME</Name>
  <Repository>$IMAGE</Repository>
  <Network>bridge</Network>
  <Shell>sh</Shell>
  <Privileged>false</Privileged>
  <Overview>Sichere Adresse (https) für Dienste im Heimnetz.</Overview>
  <WebUI>https://$IP/</WebUI>
  <Icon>$ICON</Icon>
  <ExtraParams>$OPTS</ExtraParams>
  <PostArgs/>
  <Config Name="Einstellungen" Target="/etc/nginx/conf.d" Default="" Mode="ro" Description="" Type="Path" Display="advanced" Required="true" Mask="false">$DIR/conf</Config>
  <Config Name="Zertifikat" Target="/etc/nginx/tls" Default="" Mode="ro" Description="" Type="Path" Display="advanced" Required="true" Mask="false">$DIR/tls</Config>
  <Config Name="Download" Target="/public" Default="" Mode="ro" Description="" Type="Path" Display="advanced" Required="true" Mask="false">$DIR/public</Config>
  <Config Name="Zeitzone" Target="TZ" Default="Europe/Berlin" Mode="" Description="" Type="Variable" Display="advanced" Required="true" Mask="false">Europe/Berlin</Config>
</Container>
XML
fi

# Unraid merkt sich Symbole je Container. Die alten Einträge müssen weg, damit das neue Symbol erscheint.
if [ -f "$CACHE" ] && command -v php >/dev/null; then
  php -r '$f = $argv[1]; $d = json_decode(file_get_contents($f), true);
    if (is_array($d)) { unset($d[$argv[2]], $d[$argv[3]]); file_put_contents($f, json_encode($d, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES)); }' \
    -- "$CACHE" "$NAME" "$OLD" || true
fi

CODE=
for _ in $(seq 20); do
  CODE=$(curl -s --noproxy "$IP" -o /dev/null -w '%{http_code}' --max-time 5 --cacert "$DIR/ca/ca.crt" "https://$IP/" || true)
  [ "$CODE" = 200 ] && break
  sleep 1
done
[ "$CODE" = 200 ] || { docker logs --tail 15 "$NAME"; fail "https antwortet nicht (Code ${CODE:-keiner}). Bitte schick mir die Zeilen darüber."; }

echo
echo "Fertig. Der Wochenplan läuft unter:  https://$IP"
echo "Zertifikat für die iPhones:          http://$IP:$CERT_PORT"
echo "Gültig bis: $(openssl x509 -in "$DIR/tls/server.crt" -noout -enddate | cut -d= -f2)"
