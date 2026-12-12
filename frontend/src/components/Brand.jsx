import { useI18n } from "../lib/i18n";

export const SpeedLines = ({ className = "" }) => (
  <svg className={`pointer-events-none ${className}`} viewBox="0 0 400 120" preserveAspectRatio="none" aria-hidden>
    <path d="M0 110 C 120 100, 240 60, 400 6" stroke="#FF5E1A" strokeWidth="3" fill="none" />
    <path d="M40 118 C 160 108, 270 74, 400 30" stroke="#FF5E1A" strokeWidth="1.5" fill="none" opacity="0.6" />
    <path d="M90 120 C 200 114, 300 90, 400 56" stroke="#FF5E1A" strokeWidth="1" fill="none" opacity="0.35" />
  </svg>
);

export const Logo = ({ className = "h-10" }) => (
  <img src="/logo.png" alt="Atletiek Events" className={`${className} w-auto object-contain`} data-testid="brand-logo" />
);

export const LangToggle = ({ dark = false }) => {
  const { lang, setLang } = useI18n();
  return (
    <div className={`inline-flex rounded-full p-1 ${dark ? "bg-white/10" : "bg-[#0B1528]/5"}`} data-testid="language-toggle-button">
      {["nl", "en"].map((l) => (
        <button
          key={l}
          data-testid={`language-${l}-button`}
          onClick={() => setLang(l)}
          className={`px-3 py-1.5 rounded-full text-xs font-bold tracking-[0.2em] uppercase transition-colors ${
            lang === l ? "bg-[#FF5E1A] text-white" : dark ? "text-white/70" : "text-[#0B1528]/70"
          }`}
        >
          {l}
        </button>
      ))}
    </div>
  );
};

export const Eyebrow = ({ children, className = "" }) => (
  <div className={`tt-eyebrow ${className}`}>{children}</div>
);
