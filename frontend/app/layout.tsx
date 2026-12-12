import type { Metadata } from "next";
import "@fontsource-variable/inter";
import AppShell from "./components/app-shell";
import "./globals.css";
import { ProjectProvider } from "./project-context";

export const metadata: Metadata = {
  title: "ARIE | Research Intelligence Engine",
  description: "Evidence-grounded research workspace",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <ProjectProvider>
          <AppShell>{children}</AppShell>
        </ProjectProvider>
      </body>
    </html>
  );
}
