export const CATEGORY_LABELS = {
  threat_incitement: "Threat / incitement",
  communal_hate: "Communal hate",
  abusive: "Abusive",
  rumour_cue: "Rumour cues",
  scam_phishing: "Scam / phishing",
  misinformation: "Misinformation",
  ml_abusive: "ML: abusive",
  coordinated: "Coordinated",
  opsec: "OPSEC",
};

export const PLATFORM_COLORS = {
  youtube: "#F87171", telegram: "#38BDF8", bluesky: "#60A5FA", gdelt: "#34D399", rss: "#2DD4BF",
  hackernews: "#FBBF24", mastodon: "#A78BFA", instagram: "#F472B6", whatsapp_forward: "#4ADE80",
  facebook: "#818CF8", x: "#E5E7EB", web: "#94A3B8",
};

export const platformColor = (p) => PLATFORM_COLORS[p] || "#94A3B8";

export function fmtTime(v) {
  if (!v) return "—";
  const d = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(v) ? v : v + "Z");
  return d.toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

export const num = (n) => (n ?? 0).toLocaleString("en-IN");
export const short = (s, n = 140) => (s && s.length > n ? s.slice(0, n - 1) + "…" : s || "");
