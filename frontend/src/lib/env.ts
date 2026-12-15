const FALLBACK_API_BASE_URL = "https://rv5ivin742.execute-api.us-east-2.amazonaws.com";

function resolveApiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  const candidate = raw && raw.length > 0 ? raw : FALLBACK_API_BASE_URL;

  try {
    const parsed = new URL(candidate);
    if (parsed.protocol !== "https:" && parsed.protocol !== "http:") {
      return FALLBACK_API_BASE_URL;
    }
    return candidate.replace(/\/+$/, "");
  } catch {
    return FALLBACK_API_BASE_URL;
  }
}

export const env = {
  apiBaseUrl: resolveApiBaseUrl(),
} as const;
