export const demoOverview = {
  stats: [
    { title: "Saved Papers", value: "24", detail: "+6 this month" },
    { title: "AI Discoveries", value: "18", detail: "Across 4 research themes" },
    { title: "Workflow Progress", value: "4 / 5", detail: "Literature synthesis" },
    { title: "Draft Word Count", value: "4,280", detail: "Updated just now" },
  ],
  activity: [
    { title: "Literature review updated", detail: "Evidence matrix · 12 minutes ago" },
    { title: "New papers discovered", detail: "Edge vision · 1 hour ago" },
    { title: "Research question refined", detail: "Planning · Yesterday" },
  ],
  streams: [
    { label: "Edge vision", percent: 42, tone: "indigo" },
    { label: "Field datasets", percent: 34, tone: "blue" },
    { label: "Model efficiency", percent: 24, tone: "green" },
  ],
  agents: [
    { name: "Discovery Agent", detail: "Paper search", state: "Active" },
    { name: "Review Agent", detail: "Evidence synthesis", state: "Ready" },
    { name: "Planning Agent", detail: "Research roadmap", state: "Ready" },
    { name: "Writing Agent", detail: "Draft assistance", state: "Idle" },
  ],
  collaborators: ["Research Lead", "Data Scientist"],
  milestones: [
    { title: "Complete evidence review", date: "This week" },
    { title: "Finalize study protocol", date: "Next week" },
  ],
  resources: ["Research question", "Literature matrix"],
} as const;
