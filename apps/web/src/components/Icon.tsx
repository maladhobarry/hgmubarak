/**
 * Icônes HGMubarak : dessinées à la main sur une grille 24, trait 2, extrémités arrondies,
 * dans l'esprit du logo (carnet, coche). Décoratives : le texte voisin porte le sens.
 */
export type IconName =
  | "organisation"
  | "account"
  | "users"
  | "settings"
  | "audit"
  | "logout"
  | "search"
  | "plus"
  | "edit"
  | "power"
  | "check"
  | "alert"
  | "info"
  | "lock"
  | "phone"
  | "key"
  | "history"
  | "chevron"
  | "societe_mere"
  | "pays"
  | "boutique_mere"
  | "branche"
  | "sous_branche"
  | "cash"
  | "clients"
  | "arrow_in"
  | "arrow_out"
  | "send"
  | "swap"
  | "erase"
  | "truck"
  | "download"
  | "clock"
  | "back"
  | "message";

const PATHS: Record<IconName, string[]> = {
  organisation: ["M9 3h6v5H9z", "M12 8v3", "M6 11h12", "M6 11v3", "M18 11v3", "M3 14h6v6H3z", "M15 14h6v6h-6z"],
  account: ["M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "M4.5 20.5c1.2-3.7 4-5.5 7.5-5.5s6.3 1.8 7.5 5.5"],
  users: ["M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z", "M2.5 20c1-3.4 3.4-5 6.5-5s5.5 1.6 6.5 5", "M16 4.5a3.5 3.5 0 0 1 0 6.5", "M17.5 15c2 .6 3.4 2.2 4 5"],
  settings: ["M4 7h9", "M17 7h3", "M15 5v4", "M4 17h3", "M11 17h9", "M9 15v4"],
  audit: ["M5 4h11l3 3v13H5z", "M15 4v4h4", "M8.5 13.5l2.5 2.5 4.5-5"],
  logout: ["M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4", "M10 16l-4-4 4-4", "M6 12h10"],
  search: ["M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13z", "M15.5 15.5 20 20"],
  plus: ["M12 5v14", "M5 12h14"],
  edit: ["M4 20h4L19 9l-4-4L4 16z", "M13.5 6.5l4 4"],
  power: ["M12 3v8", "M6.6 6.6a7.5 7.5 0 1 0 10.8 0"],
  check: ["M5 12.5l4.5 4.5L19 7.5"],
  alert: ["M12 3.5 2.5 20h19z", "M12 10v4.5", "M12 17.5v.01"],
  info: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M12 11v5.5", "M12 7.5v.01"],
  lock: ["M5 10h14v11H5z", "M8 10V7a4 4 0 0 1 8 0v3", "M12 14.5v2.5"],
  phone: ["M7 3h10v18H7z", "M11 17.5h2"],
  key: ["M8 15a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "M12 11h9", "M18 11v3", "M15 11v2"],
  chevron: ["m7 10 5 5 5-5"],
  history: ["M3.5 12a8.5 8.5 0 1 0 2.5-6", "M3 4v4h4", "M12 8v4l3 2"],
  societe_mere: ["M4 21V7l8-4 8 4v14", "M9 21v-5h6v5", "M8 10h.01", "M12 10h.01", "M16 10h.01", "M2.5 21h19"],
  pays: ["M5 21V4", "M5 4h12l-2.5 4L17 12H5"],
  boutique_mere: ["M3.5 9 5 4h14l1.5 5", "M3.5 9a2.8 2.8 0 0 0 5.7 0 2.8 2.8 0 0 0 5.6 0 2.8 2.8 0 0 0 5.7 0", "M5 12v9h14v-9", "M10 21v-5h4v5"],
  branche: ["M5 9.5 6.5 5h11L19 9.5", "M5 9.5a3.5 3.5 0 0 0 7 0 3.5 3.5 0 0 0 7 0", "M6.5 12.5V20h11v-7.5"],
  sous_branche: ["M7 10.5 8 7h8l1 3.5", "M7 10.5a2.5 2.5 0 0 0 5 0 2.5 2.5 0 0 0 5 0", "M8 12.5V18h8v-5.5"],
  cash: ["M3 7h18v12H3z", "M3 11h18", "M16 15h.01"],
  clients: ["M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z", "M2.5 20c1-3.4 3.4-5 6.5-5s5.5 1.6 6.5 5", "M15 14l2 2 4-4"],
  arrow_in: ["M12 4v13", "M6 11l6 6 6-6", "M5 20h14"],
  arrow_out: ["M12 20V7", "M6 13l6-6 6 6", "M5 4h14"],
  send: ["M4 12h14", "M13 6l6 6-6 6"],
  swap: ["M4 8h13", "M14 4l4 4-4 4", "M20 16H7", "M10 12l-4 4 4 4"],
  erase: ["M9 5h11v14H9l-6-7z", "M12 9l6 6", "M18 9l-6 6"],
  truck: ["M3 7h11v9H3z", "M14 10h4l3 3v3h-7", "M7 18a1.8 1.8 0 1 0 0-.01", "M17 18a1.8 1.8 0 1 0 0-.01"],
  download: ["M12 4v11", "M7 10l5 5 5-5", "M5 20h14"],
  clock: ["M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17z", "M12 7.5V12l3 2"],
  back: ["M15 5l-7 7 7 7"],
  message: ["M4 5h16v11H9l-5 4z", "M8 10h8"],
};

type IconProps = { name: IconName; size?: number; className?: string };

export function Icon({ name, size = 22, className }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      className={className}
    >
      {PATHS[name].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}
