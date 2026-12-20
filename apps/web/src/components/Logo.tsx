/**
 * Logo HGMubarak : piste A « carnet coché », validée le 20 décembre 2026.
 */
type LogoProps = { size?: number; inverted?: boolean };

export function Logo({ size = 32, inverted = false }: LogoProps) {
  const page = inverted ? "var(--hgm-blanc)" : "var(--hgm-indigo)";
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" fill="none" role="img" aria-label="HGMubarak">
      <path d="M6 16c9-3 18-2 26 3v34c-8-5-17-6-26-3z" stroke={page} strokeWidth="4" strokeLinejoin="round" />
      <path
        d="M58 16c-9-3-18-2-26 3v34c8-5 17-6 26-3z"
        fill={page}
        stroke={page}
        strokeWidth="4"
        strokeLinejoin="round"
      />
      <path
        d="M38 34l5 5 9-11"
        stroke="var(--hgm-ocre)"
        strokeWidth="4.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
