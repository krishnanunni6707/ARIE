"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { isDemoMode, useProjectContext } from "../project-context";

const apiUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");

type PlanStage = {
  id: string;
  title: string;
  status: "not_started" | "in_progress" | "completed";
  progress: number;
  owner: string;
};
type PlanTask = {
  id: string;
  stage_id: string | null;
  title: string;
  status: "todo" | "in_progress" | "done";
  progress: number;
  owner: string;
};
type PlanData = { stages: PlanStage[]; tasks: PlanTask[] };

async function responseError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    return body.detail ?? `Request failed (${response.status}).`;
  } catch {
    return `Request failed (${response.status}).`;
  }
}

export default function PlanningPage() {
  const {
    activeProjectId: projectId,
    loading: projectsLoading,
    error: projectError,
  } = useProjectContext();
  const [plan, setPlan] = useState<PlanData>({ stages: [], tasks: [] });
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [stageTitle, setStageTitle] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskStageId, setTaskStageId] = useState("");
  const [editingTaskId, setEditingTaskId] = useState("");
  const [editingTaskTitle, setEditingTaskTitle] = useState("");

  const loadPlan = useCallback(async () => {
    if (isDemoMode || !projectId) {
      setPlan({ stages: [], tasks: [] });
      setError("");
      return;
    }
    if (!apiUrl) {
      setError("Set NEXT_PUBLIC_API_URL to the backend URL.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const response = await fetch(`${apiUrl}/projects/${projectId}/plan`);
      if (!response.ok) throw new Error(await responseError(response));
      setPlan((await response.json()) as PlanData);
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : "Unable to load the research plan.",
      );
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void loadPlan();
  }, [loadPlan]);

  async function send(
    path: string,
    method: "POST" | "PUT" | "DELETE",
    body?: Record<string, string>,
  ) {
    if (!apiUrl) throw new Error("Set NEXT_PUBLIC_API_URL to the backend URL.");
    const response = await fetch(`${apiUrl}${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!response.ok) throw new Error(await responseError(response));
  }

  async function submitStage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!projectId || !stageTitle.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      await send(`/projects/${projectId}/plan/stages`, "POST", {
        title: stageTitle.trim(),
      });
      setStageTitle("");
      await loadPlan();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to add the stage.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function submitTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!projectId || !taskTitle.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      await send(`/projects/${projectId}/plan/tasks`, "POST", {
        title: taskTitle.trim(),
        ...(taskStageId ? { stage_id: taskStageId } : {}),
      });
      setTaskTitle("");
      await loadPlan();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to add the task.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function updateStage(stage: PlanStage, status: PlanStage["status"]) {
    if (!projectId || busy) return;
    setBusy(true);
    setError("");
    try {
      await send(`/projects/${projectId}/plan/stages/${stage.id}`, "PUT", {
        status,
      });
      await loadPlan();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to update the stage.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function updateTask(
    task: PlanTask,
    updates: { title?: string; status?: PlanTask["status"] },
  ) {
    if (!projectId || busy) return;
    setBusy(true);
    setError("");
    try {
      await send(
        `/projects/${projectId}/plan/tasks/${task.id}`,
        "PUT",
        updates,
      );
      setEditingTaskId("");
      await loadPlan();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to update the task.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function deleteTask(task: PlanTask) {
    if (!projectId || busy) return;
    setBusy(true);
    setError("");
    try {
      await send(`/projects/${projectId}/plan/tasks/${task.id}`, "DELETE");
      await loadPlan();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to delete the task.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function deleteStage(stage: PlanStage) {
    if (!projectId || busy) return;
    setBusy(true);
    setError("");
    try {
      await send(`/projects/${projectId}/plan/stages/${stage.id}`, "DELETE");
      await loadPlan();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to delete the stage.",
      );
    } finally {
      setBusy(false);
    }
  }

  function renderTask(task: PlanTask) {
    const editing = editingTaskId === task.id;
    return (
      <li
        className="flex flex-wrap items-center gap-3 border-t border-slate-100 py-3"
        key={task.id}
      >
        <input
          aria-label={`Mark ${task.title} complete`}
          checked={task.status === "done"}
          disabled={busy}
          onChange={(event) =>
            void updateTask(task, {
              status: event.target.checked ? "done" : "todo",
            })
          }
          type="checkbox"
        />
        {editing ? (
          <form
            className="flex min-w-[220px] flex-1 gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              void updateTask(task, { title: editingTaskTitle.trim() });
            }}
          >
            <input
              aria-label="Edit task title"
              className="min-w-0 flex-1 rounded-md border border-slate-300 px-2 py-1.5 text-sm"
              maxLength={300}
              onChange={(event) => setEditingTaskTitle(event.target.value)}
              value={editingTaskTitle}
            />
            <button className="button button-secondary" disabled={busy} type="submit">
              Save
            </button>
            <button
              className="button button-secondary"
              onClick={() => setEditingTaskId("")}
              type="button"
            >
              Cancel
            </button>
          </form>
        ) : (
          <span
            className={`min-w-[220px] flex-1 text-sm ${task.status === "done" ? "text-slate-400 line-through" : "text-slate-800"}`}
          >
            {task.title}
          </span>
        )}
        <span className="text-xs text-slate-500">
          {task.owner} · {task.progress}%
        </span>
        {!editing && (
          <>
            <button
              className="text-xs font-medium text-indigo-700 hover:underline"
              disabled={busy}
              onClick={() => {
                setEditingTaskId(task.id);
                setEditingTaskTitle(task.title);
              }}
              type="button"
            >
              Edit
            </button>
            <button
              className="text-xs font-medium text-rose-700 hover:underline"
              disabled={busy}
              onClick={() => void deleteTask(task)}
              type="button"
            >
              Delete
            </button>
          </>
        )}
      </li>
    );
  }

  return (
    <div className="page-stack">
      <header className="page-heading">
        <p className="eyebrow">STAGE 6 · MANUAL PLANNING</p>
        <h1>Research Planning</h1>
        <p className="page-description">
          Organize stages and track the work you choose to do. Progress reflects
          completed tasks in each stage.
        </p>
      </header>

      <div className="flex flex-wrap gap-2">
        <button
          className="button button-secondary"
          disabled
          title="Coming in Stage 8"
          type="button"
        >
          Run Agent Workflow
        </button>
        <button
          className="button button-secondary"
          disabled
          title="Coming in Stage 8"
          type="button"
        >
          Execute Planned Workflow
        </button>
      </div>

      {isDemoMode ? (
        <section className="surface-card p-5">
          <h2 className="font-semibold">Manual planning requires a real project</h2>
          <p className="mt-2 text-sm text-slate-500">
            Demo mode does not create or display sample tasks. Switch to real
            mode to save a project plan.
          </p>
        </section>
      ) : projectsLoading ? (
        <p className="surface-card p-5 text-sm text-slate-500">
          Loading research projects…
        </p>
      ) : !projectId ? (
        <p className="surface-card p-5 text-sm text-slate-500">
          {projectError || "Select a project before creating a research plan."}
        </p>
      ) : (
        <>
          {error && (
            <p className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800" role="alert">
              {error}
            </p>
          )}

          <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.5fr)_minmax(280px,0.5fr)]">
            <div className="page-stack">
              <section className="surface-card p-5">
                <h2 className="font-semibold">Plan stages</h2>
                <form className="mt-4 flex gap-2" onSubmit={submitStage}>
                  <label className="sr-only" htmlFor="plan-stage-title">
                    New stage title
                  </label>
                  <input
                    className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    id="plan-stage-title"
                    maxLength={200}
                    onChange={(event) => setStageTitle(event.target.value)}
                    placeholder="Add a research stage"
                    value={stageTitle}
                  />
                  <button
                    className="button button-primary"
                    disabled={busy || !stageTitle.trim()}
                    type="submit"
                  >
                    Add stage
                  </button>
                </form>

                {loading ? (
                  <p className="mt-4 text-sm text-slate-500">Loading plan…</p>
                ) : plan.stages.length === 0 ? (
                  <p className="mt-4 rounded-lg border border-dashed border-slate-300 p-4 text-sm text-slate-500">
                    No stages yet. Add a stage to organize your project tasks.
                  </p>
                ) : (
                  <ul className="mt-4 grid gap-3">
                    {plan.stages.map((stage) => {
                      const tasks = plan.tasks.filter(
                        (task) => task.stage_id === stage.id,
                      );
                      return (
                        <li
                          className="rounded-xl border border-slate-200 p-4"
                          key={stage.id}
                        >
                          <div className="flex flex-wrap items-center gap-3">
                            <h3 className="min-w-40 flex-1 font-semibold">
                              {stage.title}
                            </h3>
                            <label className="sr-only" htmlFor={`stage-status-${stage.id}`}>
                              Status for {stage.title}
                            </label>
                            <select
                              className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs"
                              disabled={busy}
                              id={`stage-status-${stage.id}`}
                              onChange={(event) =>
                                void updateStage(
                                  stage,
                                  event.target.value as PlanStage["status"],
                                )
                              }
                              value={stage.status}
                            >
                              <option value="not_started">Not started</option>
                              <option value="in_progress">In progress</option>
                              <option value="completed">Completed</option>
                            </select>
                            <span className="text-xs text-slate-500">
                              {stage.owner} · {stage.progress}%
                            </span>
                            <button
                              className="text-xs font-medium text-rose-700 hover:underline"
                              disabled={busy}
                              onClick={() => void deleteStage(stage)}
                              type="button"
                            >
                              Delete stage
                            </button>
                          </div>
                          <div
                            aria-label={`${stage.title} progress`}
                            className="mt-3 h-1.5 overflow-hidden rounded-full bg-slate-100"
                            role="progressbar"
                            aria-valuemax={100}
                            aria-valuemin={0}
                            aria-valuenow={stage.progress}
                          >
                            <div
                              className="h-full rounded-full bg-indigo-600"
                              style={{ width: `${stage.progress}%` }}
                            />
                          </div>
                          {tasks.length ? (
                            <ul className="mt-2">{tasks.map(renderTask)}</ul>
                          ) : (
                            <p className="mt-3 text-xs text-slate-500">
                              No tasks in this stage yet.
                            </p>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </section>

              <section className="surface-card p-5">
                <h2 className="font-semibold">Unassigned tasks</h2>
                {plan.tasks.some((task) => task.stage_id === null) ? (
                  <ul className="mt-2">
                    {plan.tasks
                      .filter((task) => task.stage_id === null)
                      .map(renderTask)}
                  </ul>
                ) : (
                  <p className="mt-2 text-sm text-slate-500">
                    Tasks without a stage will appear here.
                  </p>
                )}
              </section>
            </div>

            <aside className="page-stack">
              <section className="surface-card p-5">
                <h2 className="font-semibold">Add a task</h2>
                <form className="mt-4 grid gap-3" onSubmit={submitTask}>
                  <label className="grid gap-1 text-xs font-medium text-slate-700">
                    Task
                    <input
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-normal"
                      maxLength={300}
                      onChange={(event) => setTaskTitle(event.target.value)}
                      placeholder="Describe one task"
                      value={taskTitle}
                    />
                  </label>
                  <label className="grid gap-1 text-xs font-medium text-slate-700">
                    Stage
                    <select
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal"
                      onChange={(event) => setTaskStageId(event.target.value)}
                      value={taskStageId}
                    >
                      <option value="">Unassigned</option>
                      {plan.stages.map((stage) => (
                        <option key={stage.id} value={stage.id}>
                          {stage.title}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    className="button button-primary justify-self-start"
                    disabled={busy || !taskTitle.trim()}
                    type="submit"
                  >
                    Add task
                  </button>
                </form>
              </section>

              <section className="surface-card p-5">
                <h2 className="font-semibold">Coordination log</h2>
                <p className="mt-2 text-sm text-slate-500">
                  No coordination events. Agent coordination is not available
                  until Stage 8.
                </p>
              </section>

              <section className="surface-card p-5">
                <h2 className="font-semibold">Agent panel</h2>
                <p className="mt-2 text-sm text-slate-500">
                  No agents are running. Manual planning is available now;
                  automated workflows are coming in Stage 8.
                </p>
              </section>
            </aside>
          </div>
        </>
      )}
    </div>
  );
}
