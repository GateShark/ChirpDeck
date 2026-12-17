const stroke = {
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
};

export function ServiceIcon({ category, size = 16 }: { category: string; size?: number }) {
  const kind = category === "frs" || category === "murs" ? "gmrs" : category;
  return (
    <svg className={`svc svc-${kind}`} width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" {...stroke}>
      {kind === "noaa" ? (
        <>
          <path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z" />
          <path d="M13 13l-2 4h3l-2 4" />
        </>
      ) : null}
      {kind === "ham" ? (
        <>
          <path d="M4.9 19.1C1 15.2 1 8.8 4.9 4.9" />
          <path d="M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5" />
          <circle cx="12" cy="12" r="2" />
          <path d="M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5" />
          <path d="M19.1 4.9C23 8.8 23 15.1 19.1 19" />
        </>
      ) : null}
      {kind === "gmrs" ? (
        <>
          <rect x="7" y="8" width="10" height="13" rx="2" />
          <path d="M10 8V3" />
          <path d="M10 13h4" />
          <path d="M10 17h4" />
        </>
      ) : null}
      {kind === "airband" ? (
        <path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2Z" />
      ) : null}
      {kind === "marine" ? (
        <>
          <circle cx="12" cy="5" r="2" />
          <path d="M12 22V8" />
          <path d="M5 12H2a10 10 0 0 0 20 0h-3" />
        </>
      ) : null}
      {kind === "public-safety" ? <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z" /> : null}
      {kind !== "noaa" && kind !== "ham" && kind !== "gmrs" && kind !== "airband" && kind !== "marine" && kind !== "public-safety" ? (
        <circle cx="12" cy="12" r="3" />
      ) : null}
    </svg>
  );
}

export function Mark({ size = 28 }: { size?: number }) {
  return (
    <svg className="mark" width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="currentColor" opacity="0.12" />
      <path
        d="M8 22c-3-3-3-8 0-11M12 19c-1.6-1.6-1.6-4.2 0-5.8M16 16.5a1.5 1.5 0 1 0 .01-3.01A1.5 1.5 0 0 0 16 16.5ZM20 13.2c1.6 1.6 1.6 4.2 0 5.8M24 11c3 3 3 8 0 11"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  );
}
