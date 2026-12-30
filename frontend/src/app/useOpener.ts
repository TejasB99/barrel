import { useRef, useState } from "react";

/** State for a button that opens a box: a ref for the button, whether it is open, and what to do on click. */
export function useOpener() {
  const [open, setOpen] = useState(false);
  const anchor = useRef<HTMLButtonElement>(null);
  return { open, anchor, close: () => setOpen(false), button: { ref: anchor, "aria-haspopup": "dialog" as const, "aria-expanded": open, onClick: () => setOpen((o) => !o) } };
}
