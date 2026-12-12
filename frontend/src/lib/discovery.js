import axios from "axios";

const clean = (b) => b.replace(/\/$/, "");

export async function fetchMasters(base, timeout = 2500) {
  try {
    const { data } = await axios.get(`${clean(base)}/api/discovery/masters`, { timeout });
    return data.masters || [];
  } catch {
    return [];
  }
}

// Browser-side fallback: probe <prefix>.1-254 for a Talmtijd Master.
export async function scanSubnet(prefix, port, onFound, onProgress, signal) {
  const hosts = Array.from({ length: 254 }, (_, i) => `http://${prefix}.${i + 1}:${port}`);
  for (let i = 0; i < hosts.length; i += 32) {
    if (signal?.aborted) return;
    await Promise.all(hosts.slice(i, i + 32).map(async (url) => {
      try {
        const { data } = await axios.get(`${url}/api/info`, { timeout: 900 });
        if (data.app === "talmtijd" && data.device_role !== "client") onFound({ ...data, url, ip: url.split("//")[1].split(":")[0] });
      } catch {
        /* host not reachable */
      }
    }));
    onProgress?.(Math.min(100, Math.round(((i + 32) / 254) * 100)));
  }
}

export function mergeMasters(list) {
  const seen = new Map();
  list.forEach((m) => {
    const key = `${m.master_id}|${m.url}`;
    if (!seen.has(key)) seen.set(key, m);
  });
  const all = [...seen.values()];
  return all.map((m) => ({ ...m, duplicate_id: m.duplicate_id || new Set(all.filter((x) => x.master_id === m.master_id).map((x) => x.ip)).size > 1 }));
}

export function guessPrefix(addr) {
  const m = String(addr || "").match(/(\d+\.\d+\.\d+)\.\d+/);
  return m ? m[1] : "192.168.1";
}
