"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import ProjectChat from "./project-chat";

type Project = { id: string; name: string };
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

const apiUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");

async function responseError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    return body.detail ?? `Request failed (${response.status}).`;
  } catch {
    return `Request failed (${response.status}).`;
  }
}

export default function DocumentLibrary() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [projectName, setProjectName] = useState("");
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [openDocumentId, setOpenDocumentId] = useState("");
  const [chunks, setChunks] = useState<ChunkRecord[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const refreshProjects = useCallback(async () => {
    if (!apiUrl) {
      setError("Set NEXT_PUBLIC_API_URL to the backend URL.");
      return;
    }
    const response = await fetch(`${apiUrl}/projects`);
    if (!response.ok) throw new Error(await responseError(response));
    const values = (await response.json()) as Project[];
    setProjects(values);
    setProjectId((current) =>
      values.some((project) => project.id === current)
        ? current
        : (values[0]?.id ?? ""),
    );
  }, []);

  const refreshDocuments = useCallback(async () => {
    if (!apiUrl || !projectId) {
      setDocuments([]);
      return;
    }
    const response = await fetch(`${apiUrl}/projects/${projectId}/documents`);
    if (!response.ok) throw new Error(await responseError(response));
    setDocuments((await response.json()) as DocumentRecord[]);
  }, [projectId]);

  useEffect(() => {
    void refreshProjects().catch((requestError: unknown) => {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to load projects.",
      );
    });
  }, [refreshProjects]);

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

  async function createProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!apiUrl || !projectName.trim()) return;
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`${apiUrl}/projects`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: projectName.trim() }),
      });
      if (!response.ok) throw new Error(await responseError(response));
      const project = (await response.json()) as Project;
      setProjectName("");
      setProjects((current) => [project, ...current]);
      setProjectId(project.id);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to create project.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function uploadDocument(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!apiUrl || !projectId || !file) return;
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

  async function deleteDocument(documentId: string) {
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
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to delete document.",
      );
    }
  }

  return (
    <section
      aria-labelledby="documents-heading"
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      <h2 id="documents-heading" className="text-lg font-semibold">
        Document library
      </h2>
      <div className="mt-4 grid gap-5 md:grid-cols-2">
        <form className="flex gap-3" onSubmit={createProject}>
          <label className="sr-only" htmlFor="project-name">
            New project name
          </label>
          <input
            className="min-w-0 flex-1 rounded-lg border border-slate-300 px-4 py-3"
            id="project-name"
            maxLength={200}
            onChange={(event) => setProjectName(event.target.value)}
            placeholder="New project name"
            value={projectName}
          />
          <button
            className="rounded-lg bg-cyan-800 px-4 py-3 font-semibold text-white hover:bg-cyan-900 disabled:opacity-50"
            disabled={busy || !projectName.trim()}
            type="submit"
          >
            Create
          </button>
        </form>

        <div>
          <label className="sr-only" htmlFor="project-select">
            Select project
          </label>
          <select
            className="w-full rounded-lg border border-slate-300 bg-white px-4 py-3"
            id="project-select"
            onChange={(event) => {
              setProjectId(event.target.value);
              setOpenDocumentId("");
              setChunks([]);
            }}
            value={projectId}
          >
            <option value="">Select a project</option>
            {projects.map((project) => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      <form className="mt-5 flex flex-wrap items-end gap-3" onSubmit={uploadDocument}>
        <div className="min-w-0 flex-1">
          <label className="mb-2 block text-sm font-medium" htmlFor="document-file">
            Upload PDF, DOCX, or TXT (max 25 MiB)
          </label>
          <input
            accept=".pdf,.docx,.txt"
            className="block w-full rounded-lg border border-slate-300 px-3 py-2"
            id="document-file"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            type="file"
          />
        </div>
        <button
          className="rounded-lg bg-cyan-800 px-5 py-3 font-semibold text-white hover:bg-cyan-900 disabled:opacity-50"
          disabled={busy || !projectId || !file}
          type="submit"
        >
          Upload
        </button>
      </form>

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
              className="rounded-lg border border-slate-200 p-4"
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
      {projectId && <ProjectChat key={projectId} projectId={projectId} />}
    </section>
  );
}
