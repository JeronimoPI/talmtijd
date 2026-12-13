# Talmtijd – Hardware testplan (Pi, Windows, Mac)

Vink elk punt af (☐ → ☑). Noteer bij een fout: platform, stap-nummer, wat je zag, en een foto/screenshot.
Log bij problemen: tab **Diagnose** → **Download** (stuur het logbestand mee).

## 0. Benodigdheden
- ☐ Raspberry Pi 4 of 5, Raspberry Pi OS 64-bit (Bookworm of nieuwer), HDMI-monitor, toetsenbord/muis
- ☐ Windows-laptop (x64) en/of Mac (Apple Silicon en/of Intel)
- ☐ Elgato Stream Deck (MK.2 / Mini / XL / Original) + USB-kabel (direct in de computer, geen passieve hub)
- ☐ Tweede apparaat (telefoon/tablet/laptop) op hetzelfde netwerk
- ☐ Optioneel: tweede monitor (voor de monitorkeuze van LIVE)
- ☐ Installers van GitHub Actions (workflow **Desktop installers** → artifacts):
  `Talmtijd-Windows` (Setup.exe), `Talmtijd-macOS-arm64` / `Talmtijd-macOS-x64` (.dmg), `Talmtijd-RaspberryPi-arm64` (.deb)
- ☐ Op Mac/Windows: **sluit de Elgato Stream Deck-software af** (die houdt het USB-apparaat bezet)

## 1. Raspberry Pi – installatie
1. ☐ Kopieer `talmtijd_<versie>_arm64.deb` naar de Pi (USB-stick of `scp`).
2. ☐ Terminal: `sudo apt install ./talmtijd_<versie>_arm64.deb` → eindigt zonder fouten en toont het adres `http://<ip>/`.
3. ☐ `systemctl status talmtijd` → **active (running)**.
4. ☐ `curl -s localhost:8001/api/health` → `"ok":true`.
5. ☐ Menu → Hulpprogramma's → **Talmtijd** staat erin met icoon.
6. ☐ Herstart de Pi (`sudo reboot`) → na het inloggen opent Talmtijd vanzelf schermvullend met de keuze **MASTER / SLAVE**.
7. ☐ Scherm gaat na 15 minuten niet op zwart/slaapstand; muisaanwijzer verdwijnt na stilstand.
8. ☐ Herstel na crash: `sudo systemctl kill talmtijd` → binnen ±5 s weer `active`; venster herstelt vanzelf.

## 2. Windows / Mac – installatie
1. ☐ Windows: Setup.exe starten → installeren → snelkoppeling **Talmtijd** start de app.
   Mac: .dmg openen → Talmtijd naar Programma's slepen → openen (eerste keer: rechtsklik → Open).
2. ☐ Het startscherm **MASTER / SLAVE** verschijnt.

## 3. Startscherm (op elk platform)
1. ☐ Kies **MASTER** zonder "Onthoud" → log in met de admin-pincode → beheerscherm opent (geen schermvullende klok).
2. ☐ App sluiten en opnieuw starten → startscherm verschijnt opnieuw.
3. ☐ Vink **Onthoud deze keuze** aan → MASTER → herstart app → gaat direct naar Master.
4. ☐ Instellingen → Lokaal scherm → **Opstartkeuze opnieuw tonen** → herstart → startscherm is terug.
5. ☐ (Tweede computer/Pi) kies **SLAVE** → scherm toont "wacht op goedkeuring" → op de Master: Schermen → goedkeuren + Master toewijzen → slave toont de klok.

## 4. Stream Deck via USB
1. ☐ Steek de Stream Deck in. (Pi: als hij al zat vóór de installatie: kabel 1× uit/in.)
2. ☐ Master → **Stream Deck** → methode **USB** → **FIND STREAM DECKS** → toestel verschijnt met model, serienummer en firmware. Header toont Stream Deck **verbonden**.
3. ☐ Knoppen tonen de tekst/kleuren uit de editor. Wijzig een knop in de editor → **Opslaan** → binnen 1 s zichtbaar op het toestel.
4. ☐ Kies een preset (bv. 1:00) met een knop → klok op Master toont 1:00.
5. ☐ START op het toestel → klok loopt; knop toont live de resterende tijd / status.
6. ☐ PAUSE / RESET werken; lang indrukken (indien ingesteld) voert de lange actie uit.
7. ☐ Helderheid wijzigen in de editor → toestel wordt lichter/donkerder.
8. ☐ Hotplug: kabel eruit tijdens lopende klok → header toont **niet verbonden**, klok loopt gewoon door. Kabel terug → binnen ±3 s verbonden en knoppen weer correct.
9. ☐ Zonder toestel: FIND STREAM DECKS meldt eerlijk "geen Stream Deck gevonden" (nooit "verbonden").

