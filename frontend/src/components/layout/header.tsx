"use client";

import * as React from "react";
import { Cpu, Wheat } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api/client";
import { HealthResponse } from "@/lib/api/schemas";

interface HeaderProps {
  onOpenArchitecture: () => void;
}

export function Header({ onOpenArchitecture }: HeaderProps): React.JSX.Element {
  const [health, setHealth] = React.useState<HealthResponse | null>(null);
  const [statusError, setStatusError] = React.useState(false);

  React.useEffect(() => {
    const controller = new AbortController();
    apiClient
      .getHealth(controller.signal)
      .then((res) => {
        setHealth(res);
        setStatusError(false);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setStatusError(true);
        }
      });
    return () => controller.abort();
  }, []);

  return (
    <header className="sticky top-0 z-20 border-b border-bakery-border bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-bakery-amber text-white shadow-sm">
            <Wheat className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-base font-bold tracking-tight text-bakery-ink sm:text-lg">
              Hornada Justa <span className="font-normal text-bakery-muted">· BakeOps AI</span>
            </h1>
            <p className="text-xs text-bakery-muted">
              Copiloto diario de producción para panaderías
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={statusError ? "crimson" : health ? "emerald" : "neutral"}>
            <span
              className={`h-2 w-2 rounded-full ${
                statusError
                  ? "bg-bakery-crimson"
                  : health
                    ? "bg-bakery-emerald animate-pulse"
                    : "bg-bakery-muted"
              }`}
              aria-hidden="true"
            />
            {statusError ? "Sin conexión" : health ? "En línea" : "Conectando..."}
          </Badge>

          <Button
            variant="ghost"
            size="sm"
            onClick={onOpenArchitecture}
            className="text-xs text-bakery-muted hover:text-bakery-ink"
          >
            <Cpu className="h-3.5 w-3.5 text-bakery-amber" aria-hidden="true" />
            Arquitectura AWS
          </Button>
        </div>
      </div>
    </header>
  );
}
