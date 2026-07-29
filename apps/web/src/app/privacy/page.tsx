import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  alternates: {
    canonical: "/privacy"
  },
  description: "How op-q collects, uses, shares, and deletes data for the hosted Blob service.",
  title: "Privacy notice"
};

export default function PrivacyPage() {
  return (
    <main className="legal-page">
      <p className="legal-page__eyebrow">blob</p>
      <h1>Privacy notice</h1>
      <p className="legal-page__updated">Last updated 24 July 2026</p>

      <section>
        <h2>Who is responsible</h2>
        <p>
          The hosted Blob service is operated under the op-q identity from Sweden. op-q is the
          controller for personal data processed at blob.lifbom.com and api.blob.lifbom.com.
          Privacy questions and rights requests can be sent to hello@lifbom.com.
        </p>
      </section>

      <section>
        <h2>Data Blob processes</h2>
        <p>
          Depending on the features you use, Blob processes your email and authentication records;
          profile, trial, subscription, and billing identifiers; conversations, memories, notes,
          projects, tasks, schedules, and tool results; connector configuration and account labels;
          optional voice input; and technical information needed for security, reliability, and
          troubleshooting. Stripe handles full payment-card details; Blob does not store them.
        </p>
      </section>

      <section>
        <h2>Why the data is used</h2>
        <p>
          Data is used to create and secure your account, provide the assistant and the features you
          request, remember information you ask Blob to retain, run connected tools, manage trials
          and subscriptions, prevent abuse, diagnose failures, communicate service messages, and
          meet legal obligations.
        </p>
        <p>
          The legal bases are performance of the service contract, op-q&apos;s legitimate
          interests in operating and securing the service, your authorization for optional
          connectors and device permissions, and compliance with legal obligations.
        </p>
      </section>

      <section>
        <h2>Providers and connected services</h2>
        <p>
          Blob uses service providers for hosting, authentication and database storage, payments,
          transactional email, and optional AI or speech processing. Current providers can include
          Supabase, Stripe, Postmark, Fly.io, Vercel, OpenAI, Ollama, and ElevenLabs. Content is also
          sent to external services when you deliberately connect and use those services.
        </p>
        <p>
          Some providers may process data outside the European Economic Area. Where required,
          op-q relies on the provider&apos;s applicable transfer safeguards and contractual
          terms.
        </p>
      </section>

      <section>
        <h2>Retention and deletion</h2>
        <p>
          Assistant data is kept while your account exists so Blob can continue your work.
          Unsubscribed accounts that remain inactive for 12 months are deleted after a warning.
          You can delete your account sooner from your profile. Operational records are kept only
          as long as reasonably needed for security and reliability. Records required for legal,
          tax, or bookkeeping purposes may be retained for the legally required period, currently
          up to seven years for payment records.
        </p>
      </section>

      <section>
        <h2>Your choices and rights</h2>
        <p>
          You may ask for access, correction, deletion, restriction, or portability of your
          personal data, and may object to processing based on legitimate interests. You may
          disconnect optional services and withdraw consent-based permissions at any time. These
          rights can be limited where law requires or permits continued retention.
        </p>
        <p>
          Send requests to hello@lifbom.com. You may also complain to the Swedish
          Authority for Privacy Protection (IMY) or the data-protection authority where you live.
        </p>
      </section>

      <section>
        <h2>Open-source repository</h2>
        <p>
          Blob&apos;s public source repository contains software and documentation, not hosted
          users&apos; private data. The Apache-2.0 software license does not change how personal
          data is protected or grant access to the hosted service.
        </p>
      </section>

      <section>
        <h2>Changes</h2>
        <p>
          This notice will be updated when data practices materially change. If a change
          significantly affects existing users, op-q will provide notice before it applies
          where required.
        </p>
      </section>

      <p className="legal-page__back">
        <Link href="/terms">terms</Link>
        {" · "}
        <Link href="/">back to Blob</Link>
      </p>
    </main>
  );
}
