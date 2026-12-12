import axios from "axios";

export const BACKEND = process.env.REACT_APP_BACKEND_URL || window.location.origin;
export const TOKEN_KEY = "tt_token";
export const ROLE_KEY = "tt_role";
export const CLIENT_KEY = "tt_client";

export const api = axios.create({ baseURL: `${BACKEND}/api` });

api.interceptors.request.use((c) => {
  const t = localStorage.getItem(TOKEN_KEY);
  if (t) c.headers.Authorization = `Bearer ${t}`;
  return c;
});

api.interceptors.response.use(
  (r) => r,
  (e) => {
    if (e.response?.status === 401 && !e.config.url.includes("/auth/login")) {
      localStorage.removeItem(TOKEN_KEY);
      if (!window.location.pathname.startsWith("/login")) window.location.href = "/login";
    }
    return Promise.reject(e);
  },
);

export const wsUrl = (base, path) => base.replace(/\/$/, "").replace(/^http/, "ws") + path;

export const errMsg = (e) => e?.response?.data?.detail || e?.message || "Error";

export const assetUrl = (base, url) => (!url ? "" : url.startsWith("http") || url.startsWith("data:") ? url : `${base.replace(/\/$/, "")}${url}`);

export const loadClient = () => {
  try {
    return JSON.parse(localStorage.getItem(CLIENT_KEY)) || {};
  } catch {
    return {};
  }
};
export const saveClient = (c) => localStorage.setItem(CLIENT_KEY, JSON.stringify(c));
