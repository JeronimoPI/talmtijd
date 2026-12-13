const POS = {
  "top-left": "top-[3vmin] left-[3vmin]",
  "top-right": "top-[3vmin] right-[3vmin] flex-row-reverse text-right",
  "bottom-left": "bottom-[3vmin] left-[3vmin]",
  "bottom-right": "bottom-[3vmin] right-[3vmin] flex-row-reverse text-right",
};

// Club logo + event name badge on the LIVE screen
export const LiveCorner = ({ corner, logo, eventName }) => {
  if (!corner || corner === "off" || !POS[corner] || (!logo && !eventName)) return null;
  return (
    <div data-testid="live-corner" className={`absolute z-[101] pointer-events-none flex items-center gap-[1.6vmin] bg-black/55 backdrop-blur-md border-l-4 border-[#FF5E1A] px-[2vmin] py-[1.4vmin] tt-fade-in ${POS[corner]}`}>
      {logo && <img data-testid="live-corner-logo" src={logo} alt="" className="h-[7vmin] w-auto max-w-[18vmin] object-contain" />}
      {eventName && <span data-testid="live-corner-event" className="text-white font-black uppercase tracking-[0.14em] text-[3vmin] leading-none max-w-[40vw] truncate">{eventName}</span>}
    </div>
  );
};
