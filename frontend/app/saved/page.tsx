"use client";

import {
  Bookmark,
  Download,
  FileText,
  LoaderCircle,
  Network,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Badge, Card } from "../components/ui";
import { isDemoMode, useProjectContext } from "../project-context";
import {
  apiUrl,
  paperKey,
  responseError,
  type ProviderStatus,
  type RelatedResponse,
  type SavedPaperResponse,
} from "../scholar";
import { demoSavedPapers } from "../../src/demo/papers";

type GraphResponse = {
  nodes: SavedPaperResponse[];
  edges: { source: string; target: string }[];
};

const providerName: Record<string, string> = {
  openalex: "OpenAlex",
  arxiv: "arXiv",
  semantic_scholar: "Semantic Scholar",
};

function graphPosition(index: number, count: number) {
  const angle = (2 * Math.PI * index) / Math.max(count, 1) - Math.PI / 2;
  const radius = count < 2 ? 0 : Math.min(170, 45 + count * 13);
  return {
    x: 220 + Math.cos(angle) * radius,
    y: 200 + Math.sin(angle) * radius,
  };
}

export default function SavedPage() {
  const { activeProjectId, activeProject } = useProjectContext();
  const [papers, setPapers] = useState<SavedPaperResponse[]>([]);
  const [graph, setGraph] = useState<GraphResponse>({ nodes: [], edges: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");
  const [recommendations, setRecommendations] = useState<
    Record<string, RelatedResponse>
  >({});
  const [recommendationStatus, setRecommendationStatus] = useState<
    Record<string, ProviderStatus>
  >({});

  const loadSavedPapers = useCallback(async () => {
    if (isDemoMode) {
      setPapers(demoSavedPapers);
      setGraph({ nodes: demoSavedPapers, edges: [] });
      setLoading(false);
      return;
    }
    if (!activeProjectId || !apiUrl) {
      setPapers([]);
      setGraph({ nodes: [], edges: [] });
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [papersResponse, graphResponse] = await Promise.all([
        fetch(`${apiUrl}/projects/${activeProjectId}/saved-papers`),
        fetch(`${apiUrl}/projects/${activeProjectId}/citation-graph`),
      ]);
      if (!papersResponse.ok) throw new Error(await responseError(papersResponse));
      if (!graphResponse.ok) throw new Error(await responseError(graphResponse));
      setPapers((await papersResponse.json()) as SavedPaperResponse[]);
      setGraph((await graphResponse.json()) as GraphResponse);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to load saved papers.");
      setPapers([]);
      setGraph({ nodes: [], edges: [] });
    } finally {
      setLoading(false);
    }
  }, [activeProjectId]);

  useEffect(() => {
    void loadSavedPapers();
  }, [loadSavedPapers]);

  const graphNodes = graph.nodes;
  const positions = useMemo(
    () => new Map(graphNodes.map((paper, index) => [paper.id, graphPosition(index, graphNodes.length)])),
    [graphNodes],
  );

  async function deletePaper(paper: SavedPaperResponse) {
    if (isDemoMode || !apiUrl || !activeProjectId) return;
    setBusy(paper.id);
    setError("");
    setNotice("");
    try {
      const response = await fetch(
        `${apiUrl}/projects/${activeProjectId}/saved-papers/${paper.id}`,
        { method: "DELETE" },
      );
      if (!response.ok) throw new Error(await responseError(response));
      setNotice(`Removed “${paper.title ?? "paper"}” from Saved Papers.`);
      await loadSavedPapers();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to remove the paper.");
    } finally {
      setBusy("");
    }
  }

  async function exportBibtex() {
    if (!papers.length) return;
    setBusy("export");
    setError("");
    setNotice("");
    try {
      if (isDemoMode) {
        throw new Error("Citation export is unavailable for demo samples.");
      }
      if (!apiUrl) throw new Error("Set NEXT_PUBLIC_API_URL to the backend URL.");
      const entries = await Promise.all(
        papers.map(async (paper) => {
          const response = await fetch(`${apiUrl}/papers/bibtex`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ paper_id: paper.id }),
          });
          if (!response.ok) throw new Error(await responseError(response));
          return ((await response.json()) as { bibtex: string }).bibtex;
        }),
      );
      const blob = new Blob([`${entries.join("\n\n")}\n`], {
        type: "application/x-bibtex;charset=utf-8",
      });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "arie-citations.bib";
      anchor.click();
      URL.revokeObjectURL(url);
      setNotice(`Exported ${entries.length} citation${entries.length === 1 ? "" : "s"} as BibTeX.`);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to export citations.");
    } finally {
      setBusy("");
    }
  }

  async function loadRecommendations(paper: SavedPaperResponse) {
    if (!paper.doi || isDemoMode || !apiUrl) return;
    setBusy(`related:${paper.id}`);
    setError("");
    try {
      const response = await fetch(
        `${apiUrl}/discover/related?doi=${encodeURIComponent(paper.doi)}`,
      );
      if (!response.ok) throw new Error(await responseError(response));
      const result = (await response.json()) as RelatedResponse;
      setRecommendations((current) => ({ ...current, [paper.id]: result }));
      setRecommendationStatus((current) => ({
        ...current,
        [paper.id]: result.provider,
      }));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to load recommendations.");
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="page-stack">
      <div className="page-heading">
        <p className="eyebrow">YOUR RESEARCH</p>
        <h1>Saved Papers</h1>
        <p className="page-description">
          Papers saved to {activeProject?.name ?? "your active project"}.
        </p>
      </div>
      {isDemoMode && <Badge tone="amber">Demo data · sample library</Badge>}
      {error && <p className="inline-error" role="alert">{error}</p>}
      {notice && <p className="success-message" role="status">{notice}</p>}

      <div className="section-heading">
        <div>
          <p className="eyebrow">LIBRARY</p>
          <h2>Saved papers</h2>
        </div>
        <button
          className="button button-primary"
          disabled={loading || papers.length === 0 || busy === "export" || isDemoMode}
          onClick={() => void exportBibtex()}
          type="button"
        >
          {busy === "export" ? <LoaderCircle aria-hidden="true" className="animate-spin" size={16} /> : <Download aria-hidden="true" size={16} />}
          Export Citations (.bib)
        </button>
      </div>

      {loading ? (
        <Card className="p-8 text-center text-slate-600">
          <LoaderCircle aria-hidden="true" className="mx-auto mb-2 animate-spin" size={22} />
          Loading saved papers…
        </Card>
      ) : papers.length === 0 ? (
        <Card className="p-8 text-center">
          <Bookmark aria-hidden="true" className="mx-auto mb-3 text-slate-400" size={25} />
          <h3 className="font-semibold">No saved papers yet</h3>
          <p className="mt-1 text-sm text-slate-600">
            Save papers from Discover Papers to build this project library.
          </p>
        </Card>
      ) : (
        <div className="space-y-3">
          {papers.map((paper) => {
            const related = recommendations[paper.id];
            return (
              <article className="surface-card space-y-3 p-5" key={paper.id}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="mb-2 flex flex-wrap gap-2">
                      <Badge tone="indigo">{providerName[paper.source]}</Badge>
                      {paper.year !== null && <Badge>{paper.year}</Badge>}
                      {paper.tags.map((tag) => <Badge key={tag}>{tag}</Badge>)}
                    </div>
                    <h3 className="text-lg font-semibold">
                      {paper.url ? (
                        <a className="hover:text-indigo-700 hover:underline" href={paper.url} rel="noreferrer" target="_blank">
                          {paper.title ?? "Title unavailable"}
                        </a>
                      ) : paper.title ?? "Title unavailable"}
                    </h3>
                    <p className="mt-1 text-sm text-slate-600">
                      {paper.authors?.join(", ") ?? "Author metadata unavailable"}
                      {paper.venue ? ` · ${paper.venue}` : ""}
                    </p>
                    {paper.doi && <p className="mt-1 break-all text-xs text-slate-500">DOI: {paper.doi}</p>}
                  </div>
                  <button
                    aria-label={`Remove ${paper.title ?? "paper"} from saved papers`}
                    className="button button-secondary"
                    disabled={isDemoMode || busy === paper.id}
                    onClick={() => void deletePaper(paper)}
                    type="button"
                  >
                    {busy === paper.id ? <LoaderCircle aria-hidden="true" className="animate-spin" size={15} /> : <Trash2 aria-hidden="true" size={15} />}
                    Remove
                  </button>
                </div>
                {paper.abstract && (
                  <p className="line-clamp-3 text-sm leading-6 text-slate-700">{paper.abstract}</p>
                )}
                <div className="flex flex-wrap gap-2">
                  {paper.oa_pdf_url && (
                    <a className="button button-secondary" href={paper.oa_pdf_url} rel="noreferrer" target="_blank">
                      <FileText aria-hidden="true" size={15} /> View PDF
                    </a>
                  )}
                  {paper.doi && (
                    <button
                      className="button button-secondary"
                      disabled={isDemoMode || busy === `related:${paper.id}`}
                      onClick={() => void loadRecommendations(paper)}
                      type="button"
                    >
                      {busy === `related:${paper.id}` ? <LoaderCircle aria-hidden="true" className="animate-spin" size={15} /> : <Network aria-hidden="true" size={15} />}
                      Related papers
                    </button>
                  )}
                </div>
                {related && (
                  <div className="rounded-lg bg-slate-50 p-4">
                    <p className="mb-2 text-sm font-semibold">
                      Recommendations · {recommendationStatus[paper.id]?.status}
                    </p>
                    {related.provider.message && (
                      <p className="mb-2 text-sm text-slate-600">{related.provider.message}</p>
                    )}
                    {related.results.length === 0 ? (
                      <p className="text-sm text-slate-600">No recommendations returned.</p>
                    ) : (
                      <ul className="list-disc space-y-1 pl-5 text-sm">
                        {related.results.map((recommendation) => (
                          <li key={paperKey(recommendation)}>
                            {recommendation.title ?? "Title unavailable"}
                          </li>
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

      <section aria-labelledby="citation-graph-heading" className="space-y-3">
        <div>
          <p className="eyebrow">REFERENCES</p>
          <h2 className="text-lg font-semibold" id="citation-graph-heading">
            Citation graph
          </h2>
          <p className="text-sm text-slate-600">
            Edges appear only when a saved paper’s provider reference ID matches another saved paper.
          </p>
        </div>
        {graph.nodes.length === 0 ? (
          <Card className="p-5 text-sm text-slate-600">
            Save papers to see citation relationships in this project.
          </Card>
        ) : graph.edges.length === 0 ? (
          <Card className="p-5 text-sm text-slate-600">
            No saved-to-saved references were returned by the providers.
          </Card>
        ) : (
          <Card className="overflow-x-auto p-4">
            <svg
              aria-label={`${graph.nodes.length} saved papers and ${graph.edges.length} citation links`}
              className="mx-auto min-w-[440px]"
              role="img"
              viewBox="0 0 440 400"
            >
              {graph.edges.map((edge) => {
                const source = positions.get(edge.source);
                const target = positions.get(edge.target);
                if (!source || !target) return null;
                return (
                  <line
                    key={`${edge.source}:${edge.target}`}
                    stroke="#818cf8"
                    strokeWidth="2"
                    x1={source.x}
                    x2={target.x}
                    y1={source.y}
                    y2={target.y}
                  />
                );
              })}
              {graph.nodes.map((paper, index) => {
                const position = positions.get(paper.id) ?? graphPosition(index, graph.nodes.length);
                return (
                  <g key={paper.id}>
                    <circle cx={position.x} cy={position.y} fill="#eef0ff" r="20" stroke="#4f46e5" />
                    <text dominantBaseline="middle" fill="#312e81" fontSize="10" textAnchor="middle" x={position.x} y={position.y}>
                      {index + 1}
                    </text>
                    <text fill="#374151" fontSize="10" textAnchor="middle" x={position.x} y={position.y + 34}>
                      {(paper.title ?? "Title unavailable").slice(0, 24)}
                    </text>
                  </g>
                );
              })}
            </svg>
            <p className="mt-2 text-center text-xs text-slate-500">
              {graph.nodes.length} papers · {graph.edges.length} verified citation links
            </p>
          </Card>
        )}
      </section>
    </div>
  );
}
