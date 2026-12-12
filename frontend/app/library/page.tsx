"use client";

import { useProjectContext } from "../project-context";
import DocumentLibrary from "../document-library";

export default function LibraryPage() {
  const { activeProjectId } = useProjectContext();
  return <DocumentLibrary key={activeProjectId} />;
}
