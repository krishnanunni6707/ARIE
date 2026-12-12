"use client";

import {
  BookmarkPlus,
  Check,
  Clipboard,
  FileText,
  LoaderCircle,
  Search,
  Sparkles,
} from "lucide-react";
import { type FormEvent, useState } from "react";
import { Badge, Card } from "../components/ui";
import { isDemoMode, useProjectContext } from "../project-context";
import {
  apiUrl,
  paperKey,
  responseError,
  type DocumentResponse,
  type Paper,
  type ProviderStatus,
  type RelatedResponse,
  type SavedPaperResponse,
  type SearchResponse,
} from "../scholar";
import { demoSearchPapers } from "../../src/demo/papers";

const sourceNames: Record<Paper["source"], string> = {
  openalex: "OpenAlex",
  arxiv: "arXiv",
  semantic_scholar: "Semantic Scholar",
};

const wait = (milliseconds: number) =>
  new Promise((resolve) => window.setTimeout(resolve, milliseconds));

export default function DiscoverPage() {
  const { activeProjectId, activeProject } = useProjectContext();
  const [query, setQuery] = useState("");
  const [yearFrom, setYearFrom] = useState("");
  const [yearTo, setYearTo] = useState("");
  const [minimumCitations, setMinimumCitations] = useState("");
  const [openAccess, setOpenAccess] = useState(false);
  const [sources, setSources] = useState<Paper["source"][]>([
    "openalex",
    "arxiv",
    "semantic_scholar",
  ]);
  const [results, setResults] = useState<Paper[]>([]);
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [saved, setSaved] = useState<Record<string, SavedPaperResponse>>({});
  const [summaries, setSummaries] = useState<Record<string, string | null>>({});
  const [related, setRelated] = useState<Record<string, RelatedResponse>>({});
  const [busy, setBusy] = useState<Record<string, boolean>>({});
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [cacheHit, setCacheHit] = useState(false);
  const [rerankError, setRerankError] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [documentStatus, setDocumentStatus] = useState("");
  const invalidYearRange =
    Boolean(yearFrom && yearTo) && Number(yearFrom) > Number(yearTo);

  function setBusyFor(key: string, value: boolean) {
    setBusy((current) => ({ ...current, [key]: value }));
  }

  async function searchPapers(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedQuery = query.trim();
    if (!trimmedQuery || loading) return;
    setLoading(true);
    setSearched(true);
    setError("");
    setNotice("");
    setCacheHit(false);
    setRerankError("");
    if (isDemoMode) {
      setResults(demoSearchPapers);
      setProviders([]);
      setLoading(false);
      return;
    }
    if (!apiUrl) {
      setError("Set NEXT_PUBLIC_API_URL to the backend URL.");
      setResults([]);
      setLoading(false);
      return;
    }
    const params = new URLSearchParams({ q: trimmedQuery });
    if (yearFrom) params.set("year_from", yearFrom);
    if (yearTo) params.set("year_to", yearTo);
    if (minimumCitations) params.set("min_citations", minimumCitations);
    if (openAccess) params.set("open_access", "true");
    params.set("sources", sources.join(","));
    try {
      const response = await fetch(`${apiUrl}/discover/search?${params}`);
      if (!response.ok) throw new Error(await responseError(response));
      const data = (await response.json()) as SearchResponse;
      setResults(data.results);
      setProviders(data.providers);
      setCacheHit(data.cache_hit);
      setRerankError(data.rerank_error ?? "");
    } catch (requestError) {
      setResults([]);
      setProviders([]);
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to search scholarly sources.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function savePaper(paper: Paper): Promise<SavedPaperResponse> {
    if (isDemoMode) throw new Error("Saving is disabled for demo samples.");
    if (!apiUrl) throw new Error("Set NEXT_PUBLIC_API_URL to the backend URL.");
    if (!activeProjectId) throw new Error("Select a project before saving a paper.");
    const key = paperKey(paper);
    const knownSaved = saved[key];
    if (knownSaved) return knownSaved;
    const response = await fetch(
      `${apiUrl}/projects/${activeProjectId}/saved-papers`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ paper, tags: [] }),
      },
    );
    if (!response.ok) throw new Error(await responseError(response));
    const savedPaper = (await response.json()) as SavedPaperResponse;
    setSaved((current) => ({ ...current, [key]: savedPaper }));
    return savedPaper;
  }

  async function handleSave(paper: Paper) {
    const key = paperKey(paper);
    setBusyFor(key, true);
    setError("");
    setNotice("");
    try {
      const savedPaper = await savePaper(paper);
      setNotice(`Saved “${savedPaper.title ?? "paper"}” to ${activeProject?.name ?? "the project"} library.`);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to save this paper.");
    } finally {
      setBusyFor(key, false);
    }
  }

  async function handleCite(paper: Paper) {
    const key = paperKey(paper);
    setBusyFor(key, true);
    setError("");
    setNotice("");
    try {
      if (isDemoMode) {
        throw new Error("Citation export is unavailable for demo samples.");
      }
      if (!apiUrl) throw new Error("Set NEXT_PUBLIC_API_URL to the backend URL.");
      const savedPaper = await savePaper(paper);
      const response = await fetch(`${apiUrl}/papers/bibtex`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ paper_id: savedPaper.id }),
      });
      if (!response.ok) throw new Error(await responseError(response));
      const body = (await response.json()) as { bibtex: string };
      await navigator.clipboard.writeText(body.bibtex);
      setNotice("BibTeX copied to the clipboard.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to copy BibTeX.");
    } finally {
      setBusyFor(key, false);
    }
  }

  async function handleSummary(paper: Paper) {
    const key = paperKey(paper);
    setBusyFor(`summary:${key}`, true);
    setError("");
    try {
      if (!paper.abstract) {
        setSummaries((current) => ({ ...current, [key]: null }));
        return;
      }
      if (isDemoMode) {
        setSummaries((current) => ({ ...current, [key]: paper.abstract }));
        return;
      }
      if (!apiUrl) throw new Error("Set NEXT_PUBLIC_API_URL to the backend URL.");
      const response = await fetch(`${apiUrl}/papers/summary`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: paper.title, abstract: paper.abstract }),
      });
      if (!response.ok) throw new Error(await responseError(response));
      const body = (await response.json()) as { summary: string | null };
      setSummaries((current) => ({ ...current, [key]: body.summary }));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to summarize this abstract.");
    } finally {
      setBusyFor(`summary:${key}`, false);
    }
  }

  async function handleRelated(paper: Paper) {
    const key = paperKey(paper);
    if (!paper.doi) return;
    setBusyFor(`related:${key}`, true);
    setError("");
    try {
      if (isDemoMode) {
        setRelated((current) => ({
          ...current,
          [key]: {
            results: [],
            provider: {
              source: "semantic_scholar",
              status: "skipped",
              message: "Recommendations are not available for demo samples.",
              result_count: 0,
            },
          },
        }));
        return;
      }
      if (!apiUrl) throw new Error("Set NEXT_PUBLIC_API_URL to the backend URL.");
      const response = await fetch(
        `${apiUrl}/discover/related?doi=${encodeURIComponent(paper.doi)}`,
      );
      if (!response.ok) throw new Error(await responseError(response));
      const relatedResponse = (await response.json()) as RelatedResponse;
      setRelated((current) => ({
        ...current,
        [key]: relatedResponse,
      }));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to load recommendations.");
    } finally {
      setBusyFor(`related:${key}`, false);
    }
  }

  async function handleAddToDocuments(paper: Paper) {
    const key = paperKey(paper);
    setBusyFor(`document:${key}`, true);
    setError("");
    setNotice("");
    setDocumentStatus("");
    try {
      if (isDemoMode) throw new Error("Adding demo samples to documents is disabled.");
      if (!apiUrl) throw new Error("Set NEXT_PUBLIC_API_URL to the backend URL.");
      if (!activeProjectId) throw new Error("Select a project before importing a paper.");
      if (!paper.oa_pdf_url) throw new Error("This paper has no open-access PDF.");
      const savedPaper = await savePaper(paper);
      const response = await fetch(
        `${apiUrl}/projects/${activeProjectId}/saved-papers/${savedPaper.id}/add-to-documents`,
        { method: "POST" },
      );
      if (!response.ok) throw new Error(await responseError(response));
      const document = (await response.json()) as DocumentResponse;
      setNotice(`Added ${document.filename} to Documents; indexing has started.`);
      let currentStatus = document.status;
      for (let attempt = 0; attempt < 60 && !["ready", "failed"].includes(currentStatus); attempt += 1) {
        await wait(1000);
        const documentsResponse = await fetch(
          `${apiUrl}/projects/${activeProjectId}/documents`,
        );
        if (!documentsResponse.ok) throw new Error(await responseError(documentsResponse));
        const documents = (await documentsResponse.json()) as DocumentResponse[];
        const current = documents.find((item) => item.id === document.id);
        if (current) {
          currentStatus = current.status;
          setDocumentStatus(
            current.status === "failed"
              ? `Import failed: ${current.error ?? "the ingestion pipeline reported an error."}`
              : `Document status: ${current.status}.`,
          );
        }
      }
      if (currentStatus === "ready") setDocumentStatus("Document is ready in the Research Library.");
      if (currentStatus === "failed") {
        setDocumentStatus("Document ingestion failed. Check the Research Library for details.");
      }
      if (currentStatus !== "ready" && currentStatus !== "failed") {
        setDocumentStatus("Ingestion is still running. Check the Research Library for status.");
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to add this paper to documents.");
    } finally {
      setBusyFor(`document:${key}`, false);
    }
  }

  function toggleSource(source: Paper["source"]) {
    setSources((current) =>
      current.includes(source)
        ? current.filter((value) => value !== source)
        : [...current, source],
    );
  }

  return (
    <div className="page-stack">
      <div className="page-heading">
        <p className="eyebrow">SCHOLARLY DISCOVERY</p>
        <h1>Discover Papers</h1>
        <p className="page-description">
          Search scholarly metadata across OpenAlex, arXiv, and Semantic Scholar.
        </p>
      </div>
      {isDemoMode && <Badge tone="amber">Demo data · sample papers only</Badge>}

      <Card className="p-5">
        <form className="space-y-4" id="paper-search" onSubmit={searchPapers}>
          <label className="block">
            <span className="mb-2 block font-semibold">Research question or keywords</span>
            <span className="flex gap-2">
              <input
                className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2.5"
                maxLength={300}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="e.g. retrieval augmented generation"
                required
                value={query}
              />
              <button
                className="button button-primary"
                disabled={loading || !query.trim() || sources.length === 0 || invalidYearRange}
                type="submit"
              >
                {loading ? <LoaderCircle aria-hidden="true" className="animate-spin" size={16} /> : <Search aria-hidden="true" size={16} />}
                Search
              </button>
            </span>
          </label>
          <div className="grid gap-3 md:grid-cols-3">
            <label className="text-sm">
              <span className="mb-1 block">Year from</span>
              <input
                className="w-full rounded-lg border border-slate-300 px-3 py-2"
                max="2100"
                min="1900"
                onChange={(event) => setYearFrom(event.target.value)}
                placeholder="Any"
                type="number"
                value={yearFrom}
              />
            </label>
            <label className="text-sm">
              <span className="mb-1 block">Year to</span>
              <input
                className="w-full rounded-lg border border-slate-300 px-3 py-2"
                max="2100"
                min="1900"
                onChange={(event) => setYearTo(event.target.value)}
                placeholder="Any"
                type="number"
                value={yearTo}
              />
            </label>
            <label className="text-sm">
              <span className="mb-1 block">Minimum citations</span>
              <input
                className="w-full rounded-lg border border-slate-300 px-3 py-2"
                min="0"
                max="10000000"
                onChange={(event) => setMinimumCitations(event.target.value)}
                placeholder="Any"
                type="number"
                value={minimumCitations}
              />
            </label>
          </div>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
            <label className="flex items-center gap-2 text-sm">
              <input
                checked={openAccess}
                onChange={(event) => setOpenAccess(event.target.checked)}
                type="checkbox"
              />
              Open access only
            </label>
            <fieldset className="flex flex-wrap gap-4">
              <legend className="sr-only">Search providers</legend>
              {(Object.keys(sourceNames) as Paper["source"][]).map((source) => (
                <label className="flex items-center gap-2 text-sm" key={source}>
                  <input
                    checked={sources.includes(source)}
                    onChange={() => toggleSource(source)}
                    type="checkbox"
                  />
                  {sourceNames[source]}
                </label>
              ))}
            </fieldset>
          </div>
          {invalidYearRange && (
            <p className="text-sm text-rose-700" role="alert">
              The start year must not be after the end year.
            </p>
          )}
        </form>
      </Card>

      {error && <p className="inline-error" role="alert">{error}</p>}
      {notice && <p className="success-message" role="status">{notice}</p>}
      {documentStatus && <p className="text-sm text-slate-700" role="status">{documentStatus}</p>}

      {!isDemoMode && providers.length > 0 && (
        <Card className="p-4">
          <div className="section-heading">
            <h2 className="panel-title">Provider status</h2>
            {cacheHit && <Badge tone="indigo">Served from 24-hour cache</Badge>}
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            {providers.map((provider) => (
              <span className="inline-flex items-center gap-2 rounded-full bg-slate-100 px-3 py-1.5 text-xs" key={provider.source}>
                <Badge tone={provider.status === "ok" ? "success" : provider.status === "skipped" ? "amber" : "neutral"}>
                  {provider.status}
                </Badge>
                <span className="font-medium">{sourceNames[provider.source as Paper["source"]] ?? provider.source}</span>
                {provider.message && <span className="text-slate-600">{provider.message}</span>}
                {provider.status === "ok" && <span>({provider.result_count})</span>}
              </span>
            ))}
          </div>
          {rerankError && <p className="mt-3 text-sm text-amber-800">{rerankError}</p>}
        </Card>
      )}

      <div className="section-heading">
        <div>
          <p className="eyebrow">RESULTS</p>
          <h2>Scholarly papers</h2>
        </div>
        <span className="document-count">
          {loading ? "Searching…" : `${results.length} ${results.length === 1 ? "paper" : "papers"}`}
        </span>
      </div>

      {loading ? (
        <Card className="p-8 text-center text-slate-600">
          <LoaderCircle aria-hidden="true" className="mx-auto mb-2 animate-spin" size={22} />
          Searching selected scholarly providers…
        </Card>
      ) : results.length === 0 ? (
        <Card className="p-8 text-center">
          <Search aria-hidden="true" className="mx-auto mb-3 text-slate-400" size={25} />
          <h3 className="font-semibold">{searched ? "No papers found" : "Start a paper search"}</h3>
          <p className="mt-1 text-sm text-slate-600">
            {searched ? "Try broader terms or adjust the filters." : "Search results will contain provider metadata only."}
          </p>
        </Card>
      ) : (
        <div className="space-y-4">
          {results.map((paper) => {
            const key = paperKey(paper);
            const savedPaper = saved[key];
            const searchBusy = Boolean(busy[key]);
            return (
              <article className="surface-card space-y-4 p-5" key={key}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="mb-2 flex flex-wrap gap-2">
                      <Badge tone="indigo">{sourceNames[paper.source]}</Badge>
                      {paper.year !== null && <Badge>{paper.year}</Badge>}
                      {paper.oa_pdf_url && <Badge tone="success">Open-access PDF</Badge>}
                    </div>
                    <h3 className="text-lg font-semibold leading-snug">
                      {paper.url ? (
                        <a className="hover:text-indigo-700 hover:underline" href={paper.url} rel="noreferrer" target="_blank">
                          {paper.title ?? "Title unavailable"}
                        </a>
                      ) : paper.title ?? "Title unavailable"}
                    </h3>
                    <p className="mt-1 text-sm text-slate-600">
                      {paper.authors?.join(", ") ?? "Author metadata unavailable"}
                      {paper.venue ? ` · ${paper.venue}` : ""}
                      {paper.citation_count !== null ? ` · ${paper.citation_count} citations` : ""}
                    </p>
                    {paper.doi && <p className="mt-1 break-all text-xs text-slate-500">DOI: {paper.doi}</p>}
                  </div>
                </div>
                <p className="text-sm leading-6 text-slate-700">
                  {paper.abstract ?? "Abstract unavailable from this provider."}
                </p>
                <div className="flex flex-wrap gap-2">
                  {paper.oa_pdf_url && (
                    <a className="button button-secondary" href={paper.oa_pdf_url} rel="noreferrer" target="_blank">
                      <FileText aria-hidden="true" size={15} /> View PDF
                    </a>
                  )}
                  <button
                    className="button button-secondary"
                    disabled={isDemoMode || !activeProjectId || searchBusy || Boolean(savedPaper)}
                    onClick={() => void handleSave(paper)}
                    type="button"
                  >
                    {savedPaper ? <Check aria-hidden="true" size={15} /> : <BookmarkPlus aria-hidden="true" size={15} />}
                    {savedPaper ? "Saved to Library" : "Save to Library"}
                  </button>
                  <button
                    className="button button-secondary"
                    disabled={isDemoMode || searchBusy || !activeProjectId}
                    onClick={() => void handleCite(paper)}
                    type="button"
                  >
                    <Clipboard aria-hidden="true" size={15} /> Cite · copy BibTeX
                  </button>
                  <button
                    className="button button-secondary"
                    disabled={Boolean(busy[`summary:${key}`])}
                    onClick={() => void handleSummary(paper)}
                    type="button"
                  >
                    {busy[`summary:${key}`] ? <LoaderCircle aria-hidden="true" className="animate-spin" size={15} /> : <Sparkles aria-hidden="true" size={15} />}
                    AI Summary
                  </button>
                  {paper.oa_pdf_url && (
                    <button
                      className="button button-primary"
                      disabled={isDemoMode || !activeProjectId || Boolean(busy[`document:${key}`])}
                      onClick={() => void handleAddToDocuments(paper)}
                      type="button"
                    >
                      {busy[`document:${key}`] ? <LoaderCircle aria-hidden="true" className="animate-spin" size={15} /> : <FileText aria-hidden="true" size={15} />}
                      Add to Documents
                    </button>
                  )}
                  {paper.doi && (
                    <button
                      className="button button-secondary"
                      disabled={Boolean(busy[`related:${key}`])}
                      onClick={() => void handleRelated(paper)}
                      type="button"
                    >
                      Recommendations
                    </button>
                  )}
                </div>
                {key in summaries && (
                  <div className="rounded-lg bg-indigo-50 p-4 text-sm">
                    <p className="mb-1 font-semibold">AI Summary · from abstract only</p>
                    <p>{summaries[key] ?? "No abstract is available to summarize."}</p>
                  </div>
                )}
                {related[key] && (
                  <div className="rounded-lg bg-slate-50 p-4">
                    <p className="mb-2 text-sm font-semibold">Recommendations · {related[key].provider.status}</p>
                    {related[key].provider.message && (
                      <p className="mb-2 text-sm text-slate-600">{related[key].provider.message}</p>
                    )}
                    {related[key].results.length === 0 ? (
                      <p className="text-sm text-slate-600">No recommendations returned.</p>
                    ) : (
                      <ul className="list-disc space-y-1 pl-5 text-sm">
                        {related[key].results.map((recommendation) => (
                          <li key={paperKey(recommendation)}>{recommendation.title ?? "Title unavailable"}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
