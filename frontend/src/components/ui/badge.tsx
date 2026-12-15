import * as React from "react";
import { cn } from "@/lib/utils";

type BadgeVariant = "neutral" | "amber" | "emerald" | "crimson" | "outline";

interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

const BADGE_CLASSES: Record<BadgeVariant, string> = {
  neutral: "bg-[#F3EFE8] text-bakery-ink border border-bakery-border",
  amber: "bg-[#FEF3C7] text-[#92400E] border border-[#FCD34D]",
  emerald: "bg-[#ECFDF5] text-[#065F46] border border-[#A7F3D0]",
  crimson: "bg-[#FFF1F2] text-[#9F1239] border border-[#FECDD3]",
  outline: "bg-white text-bakery-muted border border-bakery-border",
};

export function Badge({
  className,
  variant = "neutral",
  ...props
}: BadgeProps): React.JSX.Element {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap",
        BADGE_CLASSES[variant],
        className
      )}
      {...props}
    />
  );
}
