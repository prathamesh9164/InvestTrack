import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { AuthGate } from "@/components/auth/AuthGate";
import { ToastProvider } from "@/components/ui/ToastProvider";
import { PreferencesProvider } from "@/contexts/PreferencesContext";
import "./globals.css";

export const metadata: Metadata = {
  title: "InvestTrack — Personal Investment Portfolio Manager",
  description:
    "Track Indian and US stocks, mutual funds, SIPs, and ETFs in a single private portfolio.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full font-sans">
        <PreferencesProvider>
          <ToastProvider>
            <AuthGate>
              <AppShell>{children}</AppShell>
            </AuthGate>
          </ToastProvider>
        </PreferencesProvider>
      </body>
    </html>
  );
}
