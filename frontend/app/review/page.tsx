"use client";

import { useCallback, useEffect, useState } from "react";
import { isDemoMode, useProjectContext } from "../project-context";

const apiUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");

type DocumentRecord = {
  id: string;
  filename: string;
  status: string;
};
type ExtractionRecord = {
  status: string;
};
type ReviewDocument = DocumentRecord & { extractionStatus: string };
type CompareResponse = {
  columns: { document_id: string; filename: string }[];
  rows: { field: string; values: Record<string, unknown> }[];
};

const fieldLabels: Record<string, string> = {
  objective: "Objective",
  method: "Method",
  datasets: "Datasets",
  metrics: "Metrics",
  results: "Results",
  limitations: "Limitations",
  future_work: "Future work",
};

async function responseError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    return body.detail ?? `Request failed (${response.status}).`;
  } catch {
    return `Request failed (${response.status}).`;
  }
}

function isEvidence(value: unknown): value is {
  value: string;
  quote: string;
  page: number | null;
} {
  return (
    typeof value === "object" &&
    value !== null &&
    "value" in value &&
    "quote" in value &&
    "page" in value
  );
}

function renderEvidence(value: unknown) {
  if (value === null || value === undefined) {
    return <span className="text-slate-400">Not stated</span>;
  }
  if (isEvidence(value)) {
    return (
      <span
        className="cursor-help rounded bg-cyan-50 px-1.5 py-0.5 text-cyan-950"
        title={`${value.quote}\nPage ${value.page ?? "not available"}`}
      >
        {value.value}
        {value.page !== null && (
          <sup className="ml-1 text-[10px] text-slate-500">{value.page}</sup>
        )}
      </span>
    );
  }
  if (Array.isArray(value)) {
    return value.length ? (
      <ul className="grid gap-1">
        {value.map((item) => (
          <li key={JSON.stringify(item)}>
            {renderEvidence(item)}
          </li>
        ))}
      </ul>
    ) : (
      <span className="text-slate-400">Not stated</span>
    );
  }
  if (typeof value === "object") {
    const fields = ["model", "dataset", "metric", "value"] as const;
    const entries = fields.filter((field) => field in value);
    if (entries.length) {
      return (
        <div className="flex flex-wrap gap-2">
          {entries.map((field) => (
            <span className="rounded border border-slate-200 px-2 py-1" key={field}>
              <span className="mr-1 text-slate-500">{field}:</span>
              {renderEvidence((value as Record<string, unknown>)[field])}
            </span>
          ))}
        </div>
      );
    }
    return <span className="text-slate-400">No evidence recorded</span>;
  }
  return <span>{String(value)}</span>;
}

