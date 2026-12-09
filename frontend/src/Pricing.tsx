import { useEffect, useState } from 'react';

type PlanItem = {
  code: string;
  name: string;
  monthly_price_cents: number;
  currency: string;
  proposed_domain_quota: number;
  features: string[];
  purchasable: boolean;
};

const FALLBACK_PLANS: PlanItem[] = [
  {
    code: 'free',
    name: 'Free',
    monthly_price_cents: 0,
    currency: 'USD',
    proposed_domain_quota: 1,
    features: ['Personal projects', 'Basic DNS management', 'Rule-based name generator'],
    purchasable: false,
  },
  {
    code: 'pro',
    name: 'Pro',
    monthly_price_cents: 499,
    currency: 'USD',
    proposed_domain_quota: 10,
    features: ['Developer projects', 'Advanced DNS management', 'Priority configuration diagnostics'],
    purchasable: false,
  },
  {
    code: 'business',
    name: 'Business',
    monthly_price_cents: 1499,
    currency: 'USD',
    proposed_domain_quota: 50,
    features: ['Multiple projects', 'Team-oriented features', 'Extended API rate limits'],
    purchasable: false,
  },
];

function formatPrice(cents: number, currency: string) {
  if (cents === 0) return '$0';
  return new Intl.NumberFormat('en-US', { style: 'currency', currency }).format(cents / 100);
}

export default function Pricing() {
  const [plans, setPlans] = useState<PlanItem[]>(FALLBACK_PLANS);
  const [paymentsEnabled, setPaymentsEnabled] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/v1/billing/plans', { signal: controller.signal })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!controller.signal.aborted && data?.plans?.length) {
          setPlans(data.plans);
          setPaymentsEnabled(Boolean(data.payments_enabled));
        }
      })
      .catch(() => {
        // Keep transparent static fallback when static demo or offline.
      });
    return () => controller.abort();
  }, []);

  return (
    <section className="features" id="pricing">
      <div className="sectiontag">PROPOSED PLANS</div>
      <h2>Choose your future workspace.</h2>
      <p className="muted">
        Pricing preview only. {paymentsEnabled ? 'Checkout requires an authenticated account.' : 'Paid subscriptions, billing and public DNS are not available. All existing accounts retain their five-name preview quota.'}
      </p>
      <div className="cards">
        {plans.map((p) => (
          <article key={p.code}>
            <h3>{p.name}</h3>
            <h2>
              {formatPrice(p.monthly_price_cents, p.currency)}
              <small> / month</small>
            </h2>
            <p>
              {p.proposed_domain_quota} planned {p.proposed_domain_quota === 1 ? 'reservation' : 'reservations'}
            </p>
            <ul>
              {p.features.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <p className="muted">{p.purchasable ? 'Available in dashboard' : 'Planned · not purchasable'}</p>
          </article>
        ))}
      </div>
      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              <th>Comparison</th>
              {plans.map((p) => (
                <th key={p.code}>{p.name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Monthly price</td>
              {plans.map((p) => (
                <td key={p.code}>{formatPrice(p.monthly_price_cents, p.currency)}</td>
              ))}
            </tr>
            <tr>
              <td>Proposed domain limit</td>
              {plans.map((p) => (
                <td key={p.code}>{p.proposed_domain_quota}</td>
              ))}
            </tr>
            <tr>
              <td>Current preview quota</td>
              {plans.map((p) => (
                <td key={p.code}>5 preserved</td>
              ))}
            </tr>
            <tr>
              <td>Checkout status</td>
              {plans.map((p) => (
                <td key={p.code}>{p.purchasable ? 'Enabled' : 'Disabled'}</td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  );
}
