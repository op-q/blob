type Invoice = {
  amount: string;
  date: string;
  id: string;
  status: string;
};

type InvoiceListProps = {
  invoices: Invoice[];
  isSignedIn: boolean;
};

export function InvoiceList({ invoices, isSignedIn }: InvoiceListProps) {
  return (
    <section className="invoice-section" aria-label="Invoices">
      <div className="section-heading">
        <p className="section-kicker">billing</p>
        <h2>invoices</h2>
      </div>

      {!isSignedIn ? <p className="empty-line">sign in to see invoices</p> : null}

      {isSignedIn && invoices.length === 0 ? <p className="empty-line">no invoices yet</p> : null}

      {invoices.length > 0 ? (
        <div className="invoice-list">
          {invoices.map((invoice) => (
            <article className="invoice-row" key={invoice.id}>
              <span>{invoice.date}</span>
              <span>{invoice.amount}</span>
              <span>{invoice.status}</span>
            </article>
          ))}
        </div>
      ) : null}
    </section>
  );
}
