import type { AssistantResponse } from "@nova/contracts";

export function respondToCommand(rawCommand: string): AssistantResponse {
  const command = rawCommand.trim().toLowerCase();

  if (includesAny(command, ["activity", "running", "history"])) {
    return {
      caption: "Activity",
      faceState: "focused",
      speech: "Here is what I have been doing.",
      component: {
        id: "activity-preview",
        kind: "activity",
        title: "Activity",
        events: [
          {
            id: "activity-1",
            createdAt: new Date().toISOString(),
            detail: "Prototype session started.",
            title: "Nova woke up",
            tone: "success"
          },
          {
            id: "activity-2",
            createdAt: new Date().toISOString(),
            detail: "No external tools are connected yet.",
            title: "Tool router idle",
            tone: "neutral"
          }
        ]
      }
    };
  }

  if (includesAny(command, ["billing", "subscription", "plan"])) {
    return {
      caption: "Billing",
      faceState: "focused",
      speech: "I pulled up billing.",
      component: {
        id: "billing-preview",
        kind: "billing",
        planName: "Prototype",
        renewalLabel: "No billing changes can run without explicit approval.",
        status: "trial"
      }
    };
  }

  if (includesAny(command, ["delete my account", "delete account", "close account"])) {
    return {
      caption: "Approval needed",
      faceState: "waiting_for_approval",
      speech: "This needs confirmation.",
      component: {
        id: "delete-account-approval",
        kind: "approval",
        approval: {
          cancelLabel: "Keep account",
          confirmLabel: "Delete",
          description:
            "Deleting an account is permanent. Nova will never do this from conversation alone.",
          id: "delete-account",
          risk: "high",
          title: "Delete account?"
        }
      }
    };
  }

  if (includesAny(command, ["github", "connect git", "repo"])) {
    return {
      caption: "GitHub",
      faceState: "focused",
      speech: "GitHub connection is ready for approval.",
      component: {
        id: "github-connect",
        kind: "integration",
        provider: "github",
        status: "not_connected"
      }
    };
  }

  if (includesAny(command, ["change your name", "rename", "called"])) {
    return {
      caption: "Name",
      faceState: "focused",
      speech: "You can rename me here.",
      component: {
        currentValue: "Nova",
        id: "name-preference",
        kind: "preference",
        preference: "name",
        title: "Name"
      }
    };
  }

  if (includesAny(command, ["voice", "sound", "speak"])) {
    return {
      caption: "Voice",
      faceState: "focused",
      speech: "Choose a voice direction.",
      component: {
        currentValue: "Calm",
        id: "voice-preference",
        kind: "preference",
        options: ["Calm", "Warm", "Direct"],
        preference: "voice",
        title: "Voice"
      }
    };
  }

  if (includesAny(command, ["task", "todo", "to do"])) {
    return {
      caption: "Task",
      faceState: "focused",
      speech: "I drafted a task.",
      component: {
        draftTitle: rawCommand.trim().length > 0 ? rawCommand.trim() : "New task",
        id: "task-draft",
        kind: "task"
      }
    };
  }

  if (includesAny(command, ["stop", "cancel", "close"])) {
    return {
      caption: "Stopped",
      faceState: "idle",
      speech: "Stopped."
    };
  }

  return {
    caption: "Thinking",
    faceState: "thinking",
    speech: "I can show activity, billing, approvals, GitHub, voice, name, or tasks."
  };
}

function includesAny(value: string, needles: string[]) {
  return needles.some((needle) => value.includes(needle));
}
