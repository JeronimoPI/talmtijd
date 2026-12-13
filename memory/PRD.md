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

## Implemented (2026-12-12) – v1.2 additions
- Direct fallback Master→screen: registry gives screens assigned to a REMOTE Master `direct:{url, key}` (key = HMAC(join key, sid|mid|rev)); registry sends each remote Master an allowlist `{sid: rev}` (persisted in Master db `settings.direct_allow`); screen switches to `/api/ws/direct` after ~3 s of registry loss / no relayed state, reverts automatically; reassign/unassign → `revoked`. Screen caches last screen/config in localStorage so it can run on cached data after a reboot during outage. Needs PUBLIC_URL on the extra Master (install.sh sets it) and http reachability. No fallback for screens on the registry's own Master.
- Display groups: `screen_groups` collection, CRUD + `/api/registry/groups/{gid}/action` (assign/unassign/blackout/show/identify/approve); per-screen blackout; Groups panel + group column + bulk set-group in Schermen tab.
- Tested: iteration_4 (backend 9/9 new pytest `tests/test_groups_direct.py`, real registry-outage test, frontend flows). Browser-level direct fallback not testable in preview (Master 02 only on pod localhost).
- Laptop installers: GitHub workflow exists but NOT run (needs repo via Save to GitHub); real Windows/Mac testing must be done by the user.

## Implemented (2026-12-12) – offline/network, operator groups, deck groups, layout, livestream
- Operator PIN: GET groups (id,name,count,online,blackout only) + group blackout/show; everything else admin (403). Control page group toggle card.
- Stream Deck actions group_blackout_toggle / group_blackout / group_show (value = group id; key red when group black); also via POST /api/timer/command {command, group_id}.
- Offline: `deploy/offline_assets.py` strips CDN/fonts/analytics from build index.html and fails the build on external runtime assets (wired into install.sh, build_windows.ps1, build_macos.sh, make_update_package.py). Fonts via @fontsource, QR via local `qrcode` lib. Master clock `now_ms` monotonic-based (wrong Pi date irrelevant).
- Network tab (`network.py`, `/api/network/*`): modes existing / own AP (SSID, password, IP, netmask, DHCP range, channel, interface; validation incl. subnet conflict) / remote WireGuard (.conf upload); fallback AP after 60 s (`talmtijd-netfallback.service`); root helper `deploy/pi/talmtijd-net` (nmcli) via sudoers; port 80→8001 nft redirect (`talmtijd-port80`), `talmtijd.local` via avahi (`talmtijd-mdns`, registry Master only); `/admin` → /master. Apply only on installed Pi (preview: save/validate only). NOT tested on real Pi.
- CI (v2, 2026-12-13): no Homebrew; hidapi 0.14.0 built with preinstalled CMake (fallback cmake wheel) per arch, cached (actions/cache), pip/yarn caches, step timeouts, bundle dependency check (otool), dmg startup selftest (`Talmtijd --selftest`, launcher sets DYLD_FALLBACK_LIBRARY_PATH for bundled libhidapi). Not yet run on GitHub.
- CI: macOS matrix macos-15 (arm64) + macos-15-intel (x86_64), arch verified with lipo, artifacts Talmtijd-macOS-<arch>.dmg. NOT pushed/run (needs Save to GitHub + GitHub connection).
- Profiles: custom layout mode (x/y/size per element: time, title, event, logo, club logo, progress + width) in `lib/layout.js`/`LayoutEditor.jsx`; smooth rAF progress bar (`ProgressBar.jsx`); transparent background + text shadow (seed profile `livestream`, OBS URL /screen?name=Livestream), body transparent on /screen.
- Tests: iterations 5–8 all pass (tests/test_offline_network_groups.py etc.).
- Drag-in-preview (custom layout: pointer drag with grab offset, centre snapping guides, select + −/+ size, arrow nudge incl. rotated portrait) and Livestream styles (box_enabled/color/opacity/radius/text_too/border; 5 presets glass/orange/white/scoreboard/minimal in StreamStyles.jsx; local sample image public/stream-sample.jpg). Iterations 9–10 pass.

## Implemented (2026-12-12) – Phase 2 part 1 (v1.1.0)
- Multi-Master discovery: UDP beacon (port 41234) per Master, peer list, `/api/discovery/masters`, duplicate-ID flag; client setup lists Masters + subnet scan; pairing by Master-ID with unpair/re-pair warning; display auto re-finds its paired Master on a new IP.
- Device role endpoint (`/api/device/role`, local or admin) controls beacon.
- Diagnostics tab: system/uptime/CPU/temp/mem/disk, DB, connections, Stream Deck, network peers, display health with issues, recent commands, live log viewer (filter/search/download); rotating log files.
- Desktop (Windows/macOS): JSON-file storage (`STORAGE=file`), launcher (app window / kiosk, autostart, reset role), PyInstaller spec, Inno Setup installer, macOS .app/.dmg script, GitHub Actions workflow. Launcher verified on Linux; installers NOT built/tested here.
- Tested: iteration_2 backend 27/27, frontend all flows pass; follow-up i18n/role fixes applied.

