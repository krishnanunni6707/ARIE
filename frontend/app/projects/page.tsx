"use client";

import { AlertCircle, FolderKanban, Plus } from "lucide-react";
import { type FormEvent, useState } from "react";
import { isDemoMode, useProjectContext } from "../project-context";
import { Badge, Card } from "../components/ui";

export default function ProjectsPage() {
  const {
    projects,
    activeProjectId,
    createProject,
    loading,
    error: projectsError,
  } = useProjectContext();
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [created, setCreated] = useState("");
  const [saving, setSaving] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedName = name.trim();
    if (!trimmedName || saving) return;
    setSaving(true);
    setError("");
    setCreated("");
    try {
      const project = await createProject(trimmedName);
      setName("");
      setCreated(project.name);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to create the project.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="page-stack">
      <div className="page-heading">
        <p className="eyebrow">WORKSPACE</p>
        <h1>My Research Projects</h1>
        <p className="page-description">Keep papers, notes, and review work organized by project.</p>
      </div>

      <Card className="project-create-card">
        <div className="section-heading">
          <div>
            <p className="eyebrow">GET STARTED</p>
            <h2>Create a research project</h2>
          </div>
          <span className="stat-icon"><Plus size={18} /></span>
        </div>
        <form className="project-create-form" id="new-project" onSubmit={handleSubmit}>
          <label className="sr-only" htmlFor="new-project-name">Project name</label>
          <input
            id="new-project-name"
            maxLength={200}
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g. Evidence synthesis for my research question"
            value={name}
          />
          <button
            className="button button-primary"
            disabled={isDemoMode || saving || !name.trim()}
            title={isDemoMode ? "Project creation is disabled in Demo mode" : undefined}
            type="submit"
          >
            <Plus size={16} />
            Create project
          </button>
        </form>
        {projectsError && <p className="inline-error" role="alert">{projectsError}</p>}
        {error && <p className="inline-error" role="alert"><AlertCircle size={16} />{error}</p>}
        {created && <p className="success-message" role="status">Created “{created}”.</p>}
        {isDemoMode && <p className="demo-notice">Demo projects are read-only.</p>}
      </Card>

      <div className="section-heading project-list-heading">
        <div>
          <p className="eyebrow">YOUR WORKSPACES</p>
          <h2>Research projects</h2>
        </div>
        <span className="document-count">
          {isDemoMode ? `${projects.length} demo project` : loading ? "Loading…" : `${projects.length} projects`}
        </span>
      </div>
      {projects.length === 0 && !loading ? (
        <Card className="project-empty-state">
          <FolderKanban size={24} />
          <h3>No projects yet</h3>
          <p>Create a project to start a focused research workspace.</p>
        </Card>
      ) : (
        <div className="project-list">
          {projects.map((project) => (
            <Card className="project-list-card" key={project.id}>
              <span className="project-list-icon"><FolderKanban size={20} /></span>
              <div className="project-list-copy">
                <h3>{project.name}</h3>
                <p>{isDemoMode ? "Demo workspace" : "Research project"}</p>
              </div>
              {project.id === activeProjectId && <Badge tone="success">Active</Badge>}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
