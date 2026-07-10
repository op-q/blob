"use client";

import { useEffect, useMemo, useState } from "react";
import { Elements, PaymentElement, useElements, useStripe } from "@stripe/react-stripe-js";

import { Modal } from "./ui/modal";
import { CardIcon } from "./ui/account-icons";
import { startCardSetup } from "../lib/billing";
import { getStripePromise, hasStripePublishableKey } from "../lib/stripe-client";

type PurchaseModalProps = {
  accessToken: string | null;
  isOpen: boolean;
  priceLabel: string;
  notice?: string | null;
  onClose: () => void;
  onSubscribe: (setupIntentId: string) => void;
};

const perks = ["Voice companion on every device", "Memory that carries between chats", "Cancel anytime"];

export function PurchaseModal({
  accessToken,
  isOpen,
  priceLabel,
  notice,
  onClose,
  onSubscribe
}: PurchaseModalProps) {
  const [view, setView] = useState<"checkout" | "add-card">("checkout");
  const [setupIntentId, setSetupIntentId] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setView("checkout");
      setSetupIntentId(null);
    }
  }, [isOpen]);

  const title = view === "add-card" ? "Add card" : "Subscribe";
  const subtitle =
    view === "add-card" ? "Stripe stores the card. Blob never sees the full number." : "Blob, everywhere you are.";

  return (
    <Modal isOpen={isOpen} onClose={onClose} subtitle={subtitle} title={title}>
      {view === "add-card" ? (
        <AddCardView
          accessToken={accessToken}
          onBack={() => setView("checkout")}
          onSaved={(id) => {
            setSetupIntentId(id);
            setView("checkout");
          }}
        />
      ) : (
        <CheckoutView
          cardReady={Boolean(setupIntentId)}
          notice={notice}
          priceLabel={priceLabel}
          onAddCard={() => setView("add-card")}
          onSubscribe={() => {
            if (setupIntentId) {
              onSubscribe(setupIntentId);
            }
          }}
        />
      )}
    </Modal>
  );
}

type CheckoutViewProps = {
  cardReady: boolean;
  notice?: string | null;
  priceLabel: string;
  onAddCard: () => void;
  onSubscribe: () => void;
};

function CheckoutView({ cardReady, notice, priceLabel, onAddCard, onSubscribe }: CheckoutViewProps) {
  return (
    <div className="purchase-view">
      <div className="purchase-plan">
        <div className="purchase-plan__head">
          <span className="purchase-plan__name">blob</span>
          <span className="purchase-plan__price">
            {priceLabel}
            <small>/mo</small>
          </span>
        </div>
        <ul className="purchase-plan__perks">
          {perks.map((perk) => (
            <li key={perk}>
              <CheckIcon />
              {perk}
            </li>
          ))}
        </ul>
      </div>

      <button
        className={cardReady ? "purchase-method purchase-method--ready" : "purchase-method"}
        onClick={onAddCard}
        type="button"
      >
        <span className="purchase-method__icon" aria-hidden="true">
          <CardIcon />
        </span>
        <span className="purchase-method__text">
          {cardReady ? "Card ready" : "Add a card"}
        </span>
        <span className="purchase-method__cue" aria-hidden="true">
          {cardReady ? "edit" : "add"}
        </span>
      </button>

      <button
        className="purchase-submit"
        disabled={!cardReady}
        onClick={onSubscribe}
        type="button"
      >
        Subscribe · {priceLabel}/mo
      </button>

      <p className="purchase-note">{notice ?? "You can cancel anytime from billing."}</p>
      <p className="purchase-note purchase-note--terms">
        By subscribing you agree to the <a href="/terms">terms</a>: Blob starts immediately
        (waiving the EU 14-day withdrawal right) and started periods are not refunded.
      </p>
    </div>
  );
}

type AddCardViewProps = {
  accessToken: string | null;
  onBack: () => void;
  onSaved: (setupIntentId: string) => void;
};

function AddCardView({ accessToken, onBack, onSaved }: AddCardViewProps) {
  const [clientSecret, setClientSecret] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const stripePromise = useMemo(() => getStripePromise(), []);

  useEffect(() => {
    let cancelled = false;

    async function start() {
      setLoading(true);
      setError(null);

      try {
        if (!accessToken) {
          throw new Error("Sign in again before adding a card.");
        }

        const secret = await startCardSetup(accessToken);
        if (!cancelled) {
          setClientSecret(secret);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Could not start card setup.");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void start();

    return () => {
      cancelled = true;
    };
  }, [accessToken]);

  if (!hasStripePublishableKey || !stripePromise) {
    return (
      <div className="purchase-view">
        <p className="purchase-note">Set NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY to enable card entry.</p>
        <div className="purchase-actions">
          <button className="purchase-ghost" onClick={onBack} type="button">
            Back
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="purchase-view">
      {loading ? <p className="purchase-note">Preparing secure card entry…</p> : null}

      {!loading && error ? (
        <>
          <p className="form-status form-status--error">{error}</p>
          <div className="purchase-actions">
            <button className="purchase-ghost" onClick={onBack} type="button">
              Back
            </button>
          </div>
        </>
      ) : null}

      {!loading && !error && clientSecret ? (
        <Elements options={{ clientSecret }} stripe={stripePromise}>
          <CardForm clientSecret={clientSecret} onBack={onBack} onSaved={onSaved} />
        </Elements>
      ) : null}
    </div>
  );
}

type CardFormProps = {
  clientSecret: string;
  onBack: () => void;
  onSaved: (setupIntentId: string) => void;
};

function CardForm({ clientSecret, onBack, onSaved }: CardFormProps) {
  const stripe = useStripe();
  const elements = useElements();
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSave() {
    if (!stripe || !elements) {
      return;
    }

    setSubmitting(true);
    setError(null);

    const submitResult = await elements.submit();
    if (submitResult.error) {
      setSubmitting(false);
      setError(submitResult.error.message ?? "Check your card details.");
      return;
    }

    const { error: confirmError, setupIntent } = await stripe.confirmSetup({
      elements,
      clientSecret,
      redirect: "if_required"
    });

    if (confirmError) {
      setSubmitting(false);
      setError(confirmError.message ?? "Could not save this card.");
      return;
    }

    if (!setupIntent || setupIntent.status !== "succeeded") {
      setSubmitting(false);
      setError("Card setup did not finish. Please try again.");
      return;
    }

    onSaved(setupIntent.id);
  }

  return (
    <div className="card-form">
      <PaymentElement options={{ fields: { billingDetails: { address: "never" } } }} />

      {error ? <p className="form-status form-status--error">{error}</p> : null}

      <p className="purchase-note">Saving a card does not charge it — subscribing does.</p>

      <div className="purchase-actions">
        <button className="purchase-ghost" disabled={submitting} onClick={onBack} type="button">
          Back
        </button>
        <button
          className="purchase-submit purchase-submit--inline"
          disabled={submitting || !stripe || !elements}
          onClick={handleSave}
          type="button"
        >
          {submitting ? "Saving…" : "Save card"}
        </button>
      </div>
    </div>
  );
}

function CheckIcon() {
  return (
    <svg fill="none" height="15" viewBox="0 0 24 24" width="15" aria-hidden="true">
      <path
        d="M5 12.5l4.5 4.5L19 7"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="2.2"
      />
    </svg>
  );
}
