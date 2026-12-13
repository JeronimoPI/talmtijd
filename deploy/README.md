# Talmtijd – handleiding (basis)

Countdown-systeem voor atletiek technische nummers. Eén **Master** stuurt de klok aan, meerdere **Clients** (schermen) tonen dezelfde tijd. Werkt volledig zonder internet op een lokaal netwerk.

> **Belangrijk:** Stream Deck-, kiosk- en Raspberry Pi-functies zijn gebouwd maar **moeten op echte hardware worden getest** voordat ze in een wedstrijd worden gebruikt. Tijden en waarschuwingen zijn vrij instelbaar en niet automatisch conform officiële reglementen.

## 1. Installatie op Raspberry Pi (Pi 4 / Pi 5, Raspberry Pi OS 64-bit)
```bash
# Kopieer het pakket naar de Pi, daarna:
cd talmtijd/deploy/pi
sudo ./install.sh --role master                                   # Master
sudo ./install.sh --role client --master http://192.168.1.10:8001 --name "Scherm 1"   # Client
sudo reboot
```
- Master: backend + beheerscherm op poort **8001**, MongoDB in Docker (Pi 4: mongo 4.4, Pi 5: mongo 7), Stream Deck USB-rechten (udev), systemd-service met automatische herstart.
- Client: Chromium in kioskmodus, schermvullend, zonder muisaanwijzer, start automatisch na opstarten.
- Bijwerken: `sudo ./update.sh` · Verwijderen: `sudo ./uninstall.sh` (met `--purge` ook instellingen/database).

## 2. Eerste gebruik
1. Open de Master (`http://<ip-master>:8001`). Kies **Master** → pincode **1234** (wijzig direct via Instellingen → Pincode wijzigen).
2. Stel naam van de Master, het nummer, standaardtijden, profielen en Stream Deck-knoppen in.
3. Op een scherm: kies **Client**, vul naam en adres van de Master in, **Verbinding testen**, **Opslaan en starten**.
   - Terug naar de schermset-up: 5× snel tikken linksboven, of `Ctrl+Shift+S`. `F` = schermvullend.
   - Een scherm onthoudt het ID van zijn Master en weigert een andere Master (melding "Verkeerde Master").

## 3. Bediening
| Commando | Werking |
|---|---|
| Tijd kiezen | Zet de klok op die tijd, start niet (tenzij "Tijd kiezen start de klok" aan staat) |
| Start | Start vanaf de gekozen tijd, of hervat bij pauze |
| Pauze / Hervat | Pauzeert / loopt verder |
| Stop | Stopt en houdt de getoonde tijd vast; Start begint opnieuw vanaf de gekozen tijd |
| Reset | Terug naar de gekozen tijd, gestopt |
| Herstart | Terug naar de gekozen tijd en direct starten |
| +/– | Tijd erbij of eraf (nooit onder 0) |
| Zwart scherm / Scherm tonen | Alle schermen van deze Master zwart / weer tonen |

Na een onverwachte herstart van de Master staat de klok altijd op **stop** op de laatst gekozen tijd.

## 4. Synchronisatie
- De Master is de enige tijdsbron. Elk scherm meet continu de vertraging (ping/pong) en berekent de klokafwijking met het snelste meetmoment; de resterende tijd wordt lokaal berekend.
- Schermbeheer toont per scherm de vertraging en de sync-nauwkeurigheid (± ms). Doel op LAN: onderling < 100 ms — **nog te meten op echte hardware**.
- Bij verbindingsverlies (instelbaar): max. *n* seconden doorlopen en dan "Synchronisatie verloren" (standaard 5 s), doorlopen tot nul, bevriezen, doorlopen met waarschuwing, of zwart scherm.

## 5. Stream Deck
- Ondersteunt Mini (6), MK.2 (15) en XL (32) via USB op de Master, zonder Elgato-software. In- en uitpluggen wordt automatisch herkend.
- Editor: per knop actie, waarde, label, icoon, kleuren, lange druk, meerdere pagina's, helderheid, export/import (JSON).
- Acties: `toggle, start, pause, resume, stop, reset, restart, select (s), adjust (±s), blackout, show, blackout_toggle, timer_display, status_displays, page_next, page_prev, page_goto`.

