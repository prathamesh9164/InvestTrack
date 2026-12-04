"use client";

import { motion } from "framer-motion";

interface PlaceholderPageProps {
  title: string;
  description: string;
}

export function PlaceholderPage({ title, description }: PlaceholderPageProps) {
  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="mx-auto max-w-5xl space-y-6"
    >
      <header className="border-b pb-4">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{description}</p>
      </header>

      <div className="rounded-lg border border-dashed bg-card p-10 text-center text-sm text-muted-foreground">
        Module initialized. Implementation will follow in subsequent steps.
      </div>
    </motion.section>
  );
}
