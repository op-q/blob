import type { ActivityEvent } from "./activity";
import type { ApprovalRequest } from "./approval";

export type AssistantComponent =
  | {
      id: string;
      kind: "activity";
      title: string;
      events: ActivityEvent[];
    }
  | {
      id: string;
      kind: "approval";
      approval: ApprovalRequest;
    }
  | {
      id: string;
      kind: "billing";
      planName: string;
      status: "trial" | "active" | "past_due" | "canceled";
      renewalLabel: string;
    }
  | {
      id: string;
      kind: "integration";
      provider: "github";
      status: "connected" | "not_connected";
    }
  | {
      id: string;
      kind: "preference";
      preference: "name" | "voice";
      title: string;
      currentValue: string;
      options?: string[];
    }
  | {
      id: string;
      kind: "task";
      draftTitle: string;
    };

export type ComponentResult = {
  componentId: string;
  action: string;
  value?: unknown;
};
