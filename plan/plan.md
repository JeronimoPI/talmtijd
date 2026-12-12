# Talmtijd – Countdown-timer voor atletiek technische nummers

Een zelfstandig countdown-systeem voor verspringen, hink-stap-springen, hoogspringen, polsstokhoogspringen, kogelstoten, discuswerpen, kogelslingeren en speerwerpen.
Eén Master stuurt de tijd aan (via touchscreen, telefoon of Elgato Stream Deck) en meerdere schermen tonen dezelfde countdown, gesynchroniseerd en zonder internet.

## Voor wie
- **Jury / tijdwaarnemer** bij het nummer: start, pauzeert en reset de tijd met de Stream Deck of het touchscreen.
- **Wedstrijdleiding / technisch beheerder**: richt Masters, schermen, profielen en Stream Deck-knoppen in voor de wedstrijddag.
- **Atleten en publiek**: lezen de tijd op grote schermen of LED-borden, ook van grote afstand.

## Belangrijkste functies en ervaring
**Eén pakket, twee rollen**
- Bij de eerste start kies je **Master** (bediening + server) of **Client** (alleen scherm). De keuze wordt onthouden en is later te wijzigen of opnieuw op te vragen.
- Start automatisch bij het opstarten; een Client opent direct schermvullend, zonder balken, muis of meldingen.

**Countdown**
- Standaardtijden: 15 s, 30 s, 45 s, 1:00, 1:30, 2:00, 3:00, 4:00, 5:00 en een eigen tijd. Toevoegen, wijzigen, sorteren en verwijderen kan.
- Commando's: start, pauze, hervatten, stop, reset, herstart, tijd instellen, tijd erbij/eraf, blackout, scherm tonen.
- Een tijd kiezen start de klok niet (tenzij ingeschakeld). Reset gaat terug naar de gekozen tijd. Bij nul stopt de klok, nooit negatieve tijd.
- Wedstrijdregels zijn niet ingebakken; alle tijden en waarschuwingen zijn in te stellen en worden niet als "officieel conform" gepresenteerd.

**Synchronisatie en storingen**
- De Master is altijd de enige bron van de juiste tijd. Schermen rekenen zelf de resterende tijd uit op basis van de klok van de Master en corrigeren steeds voor vertraging en afwijking (doel: onderling binnen 100 ms op een lokaal netwerk).
- Valt de verbinding weg, dan loopt een scherm standaard maximaal 5 seconden door en toont daarna duidelijk "synchronisatie verloren". Ander gedrag instelbaar: doorlopen tot nul, bevriezen, waarschuwing, zwart scherm.
- Na herverbinden direct de actuele stand. Na een onverwachte herstart van de Master staat de klok veilig op stop.

**Stream Deck (echte hardware via USB)**
- Ondersteunt Mini, MK.2 en XL; automatisch herkennen, in- en uitpluggen, helderheid.
- Knoppen tonen hun status (gekozen tijd, loopt, pauze, afgelopen, schermen verbonden/niet verbonden); één knop kan de resterende tijd tonen.
- **Grafische editor** in het beheerscherm: per knop actie, tijd, label, kleuren, icoon, korte en lange druk, meerdere pagina's, export en import.

**Beheerscherm (touchscreen, tablet, telefoon)**
- Groot voorbeeld van de klok, status, alle bedieningsknoppen, tijdknoppen, eigen tijd, +/– tijd, blackout, overzicht van schermen, Stream Deck- en netwerkstatus.
- Beveiligd met een **instelbare pincode**; schermen zelf kunnen de tijd nooit wijzigen.
- Wisselen tussen **Nederlands en Engels**.

**Schermontwerp en profielen**
- Editor voor achtergrond, tekstkleur, lettertype, grootte, dikte, uitlijning, marges, titel, naam van het nummer, club- en wedstrijdlogo, staand of liggend.
- Notaties: MM:SS, M:SS, SS, of seconden onder één minuut. Standaard: zwart met hoog contrast.
- Schaalt automatisch naar onder meer 1920×1080, 1280×720, 1920×360, 2560×720, 720×540 en eigen resoluties; geschikt voor LCD en LED-borden.
- Waarschuwingen: bijv. wit boven 15 s, geel vanaf 15 s, rood bij nul; optioneel knipperen (standaard uit), een gele-vlag-indicator en instelbaar gedrag bij nul.
- Meerdere profielen (atleet, jury, publiek, compact, LED-bord, staand) die je vanaf de Master per scherm toewijst.

**Schermbeheer**
- Elk scherm meldt zich automatisch aan. Je ziet naam, ID, IP, hostnaam, status, laatste contact, vertraging, synchronisatie-nauwkeurigheid, resolutie, oriëntatie, versie, temperatuur, uptime en verbindingstype.
- Acties: hernoemen, profiel toewijzen, aan/uit, blackout per scherm of alles, verversen, identificeren (naam groot op het scherm), herstarten, verwijderen. Doel: minimaal 20 schermen tegelijk.

**Meerdere Masters**
- Meerdere Masters naast elkaar (bijv. Master 01 – Verspringen, Master 02 – Kogelstoten), elk met eigen ID en klok. Een scherm volgt alleen zijn eigen Master; koppeling aan de verkeerde Master wordt voorkomen.

**Netwerk**
- Werkt via kabel, wifi, eigen access point, 4G/5G-modem of -router en VPN (WireGuard of Tailscale) voor verbindingen via het mobiele netwerk. Master handmatig op IP of automatisch vindbaar op het lokale netwerk.

