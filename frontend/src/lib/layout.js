// Custom element layout for display profiles. Positions are % of the screen (element centre), sizes % of screen height.
export const ELEMENTS = ["time", "title", "event", "logo", "club_logo", "progress"];

export const LAYOUT_DEFAULTS = {
  time: { x: 50, y: 56, size: 62 },
  title: { x: 50, y: 9, size: 7 },
  event: { x: 50, y: 17, size: 4.5 },
  logo: { x: 9, y: 11, size: 13 },
  club_logo: { x: 91, y: 11, size: 13 },
  progress: { x: 50, y: 94, size: 2, width: 90 },
};

export const layoutOf = (p) => Object.fromEntries(ELEMENTS.map((k) => [k, { ...LAYOUT_DEFAULTS[k], ...((p.layout || {})[k] || {}) }]));
