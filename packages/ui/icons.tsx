const paths: Record<string, string> = {
  dashboard: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  sources: "M5 18a1 1 0 1 0 0 2 1 1 0 0 0 0-2 M4 11a9 9 0 0 1 9 9 M4 4a16 16 0 0 1 16 16",
  collect: "M12 3v12m-5-5 5 5 5-5 M4 15v5h16v-5",
  articles: "M4 4h16v16H4z M7 8h4v4H7z M14 8h3m-3 4h3M7 16h10",
  exports: "m3 7 9-4 9 4-9 4z M3 7v10l9 4 9-4V7m-9 4v10",
  jobs: "M3 7h3m4 0h11 M3 12h3m4 0h11 M3 17h3m4 0h11",
  imports: "M12 16V4m-5 5 5-5 5 5 M4 15v5h16v-5",
  documents: "M6 3h8l5 5v13H6z M14 3v6h5 M9 13h7m-7 4h5",
  graph: "M5 5h4v4H5z M16 9h4v4h-4z M7 16h4v4H7z M9 7l7 3m-1 3-4 4M7 10l1 5",
  references: "M12 6C8 3 4 4 2 5v14c3-1 6-2 10 1 4-3 7-2 10-1V5c-2-1-6-2-10 1v14",
  reviews: "M4 4h16v13H9l-5 4z M8 10l3 3 5-6",
  model: "M6 6h12v12H6z M9 2v4m6-4v4M9 18v4m6-4v4M2 9h4m-4 6h4m12-6h4m-4 6h4 M10 10h4v4h-4z",
  user: "M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2",
  lock: "M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 14v3",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
  hidden: "M3 3l18 18 M10 5q7-1 12 7l-3 4 M15 18Q7 22 2 12l3-4",
  arrow: "M4 12h15m-6-6 6 6-6 6",
  diagonal: "M6 18 18 6 M7 6h11v11",
  logout: "M10 4H4v16h6 M10 12h11m-5-5 5 5-5 5",
  host: "M3 4h18v13H3z M8 21h8m-4-4v4",
  menu: "M3 6h18M3 12h18M3 18h18",
  close: "m5 5 14 14M19 5 5 19",
  calendar: "M4 5h16v16H4z M8 3v4m8-4v4M4 10h16",
  emblem: "M2 20 9.5 4H13l-7.5 16z M10 20l5.5-12 2 4.5-3.5 7.5z M19 15l2.5 5h-5z",
};
export function Icon({ name }: { name: string }) {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      className="icon"
      viewBox="0 0 24 24"
      fill={name === "emblem" ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth={name === "emblem" ? 0.6 : 1.65}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}
