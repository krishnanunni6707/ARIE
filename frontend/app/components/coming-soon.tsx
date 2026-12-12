import type { LucideIcon } from "lucide-react";
import { Badge, Card } from "./ui";

export default function ComingSoon({
  title,
  description,
  stage,
  icon: Icon,
}: {
  title: string;
  description: string;
  stage: string;
  icon: LucideIcon;
}) {
  return (
    <div className="page-stack">
      <div className="page-heading">
        <p className="eyebrow">Research workspace</p>
        <h1>{title}</h1>
        <p className="page-description">{description}</p>
      </div>
      <Card className="coming-card">
        <span className="coming-icon"><Icon size={22} /></span>
        <Badge tone="indigo">Coming in {stage}</Badge>
        <h2>{title} workspace</h2>
        <p>
          This area is being built in phases. Your real project data will appear
          here when the feature is connected.
        </p>
        <button
          className="button button-disabled"
          disabled
          title={`Coming in ${stage}`}
          type="button"
        >
          Coming in {stage}
        </button>
      </Card>
    </div>
  );
}