## 5. LIVE-modus (op elk platform)
1. ☐ Instellingen → **Lokaal scherm**: profiel "Lokaal Master-scherm", hoek = **Rechtsboven**, opslaan.
2. ☐ Profielen → "Lokaal Master-scherm": achtergrond, kleuren, waarschuwingsdrempel aanpassen → opslaan.
3. ☐ Klik **LIVE** (oranje, in de header) → het venster wordt schermvullend: geen titelbalk, menu's, taakbalk/dock of muisaanwijzer; clublogo + wedstrijdnaam in de hoek.
4. ☐ Schermen-teller in de header is **niet** met 1 gestegen (lokaal scherm telt niet mee).
5. ☐ Start de klok met de Stream Deck → LIVE-klok en een externe slave/browser lopen gelijk (verschil < 0,1 s op het oog).
6. ☐ Tweede apparaat: open `http://<ip-van-master>/admin` → inloggen → pauzeer/start → LIVE-scherm volgt zonder te onderbreken.
7. ☐ Stream Deck-knop **LIVE uit** → terug naar beheer, klok loopt ongewijzigd door.
8. ☐ Stream Deck-knop **LIVE aan/wissel** → LIVE vult het venster (echte OS-schermvullend kan alleen na een klik/toets op deze computer; in Pi-kioskmodus is het venster al schermvullend).
9. ☐ **ESC** → terug naar beheer, timerstand exact gelijk.
10. ☐ Eigen exit-toets (bv. F9) instellen → werkt. Verborgen gebaar: 3× tikken linksboven → terug; uitzetten → gebaar doet niets.
11. ☐ Vanaf het tweede apparaat: Instellingen → Lokaal scherm → LIVE (of de LIVE-knop) → melding "LIVE-opdracht verstuurd"; het Master-scherm schakelt.
12. ☐ Portretmonitor/portretprofiel → klok schaalt mee zonder afsnijden.

## 6. Monitorkeuze (alleen met 2 monitoren)
1. ☐ Instellingen → Lokaal scherm → **Monitoren opzoeken** → browser vraagt toestemming "vensters beheren" → **Toestaan** → beide monitoren staan in de lijst (★ = hoofdscherm).
2. ☐ Kies de tweede monitor → opslaan → **LIVE** → klok opent schermvullend op de tweede monitor; beheervenster blijft op de eerste.
3. ☐ ESC → LIVE sluit, beheer is gewoon bruikbaar.
4. ☐ Tweede monitor loskoppelen → LIVE opent op het huidige scherm (geen foutmelding).

## 7. Herstart en bewaren
1. ☐ App sluiten/herstarten → profiel, hoek, monitor, exit-toets, Stream Deck-layout bewaard.
2. ☐ Computer/Pi herstarten → idem.
3. ☐ Pi: nieuwere .deb installeren (`sudo apt install ./talmtijd_<nieuw>_arm64.deb`) → instellingen en schermen blijven bewaard.

## 8. Offline
1. ☐ Internet loskoppelen (router-WAN eruit of wifi zonder internet). Netwerk tussen apparaten blijft.
2. ☐ Herhaal stap 3 t/m 6 → alles werkt, ook schermregistratie, goedkeuren, toewijzen en QR-codes.
3. ☐ Pi zonder bekend netwerk opstarten → na 60 s eigen wifi **Atletiek-Timing** (of de naam uit Netwerk) → telefoon verbinden → `http://talmtijd.local/` of `http://192.168.10.100/` opent.

## 9. Verwijderen
1. ☐ Pi: `sudo apt remove talmtijd` → dienst stopt; data blijft in `/var/lib/talmtijd`. `sudo apt purge talmtijd` → alles weg.
2. ☐ Windows: Apps → Talmtijd → Verwijderen. Mac: Talmtijd uit Programma's naar de prullenbak.

## Resultaat
| Platform | Installatie | Startscherm | Stream Deck USB | LIVE | Monitorkeuze | Offline | Opmerkingen |
|---|---|---|---|---|---|---|---|
| Raspberry Pi 4 | ☐ | ☐ | ☐ | ☐ | – | ☐ | |
| Raspberry Pi 5 | ☐ | ☐ | ☐ | ☐ | – | ☐ | |
| Windows x64 | ☐ | ☐ | ☐ | ☐ | ☐ | ☐ | |
| macOS Apple Silicon | ☐ | ☐ | ☐ | ☐ | ☐ | ☐ | |
| macOS Intel | ☐ | ☐ | ☐ | ☐ | ☐ | ☐ | |
