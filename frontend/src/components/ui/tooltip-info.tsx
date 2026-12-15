"use client";

import * as React from "react";
import { HelpCircle } from "lucide-react";

interface TooltipInfoProps {
  label: string;
  description: string;
  preferredPlacement?: "top" | "bottom";
  preferredAlign?: "center" | "left" | "right";
}

export function TooltipInfo({
  label,
  description,
  preferredPlacement = "top",
  preferredAlign = "center",
}: TooltipInfoProps): React.JSX.Element {
  const [open, setOpen] = React.useState(false);
  const [coords, setCoords] = React.useState<{ top: number; left: number } | null>(null);
  const triggerRef = React.useRef<HTMLButtonElement | null>(null);
  const tooltipRef = React.useRef<HTMLSpanElement | null>(null);

  const updatePosition = React.useCallback(() => {
    const triggerEl = triggerRef.current;
    if (!triggerEl || typeof window === "undefined") {
      return;
    }
    const rect = triggerEl.getBoundingClientRect();
    const tooltipW = tooltipRef.current?.offsetWidth ?? 256;
    const tooltipH = tooltipRef.current?.offsetHeight ?? 72;
    const viewportW = window.innerWidth;
    const viewportH = window.innerHeight;
    const margin = 12;

    const placeBelow =
      preferredPlacement === "bottom"
        ? rect.bottom + tooltipH + margin <= viewportH
        : rect.top - tooltipH - margin < 72;

    const top = placeBelow
      ? rect.bottom + 8
      : Math.max(margin, rect.top - tooltipH - 8);

    let desiredLeft = rect.left + rect.width / 2 - tooltipW / 2;
    if (preferredAlign === "left") {
      desiredLeft = rect.left;
    } else if (preferredAlign === "right") {
      desiredLeft = rect.right - tooltipW;
    }

    const clampedLeft = Math.min(
      Math.max(margin, desiredLeft),
      Math.max(margin, viewportW - tooltipW - margin)
    );

    setCoords({ top, left: clampedLeft });
  }, [preferredAlign, preferredPlacement]);

  React.useLayoutEffect(() => {
    if (!open) {
      setCoords(null);
      return;
    }
    updatePosition();

    const handleKeyDown = (event: KeyboardEvent): void => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    };
    window.addEventListener("resize", updatePosition);
    window.addEventListener("scroll", updatePosition, true);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("resize", updatePosition);
      window.removeEventListener("scroll", updatePosition, true);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [open, updatePosition]);

  return (
    <span className="relative inline-flex items-center">
      <button
        ref={triggerRef}
        type="button"
        aria-label={label}
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onBlur={() => setOpen(false)}
        className="inline-flex h-5 w-5 items-center justify-center rounded-full text-bakery-muted hover:bg-[#F3EFE8] hover:text-bakery-ink cursor-pointer"
      >
        <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
      {open ? (
        <span
          ref={tooltipRef}
          role="tooltip"
          style={
            coords
              ? { top: `${coords.top}px`, left: `${coords.left}px` }
              : { visibility: "hidden", top: 0, left: 0 }
          }
          className="pointer-events-none fixed z-50 w-64 max-w-[calc(100vw-24px)] rounded-xl border border-bakery-border bg-bakery-ink px-3 py-2 text-[11px] font-normal leading-relaxed text-white shadow-lg"
        >
          {description}
        </span>
      ) : null}
    </span>
  );
}
