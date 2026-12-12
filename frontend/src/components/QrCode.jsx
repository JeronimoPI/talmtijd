import { useEffect, useState } from "react";
import QRCode from "qrcode";

// QR code rendered in the browser (no external service, works offline)
export const QrCode = ({ value, size = 220, testId = "qr-code" }) => {
  const [src, setSrc] = useState("");
  useEffect(() => {
    if (!value) return;
    QRCode.toDataURL(value, { width: size, margin: 1, errorCorrectionLevel: "M", color: { dark: "#0B1528", light: "#FFFFFF" } })
      .then(setSrc).catch(() => setSrc(""));
  }, [value, size]);
  if (!src) return null;
  return <img data-testid={testId} src={src} width={size} height={size} alt={value} className="rounded-xl border-2 border-[#E2E8F0] bg-white" />;
};
