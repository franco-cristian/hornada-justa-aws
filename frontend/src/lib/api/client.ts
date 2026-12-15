import { z } from "zod";
import { env } from "@/lib/env";
import {
  BacktestReportResponse,
  BacktestReportResponseSchema,
  CatalogResponse,
  CatalogResponseSchema,
  DecisionHistoryResponse,
  DecisionHistoryResponseSchema,
  DecisionRequest,
  DecisionRequestSchema,
  DecisionResponse,
  DecisionResponseSchema,
  HealthResponse,
  HealthResponseSchema,
  ProblemDetails,
  ProblemDetailsSchema,
  RecordActualRequest,
  RecordActualRequestSchema,
  SimulateRequest,
  SimulateRequestSchema,
  SimulateResponse,
  SimulateResponseSchema,
} from "@/lib/api/schemas";

export class ApiClientError extends Error {
  readonly status: number;
  readonly correlationId: string | null;
  readonly problem: ProblemDetails | null;

  constructor(
    message: string,
    status: number,
    correlationId: string | null = null,
    problem: ProblemDetails | null = null
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.correlationId = correlationId;
    this.problem = problem;
  }
}

interface RequestOptions<TOutput> {
  method?: "GET" | "POST" | "PATCH";
  body?: unknown;
  schema: z.ZodType<TOutput>;
  timeoutMs?: number;
  signal?: AbortSignal;
}

function createCorrelationId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `ui-${crypto.randomUUID().slice(0, 12)}`;
  }
  return `ui-${Date.now().toString(36)}`;
}

async function fetchJsonWithSchema<TOutput>(
  path: string,
  options: RequestOptions<TOutput>
): Promise<TOutput> {
  const { method = "GET", body, schema, timeoutMs = 10_000, signal } = options;
  const controller = new AbortController();
  const correlationId = createCorrelationId();

  const onExternalAbort = (): void => controller.abort();
  if (signal) {
    if (signal.aborted) {
      controller.abort();
    } else {
      signal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }

  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${env.apiBaseUrl}${path}`, {
      method,
      headers: {
        Accept: "application/json",
        "X-Correlation-Id": correlationId,
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    const rawText = await response.text();
    let parsedJson: unknown = null;
    if (rawText.length > 0) {
      try {
        parsedJson = JSON.parse(rawText);
      } catch {
        parsedJson = null;
      }
    }

    if (!response.ok) {
      const problemResult = ProblemDetailsSchema.safeParse(parsedJson);
      if (problemResult.success) {
        throw new ApiClientError(
          problemResult.data.detail,
          problemResult.data.status,
          problemResult.data.correlation_id,
          problemResult.data
        );
      }
      throw new ApiClientError(
        `Error del servicio (${response.status}). Intenta nuevamente.`,
        response.status,
        response.headers.get("X-Correlation-Id") ?? correlationId
      );
    }

    const validated = schema.safeParse(parsedJson);
    if (!validated.success) {
      throw new ApiClientError(
        "La respuesta del servidor no coincide con el contrato esperado.",
        502,
        response.headers.get("X-Correlation-Id") ?? correlationId
      );
    }
    return validated.data;
  } catch (error: unknown) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    if (error instanceof Error && error.name === "AbortError") {
      throw new ApiClientError(
        "La solicitud superó el tiempo de espera. Si es la primera consulta, SageMaker Serverless puede estar iniciando en frío.",
        408,
        correlationId
      );
    }
    throw new ApiClientError(
      "No fue posible conectar con el backend de Hornada Justa en AWS.",
      0,
      correlationId
    );
  } finally {
    clearTimeout(timer);
    if (signal) {
      signal.removeEventListener("abort", onExternalAbort);
    }
  }
}

export const apiClient = {
  getHealth(signal?: AbortSignal): Promise<HealthResponse> {
    return fetchJsonWithSchema("/health", {
      schema: HealthResponseSchema,
      timeoutMs: 10_000,
      signal,
    });
  },

  getCatalog(signal?: AbortSignal): Promise<CatalogResponse> {
    return fetchJsonWithSchema("/api/v1/catalog", {
      schema: CatalogResponseSchema,
      timeoutMs: 10_000,
      signal,
    });
  },

  getBacktestReport(signal?: AbortSignal): Promise<BacktestReportResponse> {
    return fetchJsonWithSchema("/api/v1/backtest", {
      schema: BacktestReportResponseSchema,
      timeoutMs: 10_000,
      signal,
    });
  },

  generateDecision(payload: DecisionRequest, signal?: AbortSignal): Promise<DecisionResponse> {
    const validatedBody = DecisionRequestSchema.parse(payload);
    return fetchJsonWithSchema("/api/v1/decisions", {
      method: "POST",
      body: validatedBody,
      schema: DecisionResponseSchema,
      timeoutMs: 25_000,
      signal,
    });
  },

  simulateWhatIf(payload: SimulateRequest, signal?: AbortSignal): Promise<SimulateResponse> {
    const validatedBody = SimulateRequestSchema.parse(payload);
    return fetchJsonWithSchema("/api/v1/simulate", {
      method: "POST",
      body: validatedBody,
      schema: SimulateResponseSchema,
      timeoutMs: 10_000,
      signal,
    });
  },

  listDecisions(signal?: AbortSignal): Promise<DecisionHistoryResponse> {
    return fetchJsonWithSchema("/api/v1/decisions", {
      schema: DecisionHistoryResponseSchema,
      timeoutMs: 10_000,
      signal,
    });
  },

  recordActualSales(
    decisionId: string,
    payload: RecordActualRequest,
    signal?: AbortSignal
  ): Promise<DecisionResponse> {
    const validatedBody = RecordActualRequestSchema.parse(payload);
    return fetchJsonWithSchema(`/api/v1/decisions/${encodeURIComponent(decisionId)}/actual`, {
      method: "PATCH",
      body: validatedBody,
      schema: DecisionResponseSchema,
      timeoutMs: 10_000,
      signal,
    });
  },
};
