"use client";

import { type FormEvent, useEffect, useState } from "react";
import { isDemoMode } from "./project-context";

type Citation = {
  number: number;
  chunk_id: string;
  filename: string;
  section: string;
  page_start: number | null;
  page_end: number | null;
  text: string;
};
type AskResponse = {
  answer: string;
  citations: Citation[];
  has_valid_citation: boolean;
  insufficient_evidence: boolean;
  timings: {
    retrieval_ms: number;
    rerank_ms: number;
    generation_ms: number;
    total_ms: number;
  };
};
type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  citations?: Citation[];
  timings?: AskResponse["timings"];
  insufficientEvidence?: boolean;
  hasValidCitation?: boolean;
};

const apiUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");

export default function ProjectChat({ projectId }: { projectId: string }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState<"dense" | "hybrid" | "hybrid_rerank">(
    "hybrid_rerank",
  );
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [activeCitation, setActiveCitation] = useState<string | null>(null);
  const [historyReady, setHistoryReady] = useState(false);

  useEffect(() => {
    setHistoryReady(false);
    setError("");
    try {
      const saved = window.sessionStorage.getItem(
        `arie.chat.${projectId}`,
      );
      if (saved) {
        const history: unknown = JSON.parse(saved);
        if (!Array.isArray(history)) {
          throw new Error("Saved chat history has an unexpected format.");
        }
        setMessages(history as ChatMessage[]);
      } else {
        setMessages([]);
      }
    } catch (historyError) {
      setMessages([]);
      setError(
        historyError instanceof Error
          ? historyError.message
          : "Unable to restore this session's chat history.",
      );
    } finally {
      setHistoryReady(true);
    }
  }, [projectId]);

  useEffect(() => {
    if (!historyReady) return;
    try {
      window.sessionStorage.setItem(
        `arie.chat.${projectId}`,
        JSON.stringify(messages),
      );
    } catch {
      setError("Chat history could not be saved in this browser session.");
    }
  }, [historyReady, messages, projectId]);

  async function sendQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = question.trim();
    if (!apiUrl || !projectId || !text || sending || isDemoMode) {
      setError(
        isDemoMode
          ? "Research Chat is unavailable in Demo mode."
          : !apiUrl
            ? "Set NEXT_PUBLIC_API_URL to the backend URL."
            : "",
      );
      return;
    }
    setError("");
    setQuestion("");
    setMessages((current) => [
      ...current,
      { id: crypto.randomUUID(), role: "user", text },
    ]);
    setSending(true);
    try {
      const response = await fetch(`${apiUrl}/projects/${projectId}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text, mode }),
      });
      if (!response.ok) {
        let detail = `Request failed (${response.status}).`;
        try {
          const body = (await response.json()) as { detail?: string };
          detail = body.detail ?? detail;
        } catch {
          // Keep the HTTP status message when the response is not JSON.
        }
        throw new Error(detail);
      }
      const result = (await response.json()) as AskResponse;
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          text: result.answer,
          citations: result.citations,
          timings: result.timings,
          insufficientEvidence: result.insufficient_evidence,
          hasValidCitation: result.has_valid_citation,
        },
      ]);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to get an answer.",
      );
    } finally {
      setSending(false);
    }
  }

  return (
    <section
      aria-labelledby="project-chat-heading"
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      <h2 id="project-chat-heading" className="text-lg font-semibold">
        Ask this project
      </h2>
      <div className="mt-4 flex flex-wrap items-end gap-3">
        <div>
          <label
            className="mb-2 block text-sm font-medium"
            htmlFor="retrieval-mode"
          >
            Retrieval mode
          </label>
          <select
            className="rounded-lg border border-slate-300 bg-white px-3 py-2"
            id="retrieval-mode"
            onChange={(event) =>
              setMode(event.target.value as typeof mode)
            }
            value={mode}
          >
            <option value="dense">Dense</option>
            <option value="hybrid">Hybrid</option>
            <option value="hybrid_rerank">Hybrid + rerank</option>
          </select>
        </div>
      </div>

      <div
        aria-live="polite"
        className="mt-4 flex max-h-[34rem] flex-col gap-4 overflow-y-auto"
      >
        {!isDemoMode && !apiUrl && (
          <p className="text-sm text-rose-700" role="alert">
            Set NEXT_PUBLIC_API_URL to the backend URL to use Research Chat.
          </p>
        )}
        {messages.length === 0 && (
          <p className="text-sm text-slate-500">
            {isDemoMode
              ? "Research Chat is unavailable in Demo mode."
              : historyReady
                ? "Answers use only the selected project’s indexed documents."
                : "Restoring this session’s chat history…"}
          </p>
        )}
        {messages.map((message) => {
          const citationOccurrences = new Map<string, number>();
          return (
            <article
              className={`max-w-full rounded-xl p-4 ${
                message.role === "user"
                  ? "ml-auto bg-cyan-800 text-white"
                  : "mr-auto w-full bg-slate-50 text-slate-900"
              }`}
              key={message.id}
            >
              <p className="whitespace-pre-wrap">
                {message.role === "assistant"
                  ? message.text.split(/(\[\d+\])/g).map((part) => {
                    const numberMatch = /^\[(\d+)\]$/.exec(part);
                    if (!numberMatch) return part;
                    const citation = message.citations?.find(
                      (item) => item.number === Number(numberMatch[1]),
                    );
                    if (!citation) return part;
                    const occurrence =
                      citationOccurrences.get(citation.chunk_id) ?? 0;
                    citationOccurrences.set(citation.chunk_id, occurrence + 1);
                    return (
                      <button
                        aria-label={`Show citation ${citation.number}: ${citation.filename}`}
                        className="mx-0.5 inline font-semibold text-cyan-800 underline"
                        key={`${citation.chunk_id}-${occurrence}`}
                        onClick={() =>
                          setActiveCitation((current) =>
                            current === citation.chunk_id
                              ? null
                              : citation.chunk_id,
                          )
                        }
                        type="button"
                      >
                        {part}
                      </button>
                    );
                  })
                  : message.text}
              </p>
              {message.timings && (
                <p className="mt-2 text-xs text-slate-500">
                  Retrieval {message.timings.retrieval_ms.toFixed(0)} ms ·
                  rerank {message.timings.rerank_ms.toFixed(0)} ms ·
                  answer {message.timings.generation_ms.toFixed(0)} ms
                </p>
              )}
              {message.insufficientEvidence && (
                <p className="mt-2 text-xs font-medium text-amber-800">
                  No sufficiently relevant evidence was found.
                </p>
              )}
              {message.role === "assistant" &&
                !message.insufficientEvidence &&
                !message.hasValidCitation && (
                  <p className="mt-2 text-xs font-medium text-amber-800">
                    This answer did not include a valid citation.
                  </p>
                )}
              {message.citations?.map((citation) =>
                activeCitation === citation.chunk_id ? (
                  <aside
                    className="mt-3 rounded-lg border border-cyan-200 bg-white p-3 text-sm"
                    key={citation.chunk_id}
                  >
                    <p className="font-semibold">
                      [{citation.number}] {citation.filename} · {citation.section}
                      {citation.page_start !== null &&
                        ` · page ${citation.page_start}${citation.page_end !== citation.page_start ? `-${citation.page_end}` : ""}`}
                    </p>
                    <p className="mt-2 whitespace-pre-wrap text-slate-700">
                      {citation.text}
                    </p>
                  </aside>
                ) : null,
              )}
              {message.citations && message.citations.length > 0 && (
                <section
                  aria-label="Sources"
                  className="mt-3 border-t border-slate-200 pt-3"
                >
                  <p className="mb-2 text-xs font-semibold">Sources</p>
                  <ul className="flex flex-wrap gap-2">
                    {message.citations.map((citation) => (
                      <li key={`${message.id}-${citation.number}`}>
                        <button
                          className="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-xs text-cyan-900 hover:border-cyan-300"
                          onClick={() =>
                            setActiveCitation((current) =>
                              current === citation.chunk_id
                                ? null
                                : citation.chunk_id,
                            )
                          }
                          title={citation.text}
                          type="button"
                        >
                          [{citation.number}] {citation.filename}
                          {citation.page_start !== null
                            ? ` · p. ${citation.page_start}`
                            : ""}
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              )}
            </article>
          );
        })}
        {sending && <p className="text-sm text-slate-500">Searching and answering…</p>}
      </div>
      {error && (
        <p className="mt-3 text-sm text-rose-700" role="alert">
          {error}
        </p>
      )}
      <form className="mt-5 flex gap-3" onSubmit={sendQuestion}>
        <label className="sr-only" htmlFor="project-question">
          Ask a question about this project
        </label>
        <input
          autoComplete="off"
          className="min-w-0 flex-1 rounded-lg border border-slate-300 px-4 py-3"
          id="project-question"
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="Ask about this project’s documents..."
          value={question}
        />
        <button
          className="rounded-lg bg-cyan-800 px-5 py-3 font-semibold text-white hover:bg-cyan-900 disabled:cursor-not-allowed disabled:opacity-50"
          disabled={
            sending ||
            !question.trim() ||
            !apiUrl ||
            !projectId ||
            isDemoMode ||
            !historyReady
          }
          type="submit"
        >
          Ask
        </button>
      </form>
    </section>
  );
}
