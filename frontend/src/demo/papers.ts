export type Paper = {
  source: "openalex" | "arxiv" | "semantic_scholar";
  external_id: string | null;
  doi: string | null;
  title: string | null;
  authors: string[] | null;
  year: number | null;
  venue: string | null;
  abstract: string | null;
  citation_count: number | null;
  oa_pdf_url: string | null;
  url: string | null;
  referenced_ids: string[] | null;
};

export type SavedPaper = Paper & {
  id: string;
  project_id: string;
  tags: string[];
  created_at: string;
};

const demoPaper: Paper = {
  source: "arxiv",
  external_id: "demo-paper-1",
  doi: null,
  title: "Sample: Retrieval-augmented generation",
  authors: ["Demo Author"],
  year: 2025,
  venue: null,
  abstract: "Sample metadata shown only in Demo mode.",
  citation_count: null,
  oa_pdf_url: null,
  url: null,
  referenced_ids: null,
};

export const demoSearchPapers: Paper[] = [
  demoPaper,
  {
    ...demoPaper,
    external_id: "demo-paper-2",
    source: "semantic_scholar",
    title: "Sample: Evaluating retrieval systems",
    year: 2024,
  },
];

export const demoSavedPapers: SavedPaper[] = [
  {
    ...demoPaper,
    id: "demo-saved-paper-1",
    project_id: "demo-project-1",
    tags: ["demo"],
    created_at: "2026-12-01T00:00:00Z",
  },
];
