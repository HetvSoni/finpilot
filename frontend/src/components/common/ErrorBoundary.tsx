import { AlertTriangle } from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";

/** Catches render errors in a page so one broken view never blanks the whole app. */
export class PageErrorBoundary extends React.Component<{ children: React.ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error) {
    // Log only the message, never page data.
    console.error("FinPilot page error:", error.message);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="mx-auto mt-16 max-w-md rounded-xl border bg-card p-6 text-center shadow-card">
        <AlertTriangle className="mx-auto h-8 w-8 text-warning" />
        <h2 className="mt-3 font-semibold">This page ran into a problem</h2>
        <p className="mt-1 text-sm text-muted-foreground">Your data is safe. Try again, or open another page from the menu.</p>
        <Button className="mt-4" onClick={() => this.setState({ error: null })}>Try again</Button>
      </div>
    );
  }
}
