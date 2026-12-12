import type { Paper, SavedPaper } from "../src/demo/papers";

export type { Paper } from "../src/demo/papers";

export type ProviderStatus = {
  source: string;
  status: "ok" | "failed" | "timeout" | "skipped";
  message: string | null;
  result_count: number;
};

export type SearchResponse = {
  results: Paper[];
  providers: ProviderStatus[];
  cache_hit: boolean;
  reranked: boolean;
  rerank_error: string | null;
};

export type RelatedResponse = {
  results: Paper[];
  provider: ProviderStatus;
};

export type SavedPaperResponse = SavedPaper;

export type DocumentResponse = {
  id: string;
  status: "queued" | "processing" | "ready" | "failed";
  error: string | null;
  filename: string;
};

export const apiUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");

export function paperKey(paper: Paper): string {
  if (paper.doi) return `doi:${paper.doi.toLowerCase()}`;
  if (paper.title && paper.year !== null) {
    return `title:${paper.title.toLowerCase().replace(/\s+/g, " ").trim()}:${paper.year}`;
  }
  return `${paper.source}:${paper.external_id ?? paper.title ?? "unknown"}`;
}

export async function responseError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    return body.detail ?? `Request failed (${response.status}).`;
  } catch {
    return `Request failed (${response.status}).`;
  }
}
