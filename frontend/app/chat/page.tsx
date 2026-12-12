"use client";

import ProjectChat from "../project-chat";
import { useProjectContext } from "../project-context";
import DraftEditor from "../components/draft-editor";

export default function ChatPage() {
  const { activeProjectId, loading, error } = useProjectContext();

  return (
    <div className="page-stack">
      <header className="page-heading">
        <p className="eyebrow">STAGE 6 · RESEARCH WORKSPACE</p>
        <h1>Research Chat</h1>
        <p className="page-description">
          Ask questions grounded in this project’s indexed documents, then shape
          your notes in the adjacent draft.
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
          Create or select a project before starting a research chat.
        </p>
      ) : (
        <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.35fr)_minmax(320px,0.65fr)]">
          <ProjectChat key={activeProjectId} projectId={activeProjectId} />
          <DraftEditor compact projectId={activeProjectId} />
        </div>
      )}
    </div>
  );
}
