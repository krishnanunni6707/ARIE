"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";
import { Upload } from "lucide-react";
import ProjectChat from "./project-chat";
import { isDemoMode, useProjectContext } from "./project-context";
import { demoChunks, demoDocuments } from "../src/demo/projects";

type DocumentRecord = {
  id: string;
  filename: string;
  status: "queued" | "processing" | "ready" | "failed";
  error: string | null;
  page_count: number | null;
};
type ChunkRecord = {
  id: string;
  chunk_index: number;
  section: string;
  page_start: number | null;
  page_end: number | null;
  text: string;
  token_count: number;
};
type EvidenceValue = {
  value: string;
  quote: string;
  chunk_id: string;
  page: number | null;
};
type ResultEvidence = {
  model: EvidenceValue;
  dataset: EvidenceValue;
  metric: EvidenceValue;
  value: EvidenceValue;
};
type ExtractionFields = {
  objective: EvidenceValue | null;
  method: EvidenceValue | null;
  datasets: EvidenceValue[] | null;
  metrics: EvidenceValue[] | null;
  results: ResultEvidence[] | null;
  limitations: EvidenceValue[] | null;
  future_work: EvidenceValue[] | null;
};
type ExtractionRecord = {
  document_id: string;
  status: string;
  fields: ExtractionFields | null;
  model: string | null;
  dropped_count: number;
  created_at: string | null;
};
type CompareResponse = {
  columns: { document_id: string; filename: string }[];
  rows: { field: string; values: Record<string, unknown> }[];
};

const apiUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");

function isEvidenceValue(value: unknown): value is EvidenceValue {
  return (
    typeof value === "object" &&
    value !== null &&
    "value" in value &&
    "quote" in value &&
    "page" in value
  );
}

function isResultEvidence(value: unknown): value is ResultEvidence {
  return (
    typeof value === "object" &&
    value !== null &&
    "model" in value &&
    "dataset" in value &&
    "metric" in value
  );
}

function evidenceLabel(value: EvidenceValue) {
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

function extractionValue(value: unknown) {
  if (value === null || value === undefined) {
    return <span className="text-slate-400">Not stated</span>;
  }
  if (isEvidenceValue(value)) return evidenceLabel(value);
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="text-slate-400">Not stated</span>;
    return (
      <div className="flex flex-wrap gap-2">
        {value.map((item) => {
          const key = isResultEvidence(item)
            ? [
                item.model,
                item.dataset,
                item.metric,
                item.value,
              ]
                .map((evidence) => `${evidence.chunk_id}:${evidence.value}`)
                .join("|")
            : isEvidenceValue(item)
              ? `${item.chunk_id}:${item.value}`
              : String(item);
          if (isResultEvidence(item)) {
            return (
              <span
                className="rounded border border-slate-200 px-2 py-1"
                key={key}
              >
                {evidenceLabel(item.model)} / {evidenceLabel(item.dataset)} /{" "}
                {evidenceLabel(item.metric)}: {evidenceLabel(item.value)}
              </span>
            );
          }
          return (
            <span key={key}>
              {isEvidenceValue(item) ? evidenceLabel(item) : String(item)}
            </span>
          );
        })}
      </div>
    );
  }
  return <span>{String(value)}</span>;
}

