import { StickyNote } from "lucide-react";
import ComingSoon from "../components/coming-soon";

export default function NotesPage() {
  return (
    <ComingSoon
      description="Keep research notes connected to your projects and sources."
      icon={StickyNote}
      stage="Stage 6 Phase C"
      title="Research Notes"
    />
  );
}
