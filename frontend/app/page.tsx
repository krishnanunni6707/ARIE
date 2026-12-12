"use client";

import Link from "next/link";
import {
  Activity,
  ArrowUpRight,
  BookOpen,
  FileText,
  FolderPlus,
  Sparkles,
} from "lucide-react";
import { useEffect, useState } from "react";
import { demoOverview } from "../src/demo/overview";
import { demoDocuments } from "../src/demo/projects";
import { isDemoMode, useProjectContext } from "./project-context";
import {
  AgentStatusRow,
  Badge,
  Card,
  Chip,
  StatCard,
} from "./components/ui";

type ProjectDocument = {
  id: string;
  filename: string;
  status: string;
  created_at: string;
};

type HealthStatus = "ok" | "error" | "checking";
type HealthResponse = {
  services: { db: HealthStatus; qdrant: HealthStatus; ollama: HealthStatus };
};

const apiUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");

const statIcons = [BookOpen, Sparkles, Activity, FileText] as const;
const healthLabels = [
  { key: "db", label: "PostgreSQL" },
  { key: "qdrant", label: "Qdrant" },
  { key: "ollama", label: "Ollama" },
] as const;

function OverviewStats() {
  const stats = isDemoMode ? demoOverview.stats : null;
  const fallback = [
    { title: "Saved Papers", detail: "Not tracked by the backend" },
    { title: "AI Discoveries", detail: "Discovery is not connected yet" },
    { title: "Workflow Progress", detail: "No workflow data available" },
    { title: "Draft Word Count", detail: "No draft has been created" },
  ];

  return (
    <div className="stats-grid">
      {(stats ?? fallback).map((stat, index) => {
        const Icon = statIcons[index];
        return (
          <StatCard
            detail={stat.detail}
            icon={Icon}
            key={stat.title}
            title={stat.title}
            value={"value" in stat ? stat.value : "—"}
          />
        );
      })}
    </div>
  );
}

function RecentActivity({ documents }: { documents: ProjectDocument[] }) {
  if (isDemoMode) {
    return (
      <div className="timeline">
        {demoOverview.activity.map((item, index) => (
          <div className="timeline-row" key={item.title}>
            <span className={`timeline-marker timeline-marker-${index + 1}`} />
            <div>
              <p>{item.title}</p>
              <span className="timeline-detail">{item.detail}</span>
            </div>
          </div>
        ))}
      </div>
    );
  }

  if (documents.length === 0) {
    return (
      <div className="empty-panel">
        <Activity size={20} />
        <p>Project activity will appear here as you add research documents.</p>
      </div>
    );
  }

  return (
    <div className="timeline">
      {documents.slice(0, 4).map((document, index) => (
        <div className="timeline-row" key={document.id}>
          <span className={`timeline-marker timeline-marker-${index + 1}`} />
          <div className="timeline-copy">
            <p>{document.filename}</p>
            <span className="timeline-detail">
              Document · {document.status} ·{" "}
              {new Date(document.created_at).toLocaleDateString()}
            </span>
          </div>
        </div>
      ))}
    </div>
  );
}

function LiteratureStreams() {
  if (!isDemoMode) {
    return (
      <div className="empty-panel compact-empty">
        <BookOpen size={19} />
        <p>Literature streams are not available for this project yet.</p>
      </div>
    );
  }
  const streams = demoOverview.streams;
  return (
    <div className="stream-content">
      <div aria-label="Demo literature stream distribution" className="stream-bar" role="img">
        {streams.map((stream) => (
          <span
            className={`stream-segment stream-${stream.tone}`}
            key={stream.label}
            style={{ width: `${stream.percent}%` }}
          />
        ))}
      </div>
      <div className="stream-list">
        {streams.map((stream) => (
          <div className="stream-row" key={stream.label}>
            <span className={`stream-dot stream-${stream.tone}`} />
            <span>{stream.label}</span>
            <strong>{stream.percent}%</strong>
          </div>
        ))}
      </div>
    </div>
  );
}

function AgentHealth({
  health,
}: {
  health: HealthResponse["services"];
}) {
  if (isDemoMode) {
    return (
      <>
        <div className="agent-grid">
          {demoOverview.agents.map((agent) => (
            <AgentStatusRow
              detail={agent.detail}
              key={agent.name}
              name={agent.name}
              status={agent.state}
            />
          ))}
        </div>
        <div className="supervisor-line">
          <span className="supervisor-node" />
          Agent Supervisor <Badge tone="success">Monitoring</Badge>
        </div>
      </>
    );
  }

  return (
    <fieldset aria-label="Backend service health" className="service-status-list">
      {healthLabels.map((service) => (
        <div className="service-status-row" key={service.key}>
          <span
            className={`status-dot status-${health[service.key] === "ok" ? "ready" : health[service.key] === "error" ? "error" : "idle"}`}
          />
          <span>{service.label}</span>
          <Badge tone={health[service.key] === "ok" ? "success" : "amber"}>
            {health[service.key]}
          </Badge>
        </div>
      ))}
    </fieldset>
  );
}

