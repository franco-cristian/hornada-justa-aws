import * as React from "react";
import { cn } from "@/lib/utils";

type ButtonVariant = "primary" | "secondary" | "outline" | "ghost" | "danger";
type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-bakery-amber text-white hover:bg-bakery-amber-hover shadow-sm disabled:opacity-50",
  secondary:
    "bg-[#F3EFE8] text-bakery-ink hover:bg-[#E7E2D8] border border-bakery-border disabled:opacity-50",
  outline:
    "bg-bakery-surface text-bakery-ink border border-bakery-border hover:bg-[#FAF8F5] disabled:opacity-50",
  ghost:
    "bg-transparent text-bakery-muted hover:bg-[#F3EFE8] hover:text-bakery-ink disabled:opacity-50",
  danger:
    "bg-bakery-crimson text-white hover:bg-[#9F1239] disabled:opacity-50",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-xs rounded-lg",
  md: "h-10 px-4 text-sm rounded-xl",
  lg: "h-12 px-5 text-base rounded-xl",
};

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "primary", size = "md", type = "button", ...props }, ref) => {
    return (
      <button
        ref={ref}
        type={type}
        className={cn(
          "inline-flex items-center justify-center gap-2 font-semibold transition-colors cursor-pointer disabled:cursor-not-allowed",
          VARIANT_CLASSES[variant],
          SIZE_CLASSES[size],
          className
        )}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";
