export type ApprovalRisk = "low" | "medium" | "high";

export type ApprovalRequest = {
  id: string;
  title: string;
  description: string;
  risk: ApprovalRisk;
  confirmLabel: string;
  cancelLabel: string;
};

export type ApprovalResult = {
  approvalId: string;
  confirmed: boolean;
};
