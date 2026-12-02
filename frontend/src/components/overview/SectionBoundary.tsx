"use client";

import { Component, type ReactNode } from "react";
import { Unavailable } from "@/components/data/Unavailable";

type Props = { title: string; children: ReactNode };
type State = { failed: boolean };

/** Contains a render failure to one section so the rest of the page still renders. */
export class SectionBoundary extends Component<Props, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  render() {
    if (this.state.failed) {
      return (
        <section className="rounded-sm border border-line bg-raised">
          <header className="border-b border-line px-4 py-2.5">
            <h2 className="text-[17px] leading-tight">{this.props.title}</h2>
          </header>
          <div className="p-4">
            <Unavailable reason="data_unavailable" />
          </div>
        </section>
      );
    }
    return this.props.children;
  }
}
