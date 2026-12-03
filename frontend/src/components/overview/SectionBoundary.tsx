"use client";

import { Component, type ReactNode } from "react";
import { Unavailable } from "@/components/data/Unavailable";
import { Card } from "@/components/ui/Card";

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
        <Card title={this.props.title}>
          <Unavailable reason="data_unavailable" />
        </Card>
      );
    }
    return this.props.children;
  }
}