**Koppelingen**
- Gedocumenteerde REST- en WebSocket-API (met OpenAPI-documentatie) voor wedstrijdsoftware en scoreborden; wijzigende commando's vereisen een API-sleutel.
- Voorbereid, standaard uit: geluid (waarschuwing, einde) via USB/HDMI, en GPIO voor waarschuwingslicht, zoemer en fysieke startknop (alleen met externe relais/scheiding).

**Platforms**
- Primair Raspberry Pi 4, Pi 5 (en Zero 2 W als scherm, na test) op Raspberry Pi OS 64-bit.
- Ook **Windows en macOS**: Master en Client draaien daar met hetzelfde pakket, inclusief Stream Deck via USB en schermvullende weergave. Geen cloud en geen Elgato-software nodig.

## Gebruikersflow
1. Installeren op de Pi (of Windows/Mac) en opstarten → keuze Master of Client.
2. **Master**: naam en nummer instellen, pincode kiezen, tijden en Stream Deck-knoppen inrichten.
3. **Client**: naam, adres van de Master (of automatisch vinden), verbinding testen, opslaan → opent schermvullend de countdown.
4. Op de wedstrijddag: Stream Deck of touchscreen → tijd kiezen → start. Alle schermen van die Master tonen dezelfde tijd met de waarschuwingskleuren.
5. Beheerder volgt de schermen in Schermbeheer, past profielen aan of zet schermen op zwart, zonder fysiek naar een scherm te lopen.

## UI/UX-gevoel
- Huisstijl van **Atletiek Events vzw**, gebaseerd op het geüploade logo (loper, atletiekbaan-bogen en wereldbol).
- Kleuren: **donker marineblauw** als hoofdkleur, **fel oranje** als accent (actieve knoppen, start, selectie), wit en lichtgrijs als ondersteuning.
- Typografie: zware, geometrische hoofdletters voor titels en de klok (zoals "ATLETIEK EVENTS"); een rustig lettertype met ruime letterafstand voor labels en subtitels (zoals "ENABLING ATHLETICS WORLDWIDE").
- Vormtaal: dynamische oranje snelheidslijnen en bogen als accent in kopteksten, opstartscherm en lege schermen; dunne oranje scheidingslijnen.
- Het logo staat in de kop van het beheerscherm, op het opstart-/keuzescherm en op het identificatiescherm. Op de countdown-schermen kan het aan of uit worden gezet per profiel.
- Bediening: licht beheerscherm in marineblauw/wit met oranje accenten. Countdown-schermen blijven standaard zwart met hoog contrast; logo en accentkleur zijn optioneel.
- Bediening: grote, duidelijke aanraakknoppen, bruikbaar met handschoenen en in de zon, status altijd in één oogopslag.
- Countdown-schermen: maximaal leesbaar, hoog contrast, geen afleiding.

## Fasen
**Fase 1 – MVP (wordt nu gebouwd)**
- Master met klok, tijden, alle commando's, beheerscherm met pincode, NL/EN.
- Gesynchroniseerde countdown-schermen met storingsgedrag, waarschuwingskleuren en display-editor met profielen.
- Schermbeheer (aanmelden, status, hernoemen, profiel, blackout, identificeren, verversen).
- Stream Deck-aansturing via USB plus de grafische knoppen-editor.
- REST/WebSocket-API met documentatie, back-up en herstel van instellingen.
- Installatiescripts voor Raspberry Pi (install/update/uninstall, autostart, kiosk, USB-rechten) en basisdocumentatie.

**Fase 2 – Robuustheid en uitbreiding**
- Meerdere Masters met koppelbeveiliging, automatisch vinden op het netwerk, VPN-handleiding.
- Watchdog, diagnosepagina, logrotatie, herstarten op afstand, updates met bevestiging, rollback en offline updatepakket.
- Windows- en macOS-installatie.
- Volledige documentatieset en handleidingen.

**Fase 3 – Randapparatuur en validatie**
- Geluid en GPIO (licht, zoemer, fysieke startknop).
- Duurtest van 12 uur, test met 20 schermen, gemeten synchronisatie-nauwkeurigheid op echte hardware, testrapport.

## Aannames
- De ontwikkelomgeving is een webserver zonder Raspberry Pi of Stream Deck. Stream Deck-, kiosk- en Pi-functies worden gebouwd en automatisch getest waar mogelijk, maar **moeten op echte hardware worden getest** voordat ze in een wedstrijd worden gebruikt. Er worden geen claims gedaan over hardware of synchronisatie zonder die test.
- In de online preview wordt de Stream Deck-status als "niet aangesloten" getoond; er komt geen nagebootste Stream Deck in de browser.
- Pincode: één gedeelde beheerpincode per Master, standaard ingesteld bij de eerste start en altijd te wijzigen.
- Schermen hebben alleen kijkrechten; wijzigen kan alleen via het beheerscherm met pincode, de Stream Deck of de API met sleutel.
- Het logo heeft een witte achtergrond. Op zwarte countdown-schermen staat het in een wit vlak, tenzij je later een versie met transparante achtergrond aanlevert.
- Het Atletiek Events-logo is het standaardlogo. Club- en wedstrijdlogo's kunnen per profiel worden toegevoegd.
- Logo's en lettertypen worden lokaal opgeslagen op de Master, zodat alles zonder internet werkt.
- Standaardtaal Nederlands, Engels te kiezen in het beheerscherm.
- De naam "Talmtijd" wordt gebruikt als productnaam.
