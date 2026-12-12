"use client";

import Link from "next/link";
import { CalendarDays, FileText, Users } from "lucide-react";
import { demoOverview } from "../../src/demo/overview";
import { isDemoMode, useProjectContext } from "../project-context";
import { RightPanel } from "./ui";

export default function OverviewAside() {
  const { activeProject } = useProjectContext();

  return (
    <aside className="right-rail" aria-label="Project overview details">
      <RightPanel title="Collaborators">
        {isDemoMode ? (
          <div className="rail-list">
            {demoOverview.collaborators.map((name, index) => (
              <div className="collaborator-row" key={name}>
                <span className={`avatar avatar-${index + 1}`}>{name.charAt(0)}</span>
                <span>{name}</span>
              </div>
            ))}
          </div>
        ) : (
          <p className="empty-copy">Collaborator details are not available yet.</p>
        )}
      </RightPanel>

      <RightPanel title="Upcoming milestones">
        {isDemoMode ? (
          <div className="rail-list">
            {demoOverview.milestones.map((item) => (
              <div className="milestone-row" key={item.title}>
                <CalendarDays size={16} />
                <div>
                  <p>{item.title}</p>
                  <span className="milestone-meta">{item.date}</span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="empty-copy">No milestones are connected to this project.</p>
        )}
      </RightPanel>

      <RightPanel title="Saved resources">
        {isDemoMode ? (
          <div className="rail-list">
            {demoOverview.resources.map((resource) => (
              <div className="resource-row" key={resource}>
                <FileText size={16} />
                <span>{resource}</span>
              </div>
            ))}
          </div>
        ) : (
          <div className="rail-empty">
            <Users size={18} />
            <p>Save a resource to keep it close to your project.</p>
          </div>
        )}
      </RightPanel>

      {!activeProject && (
        <Link className="rail-link" href="/projects">
          Create your first research project
        </Link>
      )}
    </aside>
  );
}
