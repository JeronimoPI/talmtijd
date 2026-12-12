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

## Implemented (2026-12-12) – v1.2.0
- Central Display Registry (`registry.py`): universal `/screen` page (name → UUID + secret token → pending standby with 6-char code), admin approval/reject/block/unblock/remove/rename/identify(+off), assignment to a Master with revision numbers, live reassignment/unassign, filters/search/bulk, Masters panel; remote Masters join via `/api/ws/master` + join key and stream state (registry relays, rebased to registry clock, no second engine). Old self-pairing `/display`, `/client-setup`, `/api/ws/display` replaced/redirected. Assignment persistence policy. Roles: admin PIN + optional operator PIN (clock only).
- Watchdog & remote reboot: Pi agent (`deploy/pi/talmtijd_agent.py`, heartbeat → kiosk restart → reboot), hardware watchdog, systemd notify watchdog for the server, master-side auto-recovery of silent/stalled screens, remote kiosk restart / reboot actions.
- Offline updates: `deploy/make_update_package.py`, Updates tab (upload + checksum validation, confirm, install, auto-rollback on failed health check, manual rollback, history); detached `updater.py`. E2E verified on a temp install (update, broken update auto-rollback, manual rollback).
- Log redaction of tokens/keys; DATA_DIR default outside code tree.
- Tested: iteration_3 backend 15/15 + remote-master scenario, frontend full acceptance flow.
- NOT verified on real hardware: Pi agent/reboot/hardware watchdog, desktop installers (Windows/macOS) not built.

## Implemented (2026-12-12) – Phase 2 part 1 (v1.1.0)
- Multi-Master discovery: UDP beacon (port 41234) per Master, peer list, `/api/discovery/masters`, duplicate-ID flag; client setup lists Masters + subnet scan; pairing by Master-ID with unpair/re-pair warning; display auto re-finds its paired Master on a new IP.
- Device role endpoint (`/api/device/role`, local or admin) controls beacon.
- Diagnostics tab: system/uptime/CPU/temp/mem/disk, DB, connections, Stream Deck, network peers, display health with issues, recent commands, live log viewer (filter/search/download); rotating log files.
- Desktop (Windows/macOS): JSON-file storage (`STORAGE=file`), launcher (app window / kiosk, autostart, reset role), PyInstaller spec, Inno Setup installer, macOS .app/.dmg script, GitHub Actions workflow. Launcher verified on Linux; installers NOT built/tested here.
- Tested: iteration_2 backend 27/27, frontend all flows pass; follow-up i18n/role fixes applied.

## Backlog
- P1 (Phase 2 remaining): watchdog, remote reboot via local agent, updates with rollback/offline package, VPN guide.
- P2 (Phase 3): sound + GPIO, 12h soak, 20-display test, measured sync report on real hardware.
- Hardware-dependent parts (Stream Deck, kiosk, Pi scripts) not validated on hardware yet.
