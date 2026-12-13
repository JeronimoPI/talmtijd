// Window Management API (Chromium/Edge): list monitors and fullscreen on a chosen one
export const canPickScreen = () => typeof window !== "undefined" && "getScreenDetails" in window;

export const screenKey = (s) => `${s.label || "Monitor"} · ${s.width}×${s.height} @ ${s.left},${s.top}`;

export const listScreens = async () => (await window.getScreenDetails()).screens;

export const enterFullscreen = async (wantKey) => {
  const el = document.documentElement;
  if (document.fullscreenElement || !el.requestFullscreen) return;
  let opts = {};
  if (wantKey && canPickScreen()) {
    try {
      const s = (await listScreens()).find((x) => screenKey(x) === wantKey);
      if (s) opts = { screen: s };
    } catch { /* no permission: current monitor */ }
  }
  el.requestFullscreen(opts).catch(() => {});  // needs a user gesture; else LIVE fills the window
};