## 6. API (wedstrijdsoftware, scoreborden)
- Documentatie: `http://<master>:8001/api/docs` (OpenAPI: `/api/openapi.json`).
- Lezen: `GET /api/state` (publiek). Wijzigen: header `X-API-Key: <sleutel uit Instellingen>`.
```bash
curl -X POST http://<master>:8001/api/timer/command -H "X-API-Key: KEY" -H "Content-Type: application/json" -d '{"command":"select","seconds":60}'
```
- WebSocket: `ws://<master>:8001/api/ws/display?display_id=<id>` (schermen) en `/api/ws/control?token=<token>` (beheer).

## 6b. Centraal schermregister (vanaf v1.2)
Schermen kiezen nooit zelf een Master. Registratie, goedkeuring en toewijzing zijn drie aparte stappen.
1. Open op elk apparaat **`http://<register>:8001/screen`** (geen installatie nodig). Vul een herkenbare naam in (bv. *Tablet PCO001*). Het apparaat maakt een eigen UUID + geheime sleutel aan en meldt zich aan → standby-scherm met naam en 6-tekens identificatiecode.
2. Beheerder → **Schermen** → **SCHERMEN ZOEKEN** → aanvraag *Goedkeuren* (of afwijzen/blokkeren). Goedgekeurd ≠ toegewezen: het scherm blijft op standby.
3. Kies in de kolom *Master* de gewenste Master → het scherm schakelt automatisch naar de countdown. Wijzigen of ontkoppelen kan live; revisienummers voorkomen verouderde data.
- Filters (nieuw, in afwachting, goedgekeurd, beschikbaar, toegewezen, online, offline, geblokkeerd), zoeken op naam/ID/IP, bulkacties, identificeren (gekleurd scherm met naam + code, stoppen met ✕).
- Identiteit blijft bewaard na verversen, herstart, reboot en IP-wissel (browseropslag; op de Pi in het vaste Chromium-profiel). Naam/UUID kopiëren is niet genoeg: zonder geheime sleutel wordt het een nieuwe aanvraag. Browseropslag gewist → opnieuw aanmelden en goedkeuren.
- Instellingen → *Toewijzing na herstart*: laatste Master onthouden (standaard), terug naar pool, handmatig opnieuw toewijzen, opnieuw goedkeuren.
- **Meerdere Masters**: één Master is het register (meestal Master 01). Op elke extra Master: `sudo ./install.sh --role master --registry http://<register>:8001 --join-key <sleutel uit Instellingen>`. De extra Master houdt zijn eigen klok; het register stuurt de tijd door naar de toegewezen schermen (geen tweede klok in het register).
- Rollen: **admin**-pincode (alles) en optionele **bediener**-pincode (alleen klok).
- **Reserveverbinding (vanaf v1.2)**: valt het register uit (of verliest het register de verbinding met een extra Master), dan schakelen schermen die aan een *extra* Master zijn toegewezen na ± 3 s automatisch over op een directe verbinding met die Master en blijven de tijd tonen. Het register geeft per toewijzing een eigen sleutel mee (wijzigt bij elke nieuwe toewijzing) en vertelt de Master welke schermen mogen verbinden; die lijst bewaart de Master ook na een herstart. Wordt het scherm intussen anders toegewezen of ontkoppeld, dan weigert de Master het meteen. Komt het register terug, dan schakelt het scherm vanzelf terug. Voorwaarden: de extra Master heeft `PUBLIC_URL` (install.sh zet die automatisch op `http://<eerste IP>:8001`, of `--public-url`) en het scherm kan dat adres bereiken; open `/screen` via http (een https-pagina mag geen http-Master openen). Schermen die aan de Master *met* het register zijn toegewezen hebben geen reserve: valt dat apparaat uit, dan valt ook die klok uit.
- **Schermgroepen**: maak in *Schermen → Schermgroepen* groepen (bv. *Jury verspringen*), kies per scherm de groep (of in bulk). Met één tik: hele groep aan een Master toewijzen of ontkoppelen, zwart maken/tonen, goedkeuren of identificeren. Zwart per scherm kan ook (oogje in de tabel); dat staat los van *Zwart scherm* op de Master.
- Over VPN/4G: schermen hebben alleen een uitgaande verbinding naar het register nodig.

