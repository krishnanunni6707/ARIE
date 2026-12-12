import type { HTMLAttributes, Key, ReactNode } from "react";
import type { LucideIcon } from "lucide-react";

export function Card({
  className = "",
  ...props
}: HTMLAttributes<HTMLElement>) {
  return <section className={`surface-card ${className}`} {...props} />;
}

export function Chip({
  children,
  selected = false,
}: {
  children: ReactNode;
  selected?: boolean;
}) {
  return (
    <span className={`chip${selected ? " chip-selected" : ""}`}>{children}</span>
  );
}

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "indigo" | "success" | "amber";
}) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function StatCard({
  title,
  value,
  detail,
  icon: Icon,
}: {
  title: string;
  value: string;
  detail: string;
  icon: LucideIcon;
}) {
  return (
    <Card className="stat-card">
      <div className="stat-icon"><Icon size={18} strokeWidth={1.8} /></div>
      <p className="stat-label">{title}</p>
      <p className="stat-value">{value}</p>
      <p className="stat-detail">{detail}</p>
    </Card>
  );
}

export function RightPanel({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <Card className="right-panel-card">
      <h2 className="panel-title">{title}</h2>
      {children}
    </Card>
  );
}

export function CitationChip({
  label,
  quote,
  page,
}: {
  label: string;
  quote: string;
  page: number | null;
}) {
  return (
    <span
      className="citation-chip"
      title={`${quote}\nPage ${page ?? "not available"}`}
    >
      {label}
    </span>
  );
}

export function AgentStatusRow({
  name,
  detail,
  status,
}: {
  name: string;
  detail: string;
  status: "Active" | "Ready" | "Idle" | "Error";
}) {
  return (
    <div className="agent-status-row">
      <span className={`status-dot status-${status.toLowerCase()}`} />
      <div className="min-w-0 flex-1">
        <p className="agent-name">{name}</p>
        <p className="agent-detail">{detail}</p>
      </div>
      <Badge tone={status === "Active" ? "indigo" : status === "Error" ? "amber" : "success"}>
        {status}
      </Badge>
    </div>
  );
}

export function StageCard({
  number,
  title,
  description,
  status,
}: {
  number: number;
  title: string;
  description: string;
  status: "complete" | "active" | "pending";
}) {
  return (
    <Card className={`stage-card stage-${status}`}>
      <span className="stage-number">{number}</span>
      <p className="stage-title">{title}</p>
      <p className="stage-description">{description}</p>
    </Card>
  );
}

export function DataTable<Row>({
  columns,
  rows,
  getRowKey,
}: {
  columns: {
    key: string;
    label: string;
    render?: (row: Row) => ReactNode;
  }[];
  rows: Row[];
  getRowKey: (row: Row) => Key;
}) {
  return (
    <div className="table-scroll">
      <table className="data-table">
        <thead>
          <tr>{columns.map((column) => <th key={column.key}>{column.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={getRowKey(row)}>
              {columns.map((column) => (
                <td key={column.key}>
                  {column.render ? column.render(row) : String(row[column.key as keyof Row] ?? "")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
