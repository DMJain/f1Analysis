// One drawn icon set (24px grid, 2px round stroke, currentColor) for both apps. Decorative unless given a label.
type P = { size?: number; label?: string; className?: string };

function Icon({ size = 18, label, className, children }: P & { children: React.ReactNode }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round"
      strokeLinejoin="round" className={className} role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      {children}
    </svg>
  );
}

export const ArrowRight = (p: P) => <Icon {...p}><path d="M5 12h14M13 6l6 6-6 6" /></Icon>;
export const ArrowLeft = (p: P) => <Icon {...p}><path d="M19 12H5M11 6l-6 6 6 6" /></Icon>;
export const ChevronDown = (p: P) => <Icon {...p}><path d="M6 9l6 6 6-6" /></Icon>;
export const Play = (p: P) => <Icon {...p}><path d="M7 5l11 7-11 7z" /></Icon>;
export const Pause = (p: P) => <Icon {...p}><path d="M9 5v14M15 5v14" /></Icon>;
export const Retry = (p: P) => <Icon {...p}><path d="M20 12a8 8 0 1 1-2.3-5.6M20 4v5h-5" /></Icon>;
export const Close = (p: P) => <Icon {...p}><path d="M6 6l12 12M18 6L6 18" /></Icon>;
export const Check = (p: P) => <Icon {...p}><path d="M5 12.5l4.5 4.5L19 7" /></Icon>;
export const Star = (p: P) => <Icon {...p}><path d="M12 3.5l2.6 5.3 5.8.8-4.2 4.1 1 5.8L12 16.8l-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z" /></Icon>;
export const Warning = (p: P) => <Icon {...p}><path d="M12 4l9 16H3zM12 10v4M12 17.5v.01" /></Icon>;
export const External = (p: P) => <Icon {...p}><path d="M14 5h5v5M19 5l-8 8M18 14v5H5V6h5" /></Icon>;
export const Flag = (p: P) => <Icon {...p}><path d="M6 21V4M6 4h11l-2 4 2 4H6" /></Icon>;
