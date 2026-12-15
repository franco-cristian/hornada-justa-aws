"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

export interface TabItem<T extends string> {
  id: T;
  label: string;
  icon?: React.ReactNode;
  badge?: string;
}

interface TabsProps<T extends string> {
  items: readonly TabItem<T>[];
  activeTab: T;
  onChange: (nextTab: T) => void;
  className?: string;
}

export function Tabs<T extends string>({
  items,
  activeTab,
  onChange,
  className,
}: TabsProps<T>): React.JSX.Element {
  return (
    <div
      role="tablist"
      aria-label="Secciones principales de Hornada Justa"
      className={cn(
        "inline-flex flex-wrap items-center gap-1.5 rounded-2xl border border-bakery-border bg-[#F3EFE8] p-1.5",
        className
      )}
    >
      {items.map((item) => {
        const selected = item.id === activeTab;
        return (
          <button
            key={item.id}
            role="tab"
            type="button"
            aria-selected={selected}
            onClick={() => onChange(item.id)}
            className={cn(
              "inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs sm:text-sm font-semibold transition-all cursor-pointer",
              selected
                ? "bg-bakery-surface text-bakery-ink shadow-sm border border-bakery-border"
                : "text-bakery-muted hover:text-bakery-ink hover:bg-white/50"
            )}
          >
            {item.icon ? <span aria-hidden="true">{item.icon}</span> : null}
            <span>{item.label}</span>
            {item.badge ? (
              <span className="rounded-full bg-[#FEF3C7] px-2 py-0.5 font-mono text-[10px] font-bold text-[#92400E]">
                {item.badge}
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
