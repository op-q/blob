"use client";

import { useEffect, useState } from "react";

import { Modal } from "./ui/modal";
import { CardIcon } from "./ui/account-icons";

type PurchaseModalProps = {
  isOpen: boolean;
  priceLabel: string;
  notice?: string | null;
  onClose: () => void;
  onSubscribe: () => void;
};

const perks = ["Voice companion on every device", "Memory that carries between chats", "Cancel anytime"];

export function PurchaseModal({ isOpen, priceLabel, notice, onClose, onSubscribe }: PurchaseModalProps) {
  const [view, setView] = useState<"checkout" | "add-card">("checkout");
  const [cardReady, setCardReady] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setView("checkout");
      setCardReady(false);
    }
  }, [isOpen]);

  const title = view === "add-card" ? "Add card" : "Subscribe";
  const subtitle =
    view === "add-card"
      ? "Card entry connects to Stripe once billing keys are set."
      : "Blob, everywhere you are.";

  return (
    <Modal isOpen={isOpen} onClose={onClose} subtitle={subtitle} title={title}>
      {view === "add-card" ? (
        <AddCardView
          onBack={() => setView("checkout")}
          onSaved={() => {
            setCardReady(true);
            setView("checkout");
          }}
        />
      ) : (
        <CheckoutView
          cardReady={cardReady}
          notice={notice}
          priceLabel={priceLabel}
          onAddCard={() => setView("add-card")}
          onSubscribe={onSubscribe}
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
    </div>
  );
}

type AddCardViewProps = {
  onBack: () => void;
  onSaved: () => void;
};

function AddCardView({ onBack, onSaved }: AddCardViewProps) {
  return (
    <div className="purchase-view">
      <div className="card-form">
        <label className="field card-form__field">
          <span className="field__label">Card number</span>
          <input autoComplete="off" inputMode="numeric" placeholder="1234 1234 1234 1234" type="text" />
        </label>
        <div className="card-form__row">
          <label className="field card-form__field">
            <span className="field__label">Expiry</span>
            <input autoComplete="off" inputMode="numeric" placeholder="MM / YY" type="text" />
          </label>
          <label className="field card-form__field">
            <span className="field__label">CVC</span>
            <input autoComplete="off" inputMode="numeric" placeholder="123" type="text" />
          </label>
        </div>
      </div>

      <p className="purchase-note">Demo entry — no card is stored or charged until Stripe is connected.</p>

      <div className="purchase-actions">
        <button className="purchase-ghost" onClick={onBack} type="button">
          Back
        </button>
        <button className="purchase-submit purchase-submit--inline" onClick={onSaved} type="button">
          Save card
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
