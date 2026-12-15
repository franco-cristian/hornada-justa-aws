"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

interface SliderProps {
  id: string;
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  unitLabel?: string;
  hint?: string;
  onChange: (nextValue: number) => void;
  className?: string;
}

export function Slider({
  id,
  label,
  value,
  min,
  max,
  step,
  unitLabel = "€",
  hint,
  onChange,
  className,
}: SliderProps): React.JSX.Element {
  const handleNumberChange = (event: React.ChangeEvent<HTMLInputElement>): void => {
    const parsed = Number.parseFloat(event.target.value);
    if (Number.isFinite(parsed)) {
      onChange(parsed);
    }
  };

  const handleRangeChange = (event: React.ChangeEvent<HTMLInputElement>): void => {
    const parsed = Number.parseFloat(event.target.value);
    if (Number.isFinite(parsed)) {
      onChange(parsed);
    }
  };

  return (
    <div className={cn("space-y-1.5", className)}>
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className="text-xs font-semibold text-bakery-ink">
          {label}
        </label>
        <div className="flex items-center gap-1">
          <input
            id={id}
            type="number"
            value={Number.isFinite(value) ? value : 0}
            min={min}
            max={max}
            step={step}
            onChange={handleNumberChange}
            className="w-20 rounded-lg border border-bakery-border bg-[#FAF8F5] px-2 py-1 text-right font-mono text-xs font-semibold text-bakery-ink"
          />
          <span className="text-xs font-medium text-bakery-muted">{unitLabel}</span>
        </div>
      </div>
      <input
        type="range"
        aria-label={`${label} (deslizador)`}
        min={min}
        max={max}
        step={step}
        value={Math.min(max, Math.max(min, value))}
        onChange={handleRangeChange}
        className="bakery-slider h-2 w-full cursor-pointer rounded-lg bg-[#E7E2D8]"
      />
      {hint ? <p className="text-[11px] text-bakery-muted">{hint}</p> : null}
    </div>
  );
}
