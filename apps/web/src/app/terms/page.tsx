import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  alternates: {
    canonical: "/terms"
  },
  description: "Terms of service for Blob: subscription, billing, cancellation, and data.",
  title: "Terms of service"
};

export default function TermsPage() {
  return (
    <main className="legal-page">
      <p className="legal-page__eyebrow">blob</p>
      <h1>Terms of service</h1>
      <p className="legal-page__updated">Last updated 24 July 2026</p>

      <section>
        <h2>The service</h2>
        <p>
          Blob is a personal AI companion operated by op-q from Sweden and offered as a monthly
          subscription at blob.lifbom.com.
          New accounts start with a free trial; after that, using Blob requires an active
          subscription.
        </p>
      </section>

      <section>
        <h2>Subscription and billing</h2>
        <p>
          The subscription renews automatically every month at the price shown at purchase.
          Payments are handled by Stripe; Blob never stores your full card number. By subscribing
          you ask for the service to start immediately, and you acknowledge that this waives the
          EU 14-day right of withdrawal for the started subscription.
        </p>
      </section>

      <section>
        <h2>Cancellation — no refunds</h2>
        <p>
          You can cancel anytime from billing. Your access then continues to the end of the paid
          period, and the subscription simply does not renew. Started periods are not refunded,
          in full or in part. This does not limit any refund rights that consumer law gives you
          where the service was faulty.
        </p>
      </section>

      <section>
        <h2>Deleting your account</h2>
        <p>
          You can delete your account anytime from your profile. Deletion ends any active
          subscription immediately — remaining paid time is forfeited and not refunded — and your
          account and personal data are removed.
        </p>
      </section>

      <section>
        <h2>Your data</h2>
        <p>
          Your data is kept while your account exists so Blob can remember you, including while a
          lapsed account sleeps — come back and everything is still there. Accounts that stay
          inactive without a subscription for 12 months are deleted, with a warning email first.
          Records we are legally required to keep, such as bookkeeping records of payments, are
          retained for as long as that law requires (currently seven years) even after deletion.
        </p>
      </section>

      <section>
        <h2>Changes and contact</h2>
        <p>
          If these terms change in a way that matters, you will be told before the change applies
          to you. Questions go to hello@lifbom.com.
        </p>
      </section>

      <p className="legal-page__back">
        <Link href="/privacy">privacy</Link>
        {" · "}
        <Link href="/">back to Blob</Link>
      </p>
    </main>
  );
}