export default function Overview() {
  const { activeProject, activeProjectId, error: projectError } =
    useProjectContext();
  const [documents, setDocuments] = useState<ProjectDocument[]>(
    isDemoMode ? demoDocuments : [],
  );
  const [health, setHealth] = useState<HealthResponse["services"]>({
    db: "checking",
    qdrant: "checking",
    ollama: "checking",
  });
  const [requestError, setRequestError] = useState("");

  useEffect(() => {
    if (isDemoMode || !apiUrl || !activeProjectId) {
      if (!isDemoMode) setDocuments([]);
      return;
    }

    let cancelled = false;
    void fetch(`${apiUrl}/projects/${activeProjectId}/documents`)
      .then(async (response) => {
        if (!response.ok) throw new Error(`Could not load project documents (${response.status}).`);
        return (await response.json()) as ProjectDocument[];
      })
      .then((values) => {
        if (!cancelled) setDocuments(values);
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setRequestError(
            error instanceof Error ? error.message : "Unable to load project activity.",
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [activeProjectId]);

  useEffect(() => {
    if (isDemoMode) return;
    if (!apiUrl) {
      setHealth({ db: "error", qdrant: "error", ollama: "error" });
      return;
    }
    let cancelled = false;
    void fetch(`${apiUrl}/health`)
      .then(async (response) => {
        const value = (await response.json()) as HealthResponse;
        if (!cancelled) setHealth(value.services);
      })
      .catch(() => {
        if (!cancelled) {
          setHealth({ db: "error", qdrant: "error", ollama: "error" });
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="page-stack">
      <section className="project-banner">
        <div className="project-banner-copy">
          <div className="banner-kicker">
            <span className="banner-icon"><BookOpen size={17} /></span>
            <span>RESEARCH PROJECT</span>
            {activeProject && <Badge tone="success">Active</Badge>}
          </div>
          <h1>{activeProject?.name ?? "Your research workspace"}</h1>
          <p>
            {activeProject
              ? "A focused space for organizing literature and developing your research."
              : "Create a project to start organizing your research."}
          </p>
        </div>
        <div className="project-banner-actions">
          <Chip selected>Research workspace</Chip>
          <Link className="banner-link" href="/projects">
            Manage projects <ArrowUpRight size={15} />
          </Link>
        </div>
        <span aria-hidden="true" className="banner-orbit banner-orbit-one" />
        <span aria-hidden="true" className="banner-orbit banner-orbit-two" />
      </section>

      <OverviewStats />

      <div className="overview-primary-grid">
        <Card className="overview-card activity-card">
          <div className="section-heading">
            <div>
              <p className="eyebrow">PROJECT PULSE</p>
              <h2>Research Activity Timeline</h2>
            </div>
            <Badge tone={isDemoMode ? "amber" : "neutral"}>
              {isDemoMode ? "Demo" : "Live project data"}
            </Badge>
          </div>
          <RecentActivity documents={documents} />
        </Card>

        <Card className="overview-card streams-card">
          <div className="section-heading">
            <div>
              <p className="eyebrow">LITERATURE MAP</p>
              <h2>Active Literature Streams</h2>
            </div>
            <button
              className="icon-button"
              disabled
              title="Coming in Stage 6 Phase C"
              type="button"
            >
              <ArrowUpRight size={17} />
            </button>
          </div>
          <LiteratureStreams />
        </Card>
      </div>

      <Card className="overview-card health-card">
        <div className="section-heading">
          <div>
            <p className="eyebrow">{isDemoMode ? "DEMO COORDINATION" : "SERVICE STATUS"}</p>
            <h2>{isDemoMode ? "Multi-Agent System Health" : "Backend Service Health"}</h2>
          </div>
          <Badge tone={isDemoMode ? "amber" : "neutral"}>
            {isDemoMode ? "Demo" : "Connected services"}
          </Badge>
        </div>
        <AgentHealth health={health} />
        {!isDemoMode && (
          <p className="health-footnote">
            Agent coordination is not available in real mode yet.
          </p>
        )}
      </Card>

      {(projectError || requestError) && (
        <p className="inline-error" role="alert">
          {projectError || requestError}
        </p>
      )}
      {!activeProject && (
        <Card className="create-first-card">
          <FolderPlus size={19} />
          <span>Create a project to connect your research workspace.</span>
          <Link className="button button-primary" href="/projects">
            Create project
          </Link>
        </Card>
      )}
    </div>
  );
}
