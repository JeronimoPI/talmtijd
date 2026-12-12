import { Switch } from "./ui/switch";

export const Field = ({ label, children, className = "" }) => (
  <label className={`block ${className}`}>
    <span className="tt-eyebrow">{label}</span>
    <div className="mt-1.5">{children}</div>
  </label>
);

export const ColorField = ({ label, value, onChange, testId }) => (
  <Field label={label}>
    <div className="flex items-center gap-2">
      <input type="color" data-testid={testId} value={value || "#000000"} onChange={(e) => onChange(e.target.value)} className="h-12 w-14 rounded-lg border-2 border-[#E2E8F0] cursor-pointer bg-white" />
      <input className="tt-input font-mono uppercase" value={value || ""} onChange={(e) => onChange(e.target.value)} />
    </div>
  </Field>
);

export const ToggleRow = ({ label, checked, onChange, testId }) => (
  <div className="flex items-center justify-between gap-3 py-2">
    <span className="text-sm font-semibold">{label}</span>
    <Switch data-testid={testId} checked={!!checked} onCheckedChange={onChange} className="data-[state=checked]:bg-[#FF5E1A]" />
  </div>
);

export const Select = ({ value, onChange, options, testId }) => (
  <select data-testid={testId} className="tt-input" value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
    {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
  </select>
);

export const Section = ({ title, children }) => (
  <div className="tt-card p-5">
    <div className="tt-h1 text-base mb-1">{title}</div>
    <div className="tt-rule mb-4" />
    {children}
  </div>
);
