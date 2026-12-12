"use client";

import { useProjectContext } from "../project-context";
import DraftEditor from "../components/draft-editor";

export default function WriterPage() {
  const { activeProjectId, loading, error } = useProjectContext();

  return (
    <div className="page-stack">
      <header className="page-heading">
        <p className="eyebrow">STAGE 6 · WRITING WORKSPACE</p>
        <h1>Paper Writer</h1>
        <p className="page-description">
          Draft from your project library, insert verified references, and
          export a document when it is ready.
        </p>
      </header>
      {error && (
        <p className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800" role="alert">
          {error}
        </p>
      )}
      {loading ? (
        <p className="surface-card p-5 text-sm text-slate-500">
          Loading research projects…
        </p>
      ) : !activeProjectId ? (
        <p className="surface-card p-5 text-sm text-slate-500">
          Create or select a project before starting a paper draft.
        </p>
      ) : (
        <DraftEditor key={activeProjectId} projectId={activeProjectId} />
      )}
    </div>
  );
}
