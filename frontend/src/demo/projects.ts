export type DemoProject = {
  id: string;
  name: string;
};

export const demoProjects: DemoProject[] = [
  { id: "demo-project-1", name: "Plant Disease Detection on Edge Devices" },
];

export const demoDocuments = [
  {
    id: "demo-document-1",
    filename: "edge-vision-methods.pdf",
    status: "ready" as const,
    error: null,
    page_count: 18,
    created_at: "2026-12-10T09:00:00Z",
  },
  {
    id: "demo-document-2",
    filename: "field-dataset-review.pdf",
    status: "processing" as const,
    error: null,
    page_count: null,
    created_at: "2026-12-11T09:00:00Z",
  },
];

export const demoChunks = [
  {
    id: "demo-chunk-1",
    chunk_index: 0,
    section: "Abstract",
    page_start: 1,
    page_end: 1,
    text: "Demo content is shown only when Demo mode is enabled.",
    token_count: 12,
  },
];
