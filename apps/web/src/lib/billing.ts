async function postBilling<T>(path: string, accessToken: string, body?: Record<string, unknown>): Promise<T> {
  if (!accessToken) {
    throw new Error("Sign in again before managing billing.");
  }

  const response = await fetch(path, {
    body: JSON.stringify(body ?? {}),
    headers: {
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json"
    },
    method: "POST"
  });

  const text = await response.text();
  const data = parseJsonObject(text);

  if (!response.ok) {
    throw new Error(errorMessageFromPayload(data, response.status));
  }

  return data as T;
}

export async function startCardSetup(accessToken: string): Promise<string> {
  const { clientSecret } = await postBilling<{ clientSecret: string }>(
    "/api/billing/setup-intent",
    accessToken
  );

  return clientSecret;
}

export async function subscribeWithSetupIntent(
  accessToken: string,
  setupIntentId: string
): Promise<string> {
  const { status } = await postBilling<{ status: string }>("/api/billing/subscribe", accessToken, {
    setupIntentId
  });

  return status;
}

// Opens Stripe's per-user Customer Portal in a new tab. Returns false (instead
// of throwing) so callers can show an inline notice without a try/catch.
export async function openBillingPortal(accessToken: string): Promise<string | null> {
  try {
    const { url } = await postBilling<{ url: string }>("/api/billing/portal", accessToken, {
      returnPath: typeof window !== "undefined" ? window.location.pathname : "/"
    });

    window.open(url, "_blank", "noopener,noreferrer");
    return null;
  } catch (error) {
    return error instanceof Error ? error.message : "Could not open the billing portal.";
  }
}

function parseJsonObject(text: string) {
  if (!text) {
    return {};
  }

  try {
    const value = JSON.parse(text);
    return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

function errorMessageFromPayload(payload: Record<string, unknown>, status: number) {
  const message = typeof payload.error === "string" ? payload.error : null;
  return message ?? `Billing request failed with status ${status}.`;
}
