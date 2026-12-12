"use client";

import {
  Mark,
  mergeAttributes,
  type Editor,
  type JSONContent,
} from "@tiptap/core";
import { TableKit } from "@tiptap/extension-table";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import {
  Bold,
  Check,
  ChevronDown,
  Code2,
  FileDown,
  Heading1,
  Heading2,
  Italic,
  List,
  ListOrdered,
  Redo2,
  Strikethrough,
  Table2,
  Underline,
  Undo2,
} from "lucide-react";
import Link from "next/link";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { isDemoMode } from "../project-context";

const apiUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");
const emptyDocument: JSONContent = {
  type: "doc",
  content: [{ type: "paragraph" }],
};

const CitationMark = Mark.create({
  name: "citation",
  inclusive: false,
  addAttributes() {
    return {
      sourceType: {
        default: null,
        parseHTML: (element) => element.getAttribute("data-citation-type"),
        renderHTML: (attributes) => ({
          "data-citation-type": attributes.sourceType,
        }),
      },
      sourceId: {
        default: null,
        parseHTML: (element) => element.getAttribute("data-citation-id"),
        renderHTML: (attributes) => ({
          "data-citation-id": attributes.sourceId,
        }),
      },
      invalid: {
        default: false,
        parseHTML: (element) => element.getAttribute("data-invalid") === "true",
        renderHTML: (attributes) => ({
          "data-invalid": String(attributes.invalid),
        }),
      },
    };
  },
  parseHTML() {
    return [{ tag: "span[data-citation-id]" }];
  },
  renderHTML({ HTMLAttributes }) {
    return [
      "span",
      mergeAttributes(HTMLAttributes, { class: "draft-citation" }),
      0,
    ];
  },
});

const editorExtensions = [StarterKit, TableKit, CitationMark];

type DraftRecord = {
  project_id: string;
  title: string;
  content: JSONContent;
  updated_at: string | null;
};
type SavedPaperRecord = {
  id: string;
  title: string | null;
  authors: string[] | null;
  year: number | null;
  venue: string | null;
  doi: string | null;
};
type LibraryDocumentRecord = { id: string; filename: string };
type ReferenceItem = {
  sourceType: "paper" | "document";
  sourceId: string;
  title: string;
  detail: string;
};
type CitationLocation = { sourceType: string; sourceId: string };
type OutlineItem = { title: string; level: number; position: number };

function referenceKey(sourceType: string, sourceId: string) {
  return `${sourceType}:${sourceId}`;
}

function collectCitationLocations(content: JSONContent): CitationLocation[] {
  const found: CitationLocation[] = [];
  const seen = new Set<string>();
  function visit(node: JSONContent) {
    for (const mark of node.marks ?? []) {
      if (
        mark.type !== "citation" ||
        typeof mark.attrs?.sourceType !== "string" ||
        typeof mark.attrs?.sourceId !== "string"
      ) {
        continue;
      }
      const location = {
        sourceType: mark.attrs.sourceType,
        sourceId: mark.attrs.sourceId,
      };
      const key = referenceKey(location.sourceType, location.sourceId);
      if (!seen.has(key)) {
        seen.add(key);
        found.push(location);
      }
    }
    for (const child of node.content ?? []) visit(child);
  }
  visit(content);
  return found;
}

function collectOutline(editor: Editor): OutlineItem[] {
  const outline: OutlineItem[] = [];
  editor.state.doc.descendants((node, position) => {
    if (node.type.name === "heading" && node.textContent.trim()) {
      outline.push({
        title: node.textContent.trim(),
        level:
          typeof node.attrs.level === "number" ? node.attrs.level : 1,
        position,
      });
    }
  });
  return outline;
}

async function responseError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    return body.detail ?? `Request failed (${response.status}).`;
  } catch {
    return `Request failed (${response.status}).`;
  }
}

