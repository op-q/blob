type PricingCardProps = {
  billingPortalUrl: string;
  isSignedIn: boolean;
  onRequireLogin: () => void;
};

export function PricingCard({ billingPortalUrl, isSignedIn, onRequireLogin }: PricingCardProps) {
  const canManage = isSignedIn && Boolean(billingPortalUrl);
  const content = (
    <>
      <span>
        <span className="section-kicker">blob</span>
        <span className="pricing-card__price">€20</span>
      </span>
      <span className={isSignedIn ? "status-pill status-pill--active" : "status-pill"}>
        {isSignedIn ? "active" : "inactive"}
      </span>
    </>
  );

  if (canManage) {
    return (
      <a className="pricing-card pricing-card--interactive" href={billingPortalUrl} aria-label="Manage subscription">
        {content}
      </a>
    );
  }

  return (
    <button
      className="pricing-card pricing-card--interactive"
      disabled={isSignedIn}
      onClick={onRequireLogin}
      type="button"
    >
      {content}
    </button>
  );
}