const extractionFieldLabels: Record<string, string> = {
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

export default function DocumentLibrary() {
  const { activeProjectId: projectId } = useProjectContext();
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [openDocumentId, setOpenDocumentId] = useState("");
  const [chunks, setChunks] = useState<ChunkRecord[]>([]);
  const [extractionDocumentId, setExtractionDocumentId] = useState("");
  const [extraction, setExtraction] = useState<ExtractionRecord | null>(null);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [comparison, setComparison] = useState<CompareResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const refreshDocuments = useCallback(async () => {
    if (isDemoMode) {
      setDocuments(demoDocuments);
      return;
    }
    if (!apiUrl || !projectId) {
      setDocuments([]);
      return;
    }
    const response = await fetch(`${apiUrl}/projects/${projectId}/documents`);
    if (!response.ok) throw new Error(await responseError(response));
    setDocuments((await response.json()) as DocumentRecord[]);
  }, [projectId]);

  useEffect(() => {
    void refreshDocuments().catch((requestError: unknown) => {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to load documents.",
      );
    });
  }, [refreshDocuments]);

  useEffect(() => {
    if (isDemoMode) return;
    if (!documents.some((document) => ["queued", "processing"].includes(document.status))) {
      return;
    }
    const timer = window.setInterval(() => {
      void refreshDocuments().catch((requestError: unknown) => {
        setError(
          requestError instanceof Error
            ? requestError.message
            : "Unable to refresh documents.",
        );
      });
    }, 2000);
    return () => window.clearInterval(timer);
  }, [documents, refreshDocuments]);

  useEffect(() => {
    if (
      isDemoMode ||
      !apiUrl ||
      !extractionDocumentId ||
      !["pending", "processing"].includes(extraction?.status ?? "")
    ) {
      return;
    }
    const timer = window.setInterval(() => {
      void fetch(`${apiUrl}/documents/${extractionDocumentId}/extraction`)
        .then(async (response) => {
          if (!response.ok) throw new Error(await responseError(response));
          setExtraction((await response.json()) as ExtractionRecord);
        })
        .catch((requestError: unknown) => {
          setError(
            requestError instanceof Error
              ? requestError.message
              : "Unable to refresh paper extraction.",
          );
        });
    }, 2000);
    return () => window.clearInterval(timer);
  }, [extraction?.status, extractionDocumentId]);

  async function uploadDocument(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isDemoMode || !apiUrl || !projectId || !file) return;
    setBusy(true);
    setError("");
    const body = new FormData();
    body.append("file", file);
    try {
      const response = await fetch(`${apiUrl}/projects/${projectId}/documents`, {
        method: "POST",
        body,
      });
      if (!response.ok) throw new Error(await responseError(response));
      setFile(null);
      const input = document.getElementById("document-file");
      if (input instanceof HTMLInputElement) input.value = "";
      await refreshDocuments();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to upload document.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function showChunks(documentId: string) {
    if (isDemoMode) {
      setChunks(demoChunks);
      setOpenDocumentId(documentId);
      return;
    }
    if (!apiUrl) return;
    setError("");
    try {
      const response = await fetch(`${apiUrl}/documents/${documentId}/chunks`);
      if (!response.ok) throw new Error(await responseError(response));
      setChunks((await response.json()) as ChunkRecord[]);
      setOpenDocumentId(documentId);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to load document chunks.",
      );
    }
  }

  async function showExtraction(documentId: string) {
    if (isDemoMode) return;
    if (!apiUrl) return;
    setError("");
    try {
      const response = await fetch(`${apiUrl}/documents/${documentId}/extraction`);
      if (!response.ok) throw new Error(await responseError(response));
      setExtraction((await response.json()) as ExtractionRecord);
      setExtractionDocumentId(documentId);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to load paper extraction.",
      );
    }
  }

  async function reextractDocument(documentId: string) {
    if (isDemoMode) return;
    if (!apiUrl) return;
    setBusy(true);
    setError("");
    try {
      const response = await fetch(
        `${apiUrl}/documents/${documentId}/extraction`,
        { method: "POST" },
      );
      if (!response.ok) throw new Error(await responseError(response));
      setExtraction((await response.json()) as ExtractionRecord);
      setExtractionDocumentId(documentId);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to extract paper fields.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function comparePapers() {
    if (isDemoMode) return;
    if (!apiUrl || !projectId || compareIds.length < 2) return;
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`${apiUrl}/projects/${projectId}/compare`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ document_ids: compareIds }),
      });
      if (!response.ok) throw new Error(await responseError(response));
      setComparison((await response.json()) as CompareResponse);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to compare papers.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function deleteDocument(documentId: string) {
    if (isDemoMode) return;
    if (!apiUrl) return;
    setError("");
    try {
      const response = await fetch(`${apiUrl}/documents/${documentId}`, {
        method: "DELETE",
      });
      if (!response.ok) throw new Error(await responseError(response));
      setDocuments((current) =>
        current.filter((document) => document.id !== documentId),
      );
      if (openDocumentId === documentId) {
        setOpenDocumentId("");
        setChunks([]);
      }
      if (extractionDocumentId === documentId) {
        setExtractionDocumentId("");
        setExtraction(null);
      }
      setCompareIds((current) => current.filter((id) => id !== documentId));
      setComparison(null);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to delete document.",
      );
    }
  }

  return (
    <div className="page-stack">
      <div className="page-heading">
        <p className="eyebrow">WORKSPACE</p>
        <h1>Research Library</h1>
        <p className="page-description">Manage project documents and inspect their indexed source chunks.</p>
      </div>
      <section aria-labelledby="documents-heading" className="library-panel">
        <div className="section-heading">
          <div>
            <p className="eyebrow">SOURCE MATERIAL</p>
            <h2 id="documents-heading">Project documents</h2>
          </div>
          <span className="document-count">
            {isDemoMode ? `${documents.length} examples` : `${documents.length} documents`}
          </span>
        </div>
      <form id="upload-document" className="upload-panel" onSubmit={uploadDocument}>
        <div className="min-w-0 flex-1">
          <label className="mb-2 block text-sm font-medium" htmlFor="document-file">
            Upload PDF, DOCX, or TXT (max 25 MiB)
          </label>
          <input
            accept=".pdf,.docx,.txt"
            className="block w-full rounded-lg border border-slate-300 px-3 py-2"
            disabled={isDemoMode}
            id="document-file"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            type="file"
          />
        </div>
        <button
          className="button button-primary"
          disabled={isDemoMode || busy || !projectId || !file}
          title={isDemoMode ? "Uploads are disabled in Demo mode" : undefined}
          type="submit"
        >
          <Upload size={16} />
          Upload document
        </button>
      </form>
      {isDemoMode && (
        <p className="demo-notice">Demo files are illustrative and cannot be changed.</p>
      )}

      {error && (
        <p className="mt-4 text-sm text-rose-700" role="alert">
          {error}
        </p>
      )}

      <div className="mt-5 space-y-3">
        {documents.length === 0 ? (
          <p className="text-sm text-slate-500">
            {projectId ? "No documents in this project yet." : "Create or select a project to upload documents."}
          </p>
        ) : (
          documents.map((document) => (
            <article
              className="library-document-card rounded-lg border border-slate-200 p-4"
              key={document.id}
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="break-all font-medium">{document.filename}</p>
                  <p className="mt-1 text-sm text-slate-600">
                    {document.status}
                    {document.page_count !== null &&
                      ` · ${document.page_count} pages`}
                  </p>
                </div>
                <div className="flex gap-3">
                  {document.status === "ready" && (
                    <button
                      className="text-sm font-medium text-cyan-800 hover:underline"
                      onClick={() => void showChunks(document.id)}
                      type="button"
                    >
                      View chunks
                    </button>
                  )}
                  <button
                    className="text-sm font-medium text-rose-700 hover:underline"
                    disabled={isDemoMode}
                    title={isDemoMode ? "Delete is disabled in Demo mode" : undefined}
                    onClick={() => void deleteDocument(document.id)}
                    type="button"
                  >
                    Delete
                  </button>
                </div>
              </div>
              {document.error && (
                <p className="mt-2 text-sm text-rose-700">{document.error}</p>
              )}
              {document.status === "ready" && (
                <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
                  <button
                    className="text-sm font-medium text-cyan-800 hover:underline"
                    disabled={isDemoMode}
                    title={isDemoMode ? "Extraction is disabled in Demo mode" : undefined}
                    onClick={() => void showExtraction(document.id)}
                    type="button"
                  >
                    View extraction
                  </button>
                  <label className="flex items-center gap-2 text-sm text-slate-700">
                    <input
                      checked={compareIds.includes(document.id)}
                      disabled={
                        isDemoMode ||
                        (!compareIds.includes(document.id) && compareIds.length >= 8)
                      }
                      onChange={(event) => {
                        setCompareIds((current) =>
                          event.target.checked
                            ? [...current, document.id]
                            : current.filter((id) => id !== document.id),
                        );
                        setComparison(null);
                      }}
                      type="checkbox"
                    />
                    Compare
                  </label>
                </div>
              )}
              {extractionDocumentId === document.id && extraction && (
                <div className="mt-4 rounded-lg bg-slate-50 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="font-semibold">Paper extraction</p>
                      <p className="text-sm text-slate-600">
                        {extraction.status}
                        {extraction.model ? ` · ${extraction.model}` : ""}
                        {` · ${extraction.dropped_count} unsupported values dropped`}
                      </p>
                    </div>
                    <button
                      className="text-sm font-medium text-cyan-800 hover:underline disabled:opacity-50"
                      disabled={isDemoMode || busy || document.status !== "ready"}
                      onClick={() => void reextractDocument(document.id)}
                      type="button"
                    >
                      Re-extract
                    </button>
                  </div>
                  {extraction.fields && (
                    <dl className="mt-4 space-y-3">
                      {Object.entries(extractionFieldLabels).map(([field, label]) => (
                        <div
                          className="grid gap-1 border-t border-slate-200 pt-3 sm:grid-cols-[8rem_1fr]"
                          key={field}
                        >
                          <dt className="text-sm font-medium text-slate-700">{label}</dt>
                          <dd className="text-sm">
                            {extractionValue(extraction.fields?.[field as keyof ExtractionFields])}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  )}
                  {["pending", "processing"].includes(extraction.status) && (
                    <p className="mt-3 text-sm text-slate-500">
                      Extraction is running. This view refreshes automatically.
                    </p>
                  )}
                </div>
              )}
              {openDocumentId === document.id && (
                <div className="mt-4 space-y-3">
                  {chunks.length === 0 ? (
                    <p className="text-sm text-slate-500">No chunks found.</p>
                  ) : (
                    chunks.map((chunk) => (
                      <div
                        className="rounded-lg bg-slate-50 p-4"
                        key={chunk.id}
                      >
                        <p className="text-sm font-semibold">
                          {chunk.section}
                          {chunk.page_start !== null &&
                            ` · pages ${chunk.page_start}-${chunk.page_end}`}
                          {` · ${chunk.token_count} tokens`}
                        </p>
                        <p className="mt-2 whitespace-pre-wrap text-sm text-slate-700">
                          {chunk.text}
                        </p>
                      </div>
                    ))
                  )}
                </div>
              )}
            </article>
          ))
        )}
      </div>
      {projectId && (
        <section className="mt-6 border-t border-slate-200 pt-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="font-semibold">Paper comparison</h3>
              <p className="text-sm text-slate-600">
                Select 2-8 ready papers. Hover evidence values to see the quote and page.
              </p>
            </div>
            <button
              className="rounded-lg bg-cyan-800 px-4 py-2 font-semibold text-white hover:bg-cyan-900 disabled:opacity-50"
              disabled={isDemoMode || busy || compareIds.length < 2}
              onClick={() => void comparePapers()}
              type="button"
            >
              Compare {compareIds.length || ""}
            </button>
          </div>
          {comparison && (
            <div className="mt-4 overflow-x-auto">
              <table className="min-w-full border-collapse text-left text-sm">
                <thead>
                  <tr>
                    <th className="border-b border-slate-300 p-3">Field</th>
                    {comparison.columns.map((column) => (
                      <th
                        className="min-w-52 border-b border-slate-300 p-3"
                        key={column.document_id}
                      >
                        {column.filename}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {comparison.rows.map((row) => (
                    <tr key={row.field}>
                      <th className="border-b border-slate-200 p-3 font-medium">
                        {extractionFieldLabels[row.field] ?? row.field}
                      </th>
                      {comparison.columns.map((column) => (
                        <td
                          className="border-b border-slate-200 p-3 align-top"
                          key={column.document_id}
                        >
                          {extractionValue(row.values[column.document_id])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
      {projectId && <ProjectChat key={projectId} projectId={projectId} />}
      </section>
    </div>
  );
}
