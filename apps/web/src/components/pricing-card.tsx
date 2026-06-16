type PricingCardProps = {
  isActive: boolean;
};

export function PricingCard({ isActive }: PricingCardProps) {
  return (
    <section className="pricing-card" aria-label="Pricing">
      <div>
        <p className="section-kicker">blob</p>
        <h2>€20</h2>
      </div>
      <p className={isActive ? "status-pill status-pill--active" : "status-pill"}>
        {isActive ? "active" : "monthly"}
      </p>
    </section>
  );
}
  