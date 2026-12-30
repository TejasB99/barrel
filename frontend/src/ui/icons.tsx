/** Outline icons on a 16 by 16 grid. Workspaces give their own path data in `meta.ts`. */
const PATHS = {
  right: "M6 3.5 10.5 8 6 12.5",
  left: "M10 3.5 5.5 8 10 12.5",
  down: "M3.5 6 8 10.5 12.5 6",
  close: "m4 4 8 8M12 4l-8 8",
  check: "M3 8.5 6.5 12 13 4.5",
  search: "M7 11.5a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9ZM10.3 10.3 14 14",
  settings: "M2 5h6M12 5h2M2 11h2M8 11h6M12 5a2 2 0 1 1-4 0 2 2 0 0 1 4 0ZM8 11a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z",
  table: "M2.5 3h11v10h-11zM2.5 6.3h11M2.5 9.7h11M6.5 3v10",
  chart: "M2.5 2.5v11h11M5 10l2.8-3 2 1.5L13 5",
  download: "M8 2.5v7.3M4.8 6.8 8 10l3.2-3.2M3 13.5h10",
  expand: "M9.5 2.5h4v4M13.3 2.7 9 7M6.5 13.5h-4v-4M2.7 13.3 7 9",
  shrink: "M13 7H9V3M9 7l4.5-4.5M3 9h4v4M7 9l-4.5 4.5",
  calendar: "M2.5 4h11v9.5h-11zM2.5 7h11M5.5 2.3v3M10.5 2.3v3",
  back: "M6.5 4 2.5 8l4 4M3 8h10.5",
  copy: "M5.5 5.5h8v8h-8zM10.5 5.3V2.5h-8v8h2.8",
  external: "M6.5 3.5h-3v9h9v-3M9.5 2.8h3.7v3.7M13 3 7.5 8.5",
  reset: "M3.2 9.2A5 5 0 1 0 4.4 4.4L3 5.8M3 2.5v3.3h3.3",
  sidebar: "M2.5 3h11v10h-11zM6 3v10",
  info: "M8 14A6 6 0 1 0 8 2a6 6 0 0 0 0 12ZM8 7.3v3.7M8 5v.6",
  plus: "M8 3.5v9M3.5 8h9",
  top: "M3.5 3h9M8 13.5V6.2M4.8 9.2 8 6l3.2 3.2",
  star: "m8 2.2 1.75 3.7 4.05.5-3 2.8.8 4L8 11.2l-3.6 2 .8-4-3-2.8 4.05-.5Z",
} as const;

export type IconName = keyof typeof PATHS;

/** Decorative by design: the control around it carries the label. */
export function Icon({ name, path, size = 16 }: { name?: IconName; path?: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth={1.25} aria-hidden="true">
      <path d={path ?? PATHS[name ?? "info"]} />
    </svg>
  );
}
