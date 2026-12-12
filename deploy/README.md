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

## 7. Netwerk
Kabel, wifi, eigen access point of 4G/5G-router. Voor verbindingen via het mobiele netwerk: zet Master en schermen in hetzelfde VPN (WireGuard of Tailscale) en gebruik het VPN-IP van de Master als adres. (Uitgebreide VPN-handleiding: fase 2.)

## 8. Back-up
Instellingen → Back-up downloaden / Herstellen uit bestand (instellingen, profielen, schermnamen, Stream Deck-indeling).

## Fase 2 / 3 (nog niet gebouwd)
Meerdere Masters met automatische vindbaarheid, watchdog/diagnose, Windows/macOS-installers, geluid en GPIO, duurtest 12 uur, test met 20 schermen.
