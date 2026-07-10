// Minimal Postmark template sender (same raw-API pattern as Ponchii's ops
// digest worker — no SDK dependency for one endpoint). Templates live in the
// Postmark dashboard and are addressed by alias; see docs/services/postmark.md
// for the dormancy-warning template content and setup.

const POSTMARK_API_URL = "https://api.postmarkapp.com/email/withTemplate";

export type PostmarkTemplateEmail = {
  to: string;
  templateAlias: string;
  templateModel: Record<string, string>;
};

export async function sendPostmarkTemplateEmail(email: PostmarkTemplateEmail): Promise<void> {
  const token = process.env.POSTMARK_SERVER_TOKEN;

  if (!token) {
    throw new Error("Set POSTMARK_SERVER_TOKEN.");
  }

  // Blob shares Ponchii's Postmark server and verified sender signature, so
  // the same fallback as the Ponchii repo applies (owner decision 2026-07-10).
  const from = process.env.POSTMARK_FROM_EMAIL || "hello@ponchii.com";

  const response = await fetch(POSTMARK_API_URL, {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      "X-Postmark-Server-Token": token
    },
    body: JSON.stringify({
      From: from,
      To: email.to,
      TemplateAlias: email.templateAlias,
      TemplateModel: email.templateModel,
      MessageStream: "outbound"
    })
  });

  if (!response.ok) {
    const body = await response.text().catch(() => "");
    throw new Error(`Postmark send failed (${response.status}): ${body.slice(0, 300)}`);
  }
}

export function dormancyTemplateAlias(): string {
  return process.env.POSTMARK_DORMANCY_TEMPLATE_ALIAS ?? "account-dormancy-warning";
}