export default function DraftEditor({
  projectId,
  compact = false,
}: {
  projectId: string;
  compact?: boolean;
}) {
  const [title, setTitle] = useState("Untitled paper");
  const [loading, setLoading] = useState(true);
  const [canSave, setCanSave] = useState(false);
  const [saveStatus, setSaveStatus] = useState("Loading draft");
  const [error, setError] = useState("");
  const [referenceError, setReferenceError] = useState("");
  const [papers, setPapers] = useState<SavedPaperRecord[]>([]);
  const [documents, setDocuments] = useState<LibraryDocumentRecord[]>([]);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [selectedReference, setSelectedReference] =
    useState<ReferenceItem | null>(null);
  const [outline, setOutline] = useState<OutlineItem[]>([]);
  const [wordCount, setWordCount] = useState(0);
  const [auditMessage, setAuditMessage] = useState("");
  const [exporting, setExporting] = useState(false);
  const [contentReady, setContentReady] = useState(false);
  const contentRef = useRef<JSONContent>(emptyDocument);
  const titleRef = useRef(title);
  const projectIdRef = useRef(projectId);
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const saveSequenceRef = useRef(0);
  const saveQueueRef = useRef<Promise<void>>(Promise.resolve());
  const canSaveRef = useRef(false);

  const editor = useEditor({
    extensions: editorExtensions,
    content: emptyDocument,
    immediatelyRender: false,
    onUpdate: ({ editor: currentEditor }) => {
      const content = currentEditor.getJSON();
      contentRef.current = content;
      setOutline(collectOutline(currentEditor));
      const text = currentEditor.getText().trim();
      setWordCount(text ? text.split(/\s+/).length : 0);
      queueSave(content);
    },
  });

  const referenceItems = useMemo<ReferenceItem[]>(
    () => [
      ...papers.map((paper) => ({
        sourceType: "paper" as const,
        sourceId: paper.id,
        title: paper.title ?? "Untitled saved paper",
        detail: [
          paper.authors?.join(", "),
          paper.year === null ? null : String(paper.year),
          paper.venue,
          paper.doi ? `DOI: ${paper.doi}` : null,
        ]
          .filter(Boolean)
          .join(" · "),
      })),
      ...documents.map((document) => ({
        sourceType: "document" as const,
        sourceId: document.id,
        title: document.filename,
        detail: "Library document",
      })),
    ],
    [documents, papers],
  );
  const referenceLookup = useMemo(
    () =>
      new Map(
        referenceItems.map((item) => [
          referenceKey(item.sourceType, item.sourceId),
          item,
        ]),
      ),
    [referenceItems],
  );

  function queueSave(content: JSONContent) {
    if (!canSaveRef.current || isDemoMode || !apiUrl || !projectIdRef.current) {
      return;
    }
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    setSaveStatus("Unsaved changes");
    const targetProject = projectIdRef.current;
    saveTimerRef.current = setTimeout(() => {
      void persistDraft(targetProject, titleRef.current, content).catch(
        (saveError: unknown) => {
          setSaveStatus("Save failed");
          setError(
            saveError instanceof Error
              ? saveError.message
              : "Unable to save the draft.",
          );
        },
      );
    }, 700);
  }

  const persistDraft = useCallback(
    async (
      targetProject: string,
      draftTitle: string,
      content: JSONContent,
    ) => {
      const sequence = ++saveSequenceRef.current;
      setSaveStatus("Saving");
      const operation = saveQueueRef.current
        .catch(() => undefined)
        .then(async () => {
          const response = await fetch(
            `${apiUrl}/projects/${targetProject}/draft`,
            {
              method: "PUT",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ title: draftTitle, content }),
            },
          );
          if (!response.ok) throw new Error(await responseError(response));
        });
      saveQueueRef.current = operation.then(
        () => undefined,
        () => undefined,
      );
      await operation;
      if (sequence === saveSequenceRef.current) {
        setSaveStatus("Saved");
        setError("");
      }
    },
    [],
  );

  useEffect(() => {
    projectIdRef.current = projectId;
    canSaveRef.current = false;
    setCanSave(false);
    setLoading(true);
    setContentReady(false);
    setError("");
    setReferenceError("");
    setAuditMessage("");
    setTitle("Untitled paper");
    titleRef.current = "Untitled paper";
    contentRef.current = emptyDocument;
    editor?.commands.setContent(emptyDocument, { emitUpdate: false });
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current);

    if (isDemoMode) {
      setSaveStatus("Unavailable in Demo mode");
      setLoading(false);
      return;
    }
    if (!apiUrl || !projectId || !editor) {
      const message = !apiUrl
        ? "Set NEXT_PUBLIC_API_URL to the backend URL."
        : !projectId
          ? "Select a project to use the draft editor."
          : "";
      setSaveStatus(message ? "Backend unavailable" : "Loading editor");
      if (message) setError(message);
      setLoading(false);
      return;
    }
    const activeEditor = editor;

    let active = true;
    async function loadDraft() {
      try {
        const draftResponse = await fetch(
          `${apiUrl}/projects/${projectId}/draft`,
        );
        if (!draftResponse.ok) {
          throw new Error(await responseError(draftResponse));
        }
        const draft = (await draftResponse.json()) as DraftRecord;
        if (!active) return;
        setTitle(draft.title);
        titleRef.current = draft.title;
        contentRef.current = draft.content;
        activeEditor.commands.setContent(draft.content, { emitUpdate: false });
        setOutline(collectOutline(activeEditor));
        const currentText = activeEditor.getText().trim();
        setWordCount(currentText ? currentText.split(/\s+/).length : 0);
        canSaveRef.current = true;
        setCanSave(true);
        setContentReady(true);
        setSaveStatus(draft.updated_at ? "Saved" : "New draft");
      } catch (loadError) {
        if (active) {
          setError(
            loadError instanceof Error
              ? loadError.message
              : "Unable to load the draft.",
          );
          setSaveStatus("Load failed");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadDraft();

    if (!compact) {
      Promise.all([
        fetch(`${apiUrl}/projects/${projectId}/saved-papers`),
        fetch(`${apiUrl}/projects/${projectId}/documents`),
      ])
        .then(async ([paperResponse, documentResponse]) => {
          if (!paperResponse.ok) {
            throw new Error(await responseError(paperResponse));
          }
          if (!documentResponse.ok) {
            throw new Error(await responseError(documentResponse));
          }
          return Promise.all([paperResponse.json(), documentResponse.json()]);
        })
        .then(([paperValues, documentValues]) => {
          if (!active) return;
          setPapers(paperValues as SavedPaperRecord[]);
          setDocuments(documentValues as LibraryDocumentRecord[]);
        })
        .catch((loadError: unknown) => {
          if (active) {
            setReferenceError(
              loadError instanceof Error
                ? loadError.message
                : "Unable to load library references.",
            );
          }
        });
    }

    return () => {
      active = false;
      if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    };
  }, [compact, editor, projectId]);

  function setDraftTitle(value: string) {
    setTitle(value);
    titleRef.current = value;
    if (editor) queueSave(editor.getJSON());
  }

  function insertReference(item: ReferenceItem) {
    if (!editor) return;
    const number = collectCitationLocations(editor.getJSON()).length + 1;
    editor
      .chain()
      .focus()
      .insertContent({
        type: "text",
        text: `[${number}]`,
        marks: [
          {
            type: "citation",
            attrs: {
              sourceType: item.sourceType,
              sourceId: item.sourceId,
              invalid: false,
            },
          },
        ],
      })
      .run();
    setSelectedReference(item);
    setPickerOpen(false);
  }

  useEffect(() => {
    if (!editor) return;
    const onCitationClick = (event: MouseEvent) => {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const citation = target.closest<HTMLElement>("[data-citation-id]");
      if (!citation) return;
      const sourceType = citation.dataset.citationType ?? "";
      const sourceId = citation.dataset.citationId ?? "";
      const item = referenceLookup.get(referenceKey(sourceType, sourceId));
      setSelectedReference(
        item ?? {
          sourceType: sourceType === "paper" ? "paper" : "document",
          sourceId,
          title: "Reference no longer in the library",
          detail: "This citation points to an item that is no longer available.",
        },
      );
    };
    editor.view.dom.addEventListener("click", onCitationClick);
    return () => editor.view.dom.removeEventListener("click", onCitationClick);
  }, [editor, referenceLookup]);

  function checkCitations() {
    if (!editor) return;
    const citationMark = editor.schema.marks.citation;
    const transaction = editor.state.tr;
    const invalidKeys = new Set<string>();
    editor.state.doc.descendants((node, position) => {
      if (!node.isText) return;
      const mark = node.marks.find((item) => item.type === citationMark);
      if (!mark) return;
      const key = referenceKey(
        String(mark.attrs.sourceType ?? ""),
        String(mark.attrs.sourceId ?? ""),
      );
      const missing = !referenceLookup.has(key);
      if (missing) invalidKeys.add(key);
      if (Boolean(mark.attrs.invalid) !== missing) {
        transaction.addMark(
          position,
          position + node.nodeSize,
          citationMark.create({ ...mark.attrs, invalid: missing }),
        );
      }
    });
    if (transaction.docChanged) editor.view.dispatch(transaction);
    setAuditMessage(
      invalidKeys.size
        ? `${invalidKeys.size} citation${invalidKeys.size === 1 ? "" : "s"} point to items missing from this project library.`
        : "All citations point to items in this project library.",
    );
  }

  async function exportDraft(format: "docx" | "pdf") {
    if (!apiUrl || !projectId || !contentReady) return;
    setExporting(true);
    setError("");
    try {
      if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
      await persistDraft(projectId, titleRef.current, contentRef.current);
      const response = await fetch(
        `${apiUrl}/projects/${projectId}/draft/export/${format}`,
        { method: "POST" },
      );
      if (!response.ok) throw new Error(await responseError(response));
      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = `${titleRef.current.replace(/[^A-Za-z0-9_-]+/g, "-") || "draft"}.${format}`;
      anchor.click();
      URL.revokeObjectURL(objectUrl);
    } catch (exportError) {
      setError(
        exportError instanceof Error
          ? exportError.message
          : "Unable to export the draft.",
      );
    } finally {
      setExporting(false);
    }
  }

  const citationLocations = editor
    ? collectCitationLocations(editor.getJSON())
    : [];
  const references = citationLocations.map((location, index) => ({
    ...location,
    number: index + 1,
    item: referenceLookup.get(
      referenceKey(location.sourceType, location.sourceId),
    ),
  }));
  const compactToolbar = (
    <div className="flex flex-wrap items-center gap-1">
      {[
        {
          label: "Bold",
          icon: Bold,
          active: editor?.isActive("bold") ?? false,
          action: () => editor?.chain().focus().toggleBold().run(),
        },
        {
          label: "Italic",
          icon: Italic,
          active: editor?.isActive("italic") ?? false,
          action: () => editor?.chain().focus().toggleItalic().run(),
        },
      ].map(({ label, icon: Icon, active, action }) => (
        <button
          aria-label={label}
          className={`rounded-md p-2 ${active ? "bg-indigo-100 text-indigo-700" : "text-slate-600 hover:bg-slate-100"}`}
          key={label}
          onClick={action}
          type="button"
        >
          <Icon aria-hidden="true" size={15} />
        </button>
      ))}
    </div>
  );
  const toolbar = editor ? (
    <div
      aria-label="Draft formatting toolbar"
      className="flex flex-wrap items-center gap-1 border-b border-slate-200 px-3 py-2"
      role="toolbar"
    >
      {[
        {
          label: "Heading 1",
          icon: Heading1,
          active: editor.isActive("heading", { level: 1 }),
          action: () => editor.chain().focus().toggleHeading({ level: 1 }).run(),
        },
        {
          label: "Heading 2",
          icon: Heading2,
          active: editor.isActive("heading", { level: 2 }),
          action: () => editor.chain().focus().toggleHeading({ level: 2 }).run(),
        },
        {
          label: "Bold",
          icon: Bold,
          active: editor.isActive("bold"),
          action: () => editor.chain().focus().toggleBold().run(),
        },
        {
          label: "Italic",
          icon: Italic,
          active: editor.isActive("italic"),
          action: () => editor.chain().focus().toggleItalic().run(),
        },
        {
          label: "Underline",
          icon: Underline,
          active: editor.isActive("underline"),
          action: () => editor.chain().focus().toggleUnderline().run(),
        },
        {
          label: "Strike",
          icon: Strikethrough,
          active: editor.isActive("strike"),
          action: () => editor.chain().focus().toggleStrike().run(),
        },
        {
          label: "Code",
          icon: Code2,
          active: editor.isActive("code"),
          action: () => editor.chain().focus().toggleCode().run(),
        },
        {
          label: "Bullet list",
          icon: List,
          active: editor.isActive("bulletList"),
          action: () => editor.chain().focus().toggleBulletList().run(),
        },
        {
          label: "Numbered list",
          icon: ListOrdered,
          active: editor.isActive("orderedList"),
          action: () => editor.chain().focus().toggleOrderedList().run(),
        },
        {
          label: "Undo",
          icon: Undo2,
          active: false,
          action: () => editor.chain().focus().undo().run(),
        },
        {
          label: "Redo",
          icon: Redo2,
          active: false,
          action: () => editor.chain().focus().redo().run(),
        },
        {
          label: "Insert table",
          icon: Table2,
          active: false,
          action: () =>
            editor
              .chain()
              .focus()
              .insertTable({ rows: 3, cols: 3, withHeaderRow: true })
              .run(),
        },
      ].map(({ label, icon: Icon, active, action }) => (
        <button
          aria-label={label}
          className={`rounded-md p-2 ${active ? "bg-indigo-100 text-indigo-700" : "text-slate-600 hover:bg-slate-100"}`}
          key={label}
          onClick={action}
          title={label}
          type="button"
        >
          <Icon aria-hidden="true" size={15} />
        </button>
      ))}
      <button
        className="button button-secondary ml-auto"
        onClick={() => setPickerOpen(true)}
        type="button"
      >
        Insert Citation
      </button>
    </div>
  ) : null;

  return (
    <section
      aria-label={compact ? "Draft editor panel" : "Paper draft editor"}
      className={`surface-card overflow-hidden ${compact ? "" : "draft-workspace"}`}
    >
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
        <div className="min-w-0 flex-1">
          <label className="sr-only" htmlFor={compact ? "chat-draft-title" : "writer-draft-title"}>
            Draft title
          </label>
          <input
            className="w-full border-0 bg-transparent text-base font-semibold outline-none"
            disabled={loading || !canSave}
            id={compact ? "chat-draft-title" : "writer-draft-title"}
            onChange={(event) => setDraftTitle(event.target.value)}
            value={title}
          />
          <p aria-live="polite" className="mt-1 text-[11px] text-slate-500">
            {saveStatus}
          </p>
        </div>
        {compact ? (
          <Link className="button button-secondary" href="/writer">
            Open Paper Writer
          </Link>
        ) : (
          <details className="relative">
            <summary className="button button-secondary cursor-pointer list-none">
              <FileDown aria-hidden="true" size={15} />
              Export
              <ChevronDown aria-hidden="true" size={14} />
            </summary>
            <div className="absolute right-0 z-10 mt-2 grid min-w-36 gap-1 rounded-lg border border-slate-200 bg-white p-2 shadow-lg">
              <button
                className="rounded px-3 py-2 text-left text-xs hover:bg-slate-50"
                disabled={exporting || !contentReady}
                onClick={() => void exportDraft("docx")}
                type="button"
              >
                Download DOCX
              </button>
              <button
                className="rounded px-3 py-2 text-left text-xs hover:bg-slate-50"
                disabled={exporting || !contentReady}
                onClick={() => void exportDraft("pdf")}
                type="button"
              >
                Download PDF
              </button>
            </div>
          </details>
        )}
      </header>

      {!compact && (
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 px-4 py-2">
          <button
            className="button button-secondary"
            disabled
            title="Coming in Stage 8"
            type="button"
          >
            Improve flow
          </button>
          <button
            className="button button-secondary"
            disabled
            title="Coming in Stage 8"
            type="button"
          >
            Expand
          </button>
          <button
            className="button button-secondary"
            onClick={checkCitations}
            type="button"
          >
            <Check aria-hidden="true" size={14} />
            Check citations
          </button>
        </div>
      )}

      {!compact && toolbar}
      {compact && compactToolbar}

      <div
        className={`draft-editor-content ${compact ? "draft-editor-compact" : ""}`}
      >
        {loading ? (
          <p className="p-5 text-sm text-slate-500">Loading draft…</p>
        ) : isDemoMode ? (
          <p className="p-5 text-sm text-slate-500">
            Draft editing is unavailable in Demo mode.
          </p>
        ) : !apiUrl || !projectId ? (
          <p className="p-5 text-sm text-slate-500">
            Select a project and configure the backend to edit a draft.
          </p>
        ) : (
          <EditorContent editor={editor} />
        )}
      </div>

      {!compact && (
        <div className="grid gap-4 border-t border-slate-200 p-4 lg:grid-cols-[minmax(0,1fr)_230px]">
          <section aria-label="Document outline">
            <h2 className="text-xs font-semibold text-slate-700">Outline</h2>
            {outline.length === 0 ? (
              <p className="mt-2 text-xs text-slate-500">
                Add headings to build the section outline.
              </p>
            ) : (
              <ol className="mt-2 grid gap-1">
                        {outline.map((item) => (
                          <li key={`${item.position}-${item.title}`}>
                    <button
                      className="text-left text-xs text-indigo-700 hover:underline"
                      onClick={() => editor?.commands.setTextSelection(item.position + 1)}
                      style={{ paddingLeft: `${Math.min(item.level - 1, 3) * 12}px` }}
                      type="button"
                    >
                      {item.title}
                    </button>
                  </li>
                ))}
              </ol>
            )}
          </section>
          <section aria-label="Reference panel">
            <h2 className="text-xs font-semibold text-slate-700">Reference Panel</h2>
            {selectedReference ? (
              <div className="mt-2 rounded-lg bg-slate-50 p-3">
                <p className="text-xs font-semibold">{selectedReference.title}</p>
                <p className="mt-1 text-[11px] text-slate-500">
                  {selectedReference.detail}
                </p>
              </div>
            ) : (
              <p className="mt-2 text-xs text-slate-500">
                Select a citation in the draft to view its source.
              </p>
            )}
            {references.length > 0 && (
              <ol className="mt-3 grid gap-2">
                {references.map((reference) => (
                  <li
                    className={`text-[11px] ${reference.item ? "text-slate-600" : "font-medium text-rose-700"}`}
                    key={referenceKey(reference.sourceType, reference.sourceId)}
                  >
                    [{reference.number}]{" "}
                    {reference.item?.title ?? "Missing from project library"}
                  </li>
                ))}
              </ol>
            )}
            {referenceError && (
              <p className="mt-2 text-xs text-rose-700" role="alert">
                {referenceError}
              </p>
            )}
          </section>
        </div>
      )}

      {!compact && (
        <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 px-4 py-2 text-[11px] text-slate-500">
          <span>{wordCount} words</span>
          <span>{references.length} cited source{references.length === 1 ? "" : "s"}</span>
          {auditMessage && (
            <span className="basis-full text-amber-800" role="status">
              {auditMessage}
            </span>
          )}
        </footer>
      )}

      {error && (
        <p className="border-t border-rose-100 bg-rose-50 px-4 py-2 text-xs text-rose-800" role="alert">
          {error}
        </p>
      )}

      {!compact && pickerOpen && (
        <div
          className="fixed inset-0 z-40 grid place-items-center bg-slate-950/30 p-4"
        >
          <section
            aria-labelledby="citation-picker-title"
            aria-modal="true"
            className="max-h-[80vh] w-full max-w-xl overflow-y-auto rounded-xl bg-white p-5 shadow-xl"
            role="dialog"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold" id="citation-picker-title">
                Insert a project reference
              </h2>
              <button
                aria-label="Close citation picker"
                className="rounded p-2 text-slate-500 hover:bg-slate-100"
                onClick={() => setPickerOpen(false)}
                type="button"
              >
                ×
              </button>
            </div>
            {referenceError && (
              <p className="mt-3 text-sm text-rose-700" role="alert">
                {referenceError}
              </p>
            )}
            {referenceItems.length === 0 ? (
              <p className="mt-4 text-sm text-slate-500">
                Save a paper or add a document to this project before citing it.
              </p>
            ) : (
              <ul className="mt-4 divide-y divide-slate-100">
                {referenceItems.map((item) => (
                  <li key={referenceKey(item.sourceType, item.sourceId)}>
                    <button
                      className="w-full rounded-md px-2 py-3 text-left hover:bg-slate-50"
                      onClick={() => insertReference(item)}
                      type="button"
                    >
                      <span className="block text-sm font-medium">{item.title}</span>
                      <span className="mt-1 block text-xs text-slate-500">
                        {item.detail || (item.sourceType === "paper" ? "Saved paper" : "Library document")}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </section>
  );
}