export default function ReviewPage() {
  const {
    activeProjectId: projectId,
    loading: projectsLoading,
    error: projectError,
  } = useProjectContext();
  const [documents, setDocuments] = useState<ReviewDocument[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [comparison, setComparison] = useState<CompareResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [comparing, setComparing] = useState(false);
  const [error, setError] = useState("");

  const loadDocuments = useCallback(async () => {
    if (isDemoMode || !projectId) {
      setDocuments([]);
      setSelectedIds([]);
      setComparison(null);
      setError("");
      return;
    }
    if (!apiUrl) {
      setError("Set NEXT_PUBLIC_API_URL to the backend URL.");
      return;
    }
    setLoading(true);
    setError("");
    setComparison(null);
    try {
      const response = await fetch(`${apiUrl}/projects/${projectId}/documents`);
      if (!response.ok) throw new Error(await responseError(response));
      const projectDocuments = (await response.json()) as DocumentRecord[];
      const withExtractions = await Promise.all(
        projectDocuments.map(async (document) => {
          if (document.status !== "ready") {
            return { ...document, extractionStatus: "document_not_ready" };
          }
          const extractionResponse = await fetch(
            `${apiUrl}/documents/${document.id}/extraction`,
          );
          if (!extractionResponse.ok) {
            throw new Error(await responseError(extractionResponse));
          }
          const extraction =
            (await extractionResponse.json()) as ExtractionRecord;
          return { ...document, extractionStatus: extraction.status };
        }),
      );
      setDocuments(withExtractions);
      setSelectedIds((current) =>
        current.filter((id) =>
          withExtractions.some(
            (document) =>
              document.id === id && document.extractionStatus === "ready",
          ),
        ),
      );
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : "Unable to load project extractions.",
      );
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  async function compareSelected() {
    if (!apiUrl || !projectId || selectedIds.length < 2 || comparing) return;
    setComparing(true);
    setError("");
    try {
      const response = await fetch(`${apiUrl}/projects/${projectId}/compare`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ document_ids: selectedIds }),
      });
      if (!response.ok) throw new Error(await responseError(response));
      setComparison((await response.json()) as CompareResponse);
    } catch (compareError) {
      setComparison(null);
      setError(
        compareError instanceof Error
          ? compareError.message
          : "Unable to compare the selected papers.",
      );
    } finally {
      setComparing(false);
    }
  }

  const readyDocuments = documents.filter(
    (document) =>
      document.status === "ready" && document.extractionStatus === "ready",
  );
  const hasDocuments = documents.length > 0;

  return (
    <div className="page-stack">
      <header className="page-heading">
        <p className="eyebrow">STAGE 6 · EVIDENCE SYNTHESIS</p>
        <h1>Literature Review</h1>
        <p className="page-description">
          Compare only completed extractions from this project. Evidence values
          show their source passage and page on hover.
        </p>
      </header>

      {isDemoMode ? (
        <section className="surface-card p-5">
          <h2 className="font-semibold">No real comparison data in Demo mode</h2>
          <p className="mt-2 text-sm text-slate-500">
            Switch to real mode and extract project papers before comparing
            them. No sample rows are shown here.
          </p>
        </section>
      ) : projectsLoading ? (
        <p className="surface-card p-5 text-sm text-slate-500">
          Loading research projects…
        </p>
      ) : !projectId ? (
        <p className="surface-card p-5 text-sm text-slate-500">
          {projectError || "Select a project to view its paper extractions."}
        </p>
      ) : (
        <>
          <section className="surface-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-semibold">Project papers</h2>
                <p className="mt-1 text-xs text-slate-500">
                  Select 2–8 documents with completed Stage 5 extractions.
                </p>
              </div>
              <div className="flex gap-2">
                <button
                  className="button button-secondary"
                  disabled={loading}
                  onClick={() => void loadDocuments()}
                  type="button"
                >
                  Refresh
                </button>
                <button
                  className="button button-primary"
                  disabled={selectedIds.length < 2 || comparing || loading}
                  onClick={() => void compareSelected()}
                  type="button"
                >
                  {comparing ? "Comparing…" : `Compare ${selectedIds.length || ""}`}
                </button>
              </div>
            </div>

            {loading ? (
              <p className="mt-5 text-sm text-slate-500">
                Loading project documents and extraction status…
              </p>
            ) : documents.length === 0 ? (
              <div className="mt-5 rounded-lg border border-dashed border-slate-300 p-5 text-sm text-slate-600">
                <p className="font-medium">No documents in this project.</p>
                <p className="mt-1">
                  Upload real papers in the Research Library. Stage 5 extraction
                  is required before a comparison can be shown.
                </p>
              </div>
            ) : (
              <ul className="mt-5 divide-y divide-slate-100">
                {documents.map((document) => {
                  const eligible =
                    document.status === "ready" &&
                    document.extractionStatus === "ready";
                  const checked = selectedIds.includes(document.id);
                  return (
                    <li
                      className="flex items-center gap-3 py-3"
                      key={document.id}
                    >
                      <input
                        aria-label={`Select ${document.filename} for comparison`}
                        checked={checked}
                        disabled={!eligible || (!checked && selectedIds.length >= 8)}
                        onChange={(event) => {
                          setSelectedIds((current) =>
                            event.target.checked
                              ? [...current, document.id]
                              : current.filter((id) => id !== document.id),
                          );
                          setComparison(null);
                        }}
                        type="checkbox"
                      />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium">
                          {document.filename}
                        </p>
                        <p className="mt-1 text-xs text-slate-500">
                          {eligible
                            ? "Extraction ready"
                            : document.extractionStatus === "failed"
                              ? "Extraction failed — retry it in the Research Library"
                              : document.status !== "ready"
                                ? `Document ${document.status}`
                                : "Stage 5 extraction required"}
                        </p>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}

            {!loading && hasDocuments && readyDocuments.length < 2 && (
              <p className="mt-4 rounded-lg bg-amber-50 p-3 text-xs text-amber-900">
                Stage 5 is required: at least two project papers need completed
                extractions before a literature comparison is available.
              </p>
            )}
          </section>

          {error && (
            <p className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800" role="alert">
              {error}
            </p>
          )}

          {comparison && (
            <section className="surface-card p-5">
              <div className="mb-4">
                <h2 className="font-semibold">Evidence comparison</h2>
                <p className="mt-1 text-xs text-slate-500">
                  Hover a value to inspect the quoted evidence and page.
                </p>
              </div>
              <div className="table-scroll">
                <table className="data-table min-w-[720px]">
                  <thead>
                    <tr>
                      <th>Field</th>
                      {comparison.columns.map((column) => (
                        <th key={column.document_id}>{column.filename}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {comparison.rows.map((row) => (
                      <tr key={row.field}>
                        <th scope="row">
                          {fieldLabels[row.field] ?? row.field}
                        </th>
                        {comparison.columns.map((column) => (
                          <td key={column.document_id}>
                            {renderEvidence(row.values[column.document_id])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