## Backlog
- P1: run desktop-installers workflow on GitHub + test Setup.exe/.dmg on real laptops; VPN guide; operator access to group blackout (currently admin only).
- P2 (Phase 3): sound + GPIO, 12h soak, 20-display test, measured sync report on real hardware.
- Hardware-dependent parts (Stream Deck, kiosk, Pi scripts) not validated on hardware yet.

## 2026-12-13 – Raspberry Pi .deb + startup screen + local LIVE mode
- Feature 2 (all platforms): startup MASTER/SLAVE screen with "remember choice" (reset in Instellingen → Lokaal scherm); launcher always opens "/" (Slave → /screen). Orange LIVE button in Master header: the current window becomes a fullscreen countdown (LiveView.jsx reusing CountdownView) with built-in, undeletable profile "Lokaal Master-scherm" (id `local`) or a chosen profile; not registered/counted. Exit: ESC, custom key, Stream Deck live_exit/live_toggle, hidden 3-tap top-left (can be disabled), remote admin `POST /api/local-display/live`. Socket msg `local_live` only acts on localhost windows. Settings: live_touch_exit, live_autostart, live_exit_key, live_hide_cursor, local_profile_id.
- Stream Deck page: connection panel (USB / Hub / Elgato plugin / Companion Satellite), FIND STREAM DECKS, honest diagnosis, plugin download, Satellite toggle; key actions LIVE aan/uit/wissel.
- Feature 1: `deploy/pi/build_deb.sh` → talmtijd_<ver>_arm64.deb (bundled aarch64 cp311 wheels, offline venv in postinst, systemd units, udev, desktop launcher + autostart, /etc/default/talmtijd). CI job `raspberry-pi` + Windows selftest + tag release job.
- Tests: iteration_11/12 pass. NOT verified: real Pi 4/5 install, real Stream Deck hardware, GitHub Actions run (connector write failed earlier), OS-level fullscreen when LIVE is triggered by Stream Deck (no user gesture → fills window; kiosk mode is already fullscreen), monitor selection (uses the monitor the window is on).

## 2026-12-13 – Hardware test plan, LIVE monitor choice, LIVE corner badge
- `docs/HARDWARE_TEST.md`: step-by-step checklist (Pi .deb install, startup screen, Stream Deck USB incl. hotplug, LIVE, monitor choice, persistence, offline, uninstall) + results table.
- LIVE monitor choice: Settings → Lokaal scherm → "Monitoren opzoeken" (Window Management API, Chromium/Edge; permission prompt once) → `live_screen`; LIVE does requestFullscreen({screen}). Empty/unsupported/unplugged = current monitor.
- LIVE corner badge: `live_corner` off|top-left|top-right|bottom-left|bottom-right; profile club logo (fallback logo) + event name; clock's own event label hidden when the badge is on. Toasts dismissed when entering LIVE.
- Tests: iteration_13 pass (overlap fix verified by screenshot). Real 2-monitor behaviour unverified (headless).

## 2026-12-13 – Reproducible installer builds (macOS Intel fix) – IN PROGRESS (awaiting GitHub run)
- Root cause (run 49108153304, commit 59c41374, main): build_macos.sh never had -DCMAKE_POLICY_VERSION_MINIMUM=3.5 → hidapi 0.14 configure fails on CMake 4.x (both macOS jobs). Pi job: PIL missing on host. Windows job: success.
- Fixes: policy flag + printed configure cmd + pinned cmake==3.31.6 wheel fallback; hidapi cache key v2 + minos check on cache; python.org 3.11.9 universal2 pkg (sha256 verified, macOS 10.9+) instead of setup-python on macOS; exact pins deploy/desktop/requirements/{runtime,build,constraints}.txt (same as backend); wheels downloaded for the target tag (macosx_10_15_x86_64 / macosx_11_0_arm64); uvicorn without [standard] → launcher http=h11, ws=websockets, loop=asyncio; spec excludes httptools/uvloop/watchfiles; LSMinimumSystemVersion; Mach-O arch/minos/external-dep scan; lockfile copy deploy/locks/frontend-yarn-lock.txt (platform never commits frontend/yarn.lock) + deploy/desktop/lockfile.sh; Pi: pins, cp311+cp313 wheels, python3 (<< 3.14), Pillow install + preflight; preflight + failure log artifacts; shell: bash (pipefail) on tee steps; SPA fallback 404 when index.html missing + path-traversal guard.
- Tests: iteration_14 (Linux-side) pass. Next: user Save to GitHub → trigger "Desktop installers" via GitHub connector (workflow_dispatch, ref main) → read jobs.
