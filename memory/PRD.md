# Talmtijd – PRD

## Original problem statement
"Talmtijd" – standalone countdown system for athletics technical events (long/triple/high jump, pole vault, shot, discus, hammer, javelin). One Master (touchscreen/phone/Elgato Stream Deck) drives multiple synced displays, offline. Brand: Atletiek Events vzw (navy + orange). Full approved plan: phases 1–3 (see chat).

## Architecture
- Backend FastAPI (`/app/backend/server.py`): in-memory Timer (monotonic), MongoDB for settings/profiles/displays/sessions/streamdeck layouts, WS `/api/ws/display` (ping/pong clock sync, state, config, actions) and `/api/ws/control`, REST under `/api`, OpenAPI at `/api/docs`. Auth: PIN → bearer token, or `X-API-Key`. `streamdeck_service.py`: python-elgato-streamdeck thread (hot-plug, brightness, dynamic key rendering, long press, pages). Optional `STATIC_DIR` serves built frontend (Pi).
- Frontend React: `/` role choice, `/client-setup`, `/display` (fullscreen countdown, min-RTT offset, sync-loss modes, master-ID lock), `/login` PIN pad, `/master` (Bediening, Schermen, Profielen, Stream Deck, Instellingen). NL/EN i18n. Fonts bundled locally (@fontsource).
- Deploy: `/app/deploy/pi/` install/update/uninstall, kiosk, systemd, udev; `/app/deploy/README.md` (NL manual).

## Implemented (2026-12-12) – Phase 1 MVP
- All commands, presets CRUD/reorder, custom time, +/- time, blackout/show, safe stop after restart, never negative.
- Synced displays with warning colours, blink, yellow flag, end behaviour, progress, logos, portrait rotation, auto-scaling.
- Display management (auto register, telemetry, rename, profile, enable, blackout, identify, refresh/restart, delete).
- Profile editor with live preview at multiple resolutions; 6 seeded profiles.
- Stream Deck editor (Mini/MK.2/XL, pages, actions, long press, colours, icons, brightness, export/import).
- Settings: names/event, language, sync-loss mode, PIN change (other sessions revoked), login lockout, API key, backup/restore, change role.
- Tested: iteration_1 backend 18/18, frontend all flows pass.

## Backlog
- P1 (Phase 2): multiple Masters discovery (mDNS), watchdog/diagnostics, log rotation, remote reboot via local agent, updates with rollback, Windows/macOS installers, VPN guide.
- P2 (Phase 3): sound + GPIO, 12h soak, 20-display test, measured sync report on real hardware.
- Hardware-dependent parts (Stream Deck, kiosk, Pi scripts) not validated on hardware yet.