## 6c. Volledig offline en netwerkmodi (vanaf v1.2)
Alles draait lokaal: klok, register, `/screen`, SCHERMEN ZOEKEN, goedkeuren/toewijzen, synchronisatie, Stream Deck, beheer-login, opslag en QR-code. Geen CDN, Google Fonts, analytics, cloud-login of internet-NTP nodig (`deploy/offline_assets.py` controleert elke build en breekt de build af bij een externe bron).
- Adressen: **`http://<Master-IP>/screen`** (schermen) en **`http://<Master-IP>/admin`** (beheer); poort 80 wordt lokaal doorgestuurd naar 8001 (`:8001` blijft werken). De register-Master is ook bereikbaar als **`http://talmtijd.local/screen`** (mDNS; werkt niet op elk apparaat – gebruik dan het IP).
- Tabblad **Netwerk**: modus, IP Master/register, ethernet, wifi, access point, verbonden schermen + vertraging, internet (alleen informatief), aanmeld-URL met lokaal gemaakte QR-code.
- **Modus 1 – Bestaand netwerk**: ethernet (DHCP of vast IP) en/of wifi van de locatie.
- **Modus 2 – Eigen wifi**: de Pi maakt een access point (standaard SSID *Atletiek-Timing*, IP 192.168.10.100/24, DHCP 192.168.10.110–250, kanaal 6, wachtwoord willekeurig bij installatie – zichtbaar in het tabblad). DHCP alleen op de wifi-adapter; een subnet dat botst met een ander netwerk wordt geweigerd.
- **Automatische terugval**: vindt de Pi bij het opstarten na 60 s geen netwerk, dan start hij zijn eigen wifi (uit te zetten).
- **Modus 3 – Op afstand**: gerouteerd netwerk of 4G/5G met **WireGuard** (.conf uploaden in het tabblad).
- Toepassen gebeurt via NetworkManager (`/opt/talmtijd/bin/talmtijd-net`, alleen dit script mag via sudo). Op laptops/preview kan alleen worden opgeslagen.
- Tijd: de klok van de Master is monotoon; schermen synchroniseren rechtstreeks met de Master. Een verkeerde of verspringende systeemdatum op de Pi heeft geen invloed op de countdown.

## 7. Netwerk
Kabel, wifi, eigen access point of 4G/5G-router. Voor verbindingen via het mobiele netwerk: zet Master en schermen in hetzelfde VPN (WireGuard of Tailscale) en gebruik het VPN-IP van de Master als adres. Let op: automatisch vinden (UDP-broadcast) werkt meestal níet over VPN; vul dan het VPN-adres handmatig in.

### Meerdere Masters en automatisch vinden
- Elke Master heeft een eigen **Master-ID** (Instellingen) en zendt elke 2 s een UDP-baken uit op poort **41234** (naam, nummer, ID, poort). Masters zien elkaar (Diagnose → Andere Masters); een dubbele ID wordt gemarkeerd.
- Schermset-up → **Masters op het netwerk**: kies de juiste Master (naam + nummer + ID). Het scherm wordt aan dat Master-ID gekoppeld en weigert daarna andere Masters ("Verkeerde Master"). Ontkoppelen kan in de schermset-up.
- Wordt de Master onbereikbaar, dan zoekt het scherm elke 10 s naar hetzelfde Master-ID (bv. nieuw IP via DHCP) en verbindt automatisch opnieuw.
- Een browser kan zelf geen UDP ontvangen. Vinden werkt daarom via (a) de lokale Talmtijd-server op laptops (desktop-app), (b) elke bereikbare Master (die kent de andere Masters), of (c) **Netwerk scannen** (subnet, bv. 192.168.1.1–254).
- Firewall: TCP 8001 en UDP 41234 openzetten (de Windows-installer doet dit optioneel).

## 7b. Diagnose
Beheerscherm → **Diagnose** (ververst elke 2 s): versie, uptime, CPU, temperatuur, geheugen, opslag, database, verbindingen, Stream Deck, netwerk/andere Masters, gezondheid per scherm (offline, sync > 100 ms, trage verbinding, geen recent contact), recente commando's en een live logboek (filter, zoeken, downloaden). Logbestanden roteren automatisch (5 × 2 MB) in `logs/`.

