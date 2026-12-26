import paths from "./brand.json";

// Keep the sign-in mark inline so it paints even while the server starts up.
// mobile/scripts/make_icons.py exports these paths from the shared logo.
export function OlanoMark({ size = 64, title }: { size?: number; title?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="60 60 880 880"
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
    >
      <path fill="var(--text)" fillRule="evenodd" d={paths.body + paths.eyes} />
      <path
        fill="#ff5829"
        stroke="var(--bg)"
        strokeWidth="47"
        paintOrder="stroke"
        d={paths.companion}
      />
      <path fill="#161613" d={paths.companionEyes} />
    </svg>
  );
}
