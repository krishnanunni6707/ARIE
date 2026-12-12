"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { demoProjects } from "../src/demo/projects";

export type Project = {
  id: string;
  name: string;
  created_at?: string;
};

type ProjectContextValue = {
  projects: Project[];
  activeProjectId: string;
  activeProject: Project | null;
  loading: boolean;
  error: string;
  selectProject: (projectId: string) => void;
  createProject: (name: string) => Promise<Project>;
  addProject: (project: Project) => void;
  reloadProjects: () => Promise<void>;
};

const apiUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");
export const isDemoMode = process.env.NEXT_PUBLIC_DEMO === "true";

const ProjectContext = createContext<ProjectContextValue | null>(null);

async function responseError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    return body.detail ?? `Request failed (${response.status}).`;
  } catch {
    return `Request failed (${response.status}).`;
  }
}

export function ProjectProvider({ children }: { children: ReactNode }) {
  const [projects, setProjects] = useState<Project[]>(
    isDemoMode ? demoProjects : [],
  );
  const [activeProjectId, setActiveProjectId] = useState(
    isDemoMode ? (demoProjects[0]?.id ?? "") : "",
  );
  const [loading, setLoading] = useState(!isDemoMode);
  const [error, setError] = useState("");

  const selectProject = useCallback((projectId: string) => {
    setActiveProjectId(projectId);
    if (!isDemoMode) {
      window.localStorage.setItem("arie.activeProjectId", projectId);
    }
  }, []);

  const reloadProjects = useCallback(async () => {
    if (isDemoMode) {
      setProjects(demoProjects);
      setLoading(false);
      return;
    }
    if (!apiUrl) {
      setError("Set NEXT_PUBLIC_API_URL to the backend URL.");
      setLoading(false);
      return;
    }

    setError("");
    const response = await fetch(`${apiUrl}/projects`);
    if (!response.ok) throw new Error(await responseError(response));
    const values = (await response.json()) as Project[];
    setProjects(values);
    const savedId = window.localStorage.getItem("arie.activeProjectId");
    const nextId =
      values.find((project) => project.id === savedId)?.id ??
      values[0]?.id ??
      "";
    setActiveProjectId(nextId);
    if (nextId) window.localStorage.setItem("arie.activeProjectId", nextId);
    setLoading(false);
  }, []);

  useEffect(() => {
    if (isDemoMode) return;
    void reloadProjects().catch((requestError: unknown) => {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to load projects.",
      );
      setLoading(false);
    });
  }, [reloadProjects]);

  const addProject = useCallback((project: Project) => {
    setProjects((current) => [
      project,
      ...current.filter((item) => item.id !== project.id),
    ]);
  }, []);

  const createProject = useCallback(
    async (name: string) => {
      if (isDemoMode) {
        throw new Error("Project creation is unavailable in Demo mode.");
      }
      if (!apiUrl) throw new Error("Set NEXT_PUBLIC_API_URL to the backend URL.");

      const response = await fetch(`${apiUrl}/projects`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      });
      if (!response.ok) throw new Error(await responseError(response));
      const project = (await response.json()) as Project;
      addProject(project);
      selectProject(project.id);
      return project;
    },
    [addProject, selectProject],
  );

  const value = useMemo(
    () => ({
      projects,
      activeProjectId,
      activeProject:
        projects.find((project) => project.id === activeProjectId) ?? null,
      loading,
      error,
      selectProject,
      createProject,
      addProject,
      reloadProjects,
    }),
    [
      projects,
      activeProjectId,
      loading,
      error,
      selectProject,
      createProject,
      addProject,
      reloadProjects,
    ],
  );

  return (
    <ProjectContext.Provider value={value}>{children}</ProjectContext.Provider>
  );
}

export function useProjectContext(): ProjectContextValue {
  const context = useContext(ProjectContext);
  if (!context) {
    throw new Error("useProjectContext must be used within ProjectProvider.");
  }
  return context;
}
