"use client";

import { useCallback, useEffect, useState } from "react";
import DocumentLibrary from "./document-library";

type ServiceStatus = "checking" | "ok" | "error";
type HealthResponse = {
  services: {
    db: ServiceStatus;
    qdrant: ServiceStatus;
    ollama: ServiceStatus;
  };
};
const servicesList = [
  { key: "db", name: "PostgreSQL" },
  { key: "qdrant", name: "Qdrant" },
  { key: "ollama", name: "Ollama" },
] as const;

export default function Home() {
  const [services, setServices] = useState<HealthResponse["services"]>({
    db: "checking",
    qdrant: "checking",
    ollama: "checking",
  });
  const refreshHealth = useCallback(async () => {
    const apiUrl = process.env.NEXT_PUBLIC_API_URL;
    if (!apiUrl) {
      setServices({ db: "error", qdrant: "error", ollama: "error" });
      return;
    }

    try {
      const response = await fetch(`${apiUrl.replace(/\/$/, "")}/health`);
      const health = (await response.json()) as HealthResponse;
      setServices(health.services);
    } catch {
      setServices({ db: "error", qdrant: "error", ollama: "error" });
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
  }, [refreshHealth]);

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-3xl flex-col gap-8 px-5 py-12">
      <header>
        <p className="text-sm font-semibold uppercase tracking-[0.2em] text-cyan-700">
          Agentic Research Intelligence Engine
        </p>
        <h1 className="mt-2 text-4xl font-bold tracking-tight">ARIE</h1>
      </header>

      <section
        aria-labelledby="health-heading"
        className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <div className="flex items-center justify-between">
          <h2 id="health-heading" className="text-lg font-semibold">
            Service health
          </h2>
          <button
            className="text-sm font-medium text-cyan-800 hover:underline"
            onClick={() => void refreshHealth()}
            type="button"
          >
            Refresh
          </button>
        </div>
        <ul className="mt-4 grid gap-3 sm:grid-cols-3">
          {servicesList.map(({ key, name }) => {
            const status = services[key];
            return (
              <li
                className="flex items-center justify-between rounded-lg bg-slate-50 px-4 py-3"
                key={key}
              >
                <span>{name}</span>
                <span
                  aria-label={`${name}: ${status}`}
                  className={`text-sm font-semibold ${
                    status === "ok"
                      ? "text-emerald-700"
                      : status === "error"
                        ? "text-rose-700"
                        : "text-amber-700"
                  }`}
                >
                  {status}
                </span>
              </li>
            );
          })}
        </ul>
      </section>

      <DocumentLibrary />
    </main>
  );
}
