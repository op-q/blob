export type ActivityTone = "neutral" | "success" | "warning" | "danger";

export type ActivityEvent = {
  id: string;
  createdAt: string;
  title: string;
  detail?: string;
  tone: ActivityTone;
};
