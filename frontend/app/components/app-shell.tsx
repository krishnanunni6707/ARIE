"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Bookmark,
  BookOpen,
  ChevronDown,
  ClipboardList,
  FileText,
  Folder,
  FolderOpen,
  Home,
  Library,
  MessageSquareText,
  Plus,
  Search,
  Settings,
  StickyNote,
  Upload,
  Users,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { isDemoMode, useProjectContext } from "../project-context";
import OverviewAside from "./overview-aside";
import { Badge } from "./ui";

const mainNavigation: { href: string; label: string; icon: LucideIcon }[] = [
  { href: "/", label: "Overview", icon: Home },
  { href: "/chat", label: "Research Chat", icon: MessageSquareText },
  { href: "/discover", label: "Discover Papers", icon: Search },
  { href: "/review", label: "Literature Review", icon: BookOpen },
  { href: "/planning", label: "Research Planning", icon: ClipboardList },
  { href: "/writer", label: "Paper Writer", icon: FileText },
];

const workspaceNavigation: { href: string; label: string; icon: LucideIcon }[] = [
  { href: "/projects", label: "My Research Projects", icon: FolderOpen },
  { href: "/library", label: "Research Library", icon: Library },
  { href: "/saved", label: "Saved Papers", icon: Bookmark },
  { href: "/notes", label: "Research Notes", icon: StickyNote },
];

const pageMetadata: Record<
  string,
  { title: string; actions: { label: string; href?: string; icon?: LucideIcon; stage?: string }[] }
> = {
  "/": {
    title: "Overview",
    actions: [
      { label: "Share", icon: Users, stage: "Stage 6" },
      { label: "Invite", icon: Plus, stage: "Stage 6" },
      { label: "Settings", icon: Settings, stage: "Stage 7" },
    ],
  },
  "/chat": { title: "Research Chat", actions: [] },
  "/discover": {
    title: "Discover Papers",
    actions: [],
  },
  "/review": { title: "Literature Review", actions: [] },
  "/planning": { title: "Research Planning", actions: [] },
  "/writer": { title: "Paper Writer", actions: [] },
  "/projects": {
    title: "My Research Projects",
    actions: [{ label: "New Project", href: "/projects#new-project", icon: Plus }],
  },
  "/library": {
    title: "Research Library",
    actions: [
      { label: "Upload document", href: "/library#upload-document", icon: Upload },
    ],
  },
  "/saved": { title: "Saved Papers", actions: [] },
  "/notes": { title: "Research Notes", actions: [] },
};

function SidebarLink({
  href,
  label,
  icon: Icon,
  active,
}: {
  href: string;
  label: string;
  icon: LucideIcon;
  active: boolean;
}) {
  return (
    <Link
      aria-current={active ? "page" : undefined}
      className={`sidebar-link${active ? " sidebar-link-active" : ""}`}
      href={href}
    >
      <Icon aria-hidden="true" size={18} strokeWidth={1.8} />
      <span>{label}</span>
    </Link>
  );
}

function Sidebar({ pathname }: { pathname: string }) {
  return (
    <aside className="app-sidebar">
      <Link aria-label="ARIE Overview" className="brand-lockup" href="/">
        <span className="brand-mark" aria-hidden="true">
          <svg aria-hidden="true" viewBox="0 0 32 32" fill="none">
            <path d="M16 3.5 27 9.75v12.5L16 28.5 5 22.25V9.75L16 3.5Z" />
            <path d="M11 20.5 16 10l5 10.5M13 17h6" />
          </svg>
        </span>
        <span className="brand-text">
          <strong>ARIE</strong>
          <small>Research Intelligence Engine</small>
        </span>
      </Link>

      <nav aria-label="Main navigation" className="sidebar-nav">
        <p className="sidebar-section-label">MAIN</p>
        {mainNavigation.map((item) => (
          <SidebarLink
            active={pathname === item.href}
            key={item.href}
            {...item}
          />
        ))}
        <p className="sidebar-section-label sidebar-section-workspace">WORKSPACE</p>
        {workspaceNavigation.map((item) => (
          <SidebarLink
            active={pathname === item.href}
            key={item.href}
            {...item}
          />
        ))}
      </nav>

      <div className="sidebar-bottom">
        <div className="workspace-user">
          <span className="user-avatar">LW</span>
          <span className="workspace-user-copy">
            <strong>Local Workspace</strong>
            <small>Research account</small>
          </span>
          <button
            aria-label="Settings (Coming in Stage 7)"
            className="icon-button"
            disabled
            title="Coming in Stage 7"
            type="button"
          >
            <Settings size={17} />
          </button>
        </div>
      </div>
    </aside>
  );
}

function TopBar({ pathname }: { pathname: string }) {
  const { projects, activeProjectId, activeProject, selectProject, loading } =
    useProjectContext();
  const metadata = pageMetadata[pathname] ?? {
    title: "Research workspace",
    actions: [],
  };

  return (
    <header className="topbar">
      <div className="topbar-projects">
        <label className="project-select-wrap">
          <Folder aria-hidden="true" size={17} />
          <select
            aria-label="Select research project"
            disabled={loading || projects.length === 0}
            onChange={(event) => selectProject(event.target.value)}
            value={activeProjectId}
          >
            {projects.length === 0 ? (
              <option value="">
                {loading ? "Loading projects…" : "Select a project"}
              </option>
            ) : (
              projects.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))
            )}
          </select>
          <ChevronDown aria-hidden="true" className="select-chevron" size={15} />
        </label>
        {activeProject && (
          <span className="active-project-pill">
            <span />
            Active Research Project
          </span>
        )}
      </div>

      <div className="topbar-actions">
        {isDemoMode && <Badge tone="amber">Demo data</Badge>}
        <span className="topbar-page-title">{metadata.title}</span>
        {metadata.actions.map(({ label, href, icon: Icon, stage }, index) =>
          href ? (
            <Link
              className={`button ${index === metadata.actions.length - 1 ? "button-primary" : "button-secondary"}`}
              href={href}
              key={label}
            >
              {Icon && <Icon aria-hidden="true" size={16} />}
              {label}
            </Link>
          ) : (
            <button
              className="button button-disabled"
              disabled
              key={label}
              title={`Coming in ${stage ?? "a future stage"}`}
              type="button"
            >
              {Icon && <Icon aria-hidden="true" size={16} />}
              {label}
            </button>
          ),
        )}
      </div>
    </header>
  );
}

function LibraryAside() {
  const { activeProject } = useProjectContext();
  return (
    <aside className="right-rail" aria-label="Library information">
      <section className="surface-card right-panel-card">
        <h2 className="panel-title">Current project</h2>
        {activeProject ? (
          <>
            <p className="rail-project-name">{activeProject.name}</p>
            <p className="empty-copy">
              Files uploaded to this project stay available in your local research library.
            </p>
          </>
        ) : (
          <p className="empty-copy">Select a project to view its library.</p>
        )}
      </section>
    </aside>
  );
}

export default function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const hasOverviewAside = pathname === "/";
  const hasLibraryAside = pathname === "/library";

  return (
    <div className="app-frame">
      <Sidebar pathname={pathname} />
      <div className="app-main">
        <TopBar pathname={pathname} />
        <div className={`page-grid${hasOverviewAside || hasLibraryAside ? " page-grid-with-rail" : ""}`}>
          <main className="page-main">{children}</main>
          {hasOverviewAside && <OverviewAside />}
          {hasLibraryAside && <LibraryAside />}
        </div>
      </div>
    </div>
  );
}