## 7c. Windows en macOS (laptops)
De desktop-app bevat Master én Client, zonder MongoDB (gegevens in één JSON-bestand) en zonder internet.
- **Windows**: `Talmtijd-Setup.exe` → installeren (optioneel: bureaubladicoon, automatisch starten, firewallregels). Data: `%APPDATA%\Talmtijd`.
- **macOS**: `Talmtijd-macOS-arm64.dmg` (Apple Silicon) of `Talmtijd-macOS-x86_64.dmg` (Intel) → sleep naar Programma's. Niet-ondertekend: eerste keer rechtsklik → Open. Data: `~/Library/Application Support/Talmtijd`.
- Bij eerste start kies je Master of Client in het venster. Master opent als app-venster; Client start daarna altijd schermvullend (kiosk). Rol opnieuw kiezen: snelkoppeling "rol opnieuw kiezen" of `Talmtijd --reset-role`.
- Opties: `--kiosk`, `--no-browser`, `--port 8001`, `--install-autostart`, `--remove-autostart`.
- Bouwen (GitHub Actions, gratis runners): Windows + macOS Apple Silicon (`macos-15`) + macOS Intel (`macos-15-intel`). Op macOS wordt hidapi in enkele seconden gebouwd met de al aanwezige CMake (geen Homebrew; anders de kant-en-klare `cmake`-wheel) en per architectuur gecachet. De build controleert de architectuur, dat alle meegeleverde bibliotheken in de app zitten, en start de app uit de dmg (`Talmtijd --selftest`: hidapi laadt + server gezond). Eindgebruikers hoeven niets te installeren.
- Vereist Google Chrome of Microsoft Edge (Edge staat standaard op Windows). Stream Deck via USB werkt zonder Elgato-software (hidapi wordt meegeleverd). Sluit de Elgato-app af als die het apparaat bezet houdt.
- **Bouwen**: GitHub Actions-workflow `.github/workflows/desktop-installers.yml` (handmatig starten of tag `v*`) levert beide installers; lokaal met `deploy/desktop/build_windows.ps1` of `deploy/desktop/build_macos.sh`.

## 8. Back-up
Instellingen → Back-up downloaden / Herstellen uit bestand (instellingen, profielen, schermnamen, Stream Deck-indeling).

## Fase 2 / 3 (nog niet gebouwd)
Watchdog, herstarten op afstand via lokale agent, updates met rollback, geluid en GPIO, duurtest 12 uur, test met 20 schermen.

## Raspberry Pi installer (.deb, Raspberry Pi OS 64-bit, Pi 4 / Pi 5)
- Build: `bash deploy/pi/build_deb.sh` → `dist/talmtijd_<version>_arm64.deb` (CI job `raspberry-pi`, artifact `Talmtijd-RaspberryPi-arm64`).
- Install (offline OK): `sudo apt install ./talmtijd_<version>_arm64.deb` — dependencies come from Raspberry Pi OS; Python packages are installed from bundled aarch64 wheels (no compiling, no internet for the app itself).
- Installs: backend + frontend in `/opt/talmtijd`, data in `/var/lib/talmtijd` (kept on update/remove; removed on `apt purge`), systemd `talmtijd.service` (auto start + restart on failure), watchdog, network fallback, mDNS, port 80, Stream Deck udev rule (no root needed), desktop launcher + autostart.
- Autostart window: `/etc/default/talmtijd` → `AUTOSTART=1|0`. Screen blanking off + hidden cursor are handled by `kiosk.sh`.
- Update: install a newer .deb (or the built-in update function). Uninstall: `sudo apt remove talmtijd` (`purge` also deletes data).
- Stream Deck: plug in after install (or reconnect once) so the udev rule applies.

## Startup screen and LIVE mode (all platforms)
- Start: choose MASTER or SLAVE; "Onthoud deze keuze" skips the screen next time. Instellingen → Lokaal scherm → "Opstartkeuze opnieuw tonen" undoes it.
- LIVE (orange button in Master header): this window shows the countdown fullscreen with the "Lokaal Master-scherm" profile (or any chosen profile). It is not a registered display and is not counted.
- Exit: ESC, own key, Stream Deck action "LIVE uit/wissel", hidden tap (3× top-left corner, can be turned off), or remotely (admin) via Instellingen → Lokaal scherm / `POST /api/local-display/live {"mode":"on|off|toggle"}`.
- LIVE only changes the local view; timer, displays, Stream Deck, registry keep running.

## Reproducible builds
- Frontend: `deploy/locks/frontend-yarn-lock.txt` is the committed lockfile (copied to `frontend/yarn.lock` by `deploy/desktop/lockfile.sh`; builds use `--frozen-lockfile` and fail on mismatch). After changing frontend dependencies: `cp frontend/yarn.lock deploy/locks/frontend-yarn-lock.txt`.
- Python: `deploy/desktop/requirements/runtime.txt` (app), `build.txt` (PyInstaller), `constraints.txt` (every exact version). macOS wheels are selected for the minimum macOS (Intel 10.15, Apple Silicon 11.0). HTTP runs on h11 (no httptools/uvloop).
- macOS uses the python.org 3.11.9 universal2 Python (macOS 10.9+) so the bundled interpreter does not raise the minimum macOS.
