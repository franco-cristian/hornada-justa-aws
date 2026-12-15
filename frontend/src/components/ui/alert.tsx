import * as React from "react";
import { AlertCircle, CheckCircle2, Info } from "lucide-react";
import { cn } from "@/lib/utils";

type AlertVariant = "info" | "warning" | "error" | "success";

interface AlertProps extends React.HTMLAttributes<HTMLDivElement> {
  variant?: AlertVariant;
  title?: string;
}

const ALERT_STYLES: Record<AlertVariant, string> = {
  info: "border-[#E7E2D8] bg-[#FAF8F5] text-bakery-ink",
  warning: "border-[#FCD34D] bg-[#FFFBEB] text-[#78350F]",
  error: "border-[#FECDD3] bg-[#FFF1F2] text-[#881337]",
  success: "border-[#A7F3D0] bg-[#ECFDF5] text-[#065F46]",
};

export function Alert({
  variant = "info",
  title,
  children,
  className,
  ...props
}: AlertProps): React.JSX.Element {
  const Icon =
    variant === "error" || variant === "warning"
      ? AlertCircle
      : variant === "success"
        ? CheckCircle2
        : Info;

  return (
    <div
      role={variant === "error" ? "alert" : "status"}
      className={cn(
        "flex items-start gap-3 rounded-xl border p-3.5 text-xs leading-relaxed",
        ALERT_STYLES[variant],
        className
      )}
      {...props}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div className="space-y-1">
        {title ? <p className="font-bold">{title}</p> : null}
        <div>{children}</div>
      </div>
    </div>
  );
}
