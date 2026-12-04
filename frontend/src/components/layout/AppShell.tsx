"use client";

import { Suspense, useState, type ReactNode } from "react";
import { Header } from "@/components/layout/Header";
import { Sidebar } from "@/components/layout/Sidebar";

interface AppShellProps {
  children: ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="flex min-h-screen bg-slate-50 text-foreground">
      <Suspense fallback={<aside className="hidden w-64 shrink-0 bg-slate-950 md:block" />}>
        <Sidebar
          collapsed={collapsed}
          onToggleCollapse={() => setCollapsed((c) => !c)}
          mobileOpen={mobileOpen}
          onCloseMobile={() => setMobileOpen(false)}
        />
      </Suspense>

      <div className="flex min-w-0 flex-1 flex-col">
        <Suspense fallback={<div className="h-16 border-b bg-card" />}>
          <Header onOpenMobileMenu={() => setMobileOpen(true)} />
        </Suspense>
        <main className="flex-1 overflow-x-hidden p-4 md:p-8">
          <Suspense fallback={<div className="p-6 text-sm text-muted-foreground">Loading...</div>}>
            {children}
          </Suspense>
        </main>
      </div>
    </div>
  );
}
