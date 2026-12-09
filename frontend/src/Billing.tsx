import { useEffect, useState } from 'react';
import { errorText, request } from './managementApi';

type PlanItem = {
  code: 'free' | 'pro' | 'business';
  name: string;
  monthly_price_cents: number;
  currency: string;
  proposed_domain_quota: number;
  features: string[];
  purchasable: boolean;
};

type PlansResponse = {
  payments_enabled: boolean;
  provider: string;
  preview_quota_preserved: number;
  plans: PlanItem[];
};

type SubscriptionInfo = {
  plan_code: string;
  plan_name: string;
  monthly_price_cents: number;
  currency: string;
  status: string;
  provider: string;
  payments_enabled: boolean;
  effective_domain_quota: number;
  proposed_domain_quota: number;
  quota_policy: string;
  domains_used: number;
  domains_remaining: number;
  cancel_at_period_end: boolean;
  current_period_start: string | null;
  current_period_end: string | null;
};

type BillingRecordItem = {
  id: number;
  plan_code: string;
  amount_cents: number;
  currency: string;
  status: string;
  provider: string;
  description: string;
  created_at: string;
};

type HistoryResponse = {
  payments_enabled: boolean;
  records: BillingRecordItem[];
};

function formatPrice(cents: number, currency: string) {
  if (cents === 0) return '$0';
  return new Intl.NumberFormat('en-US', { style: 'currency', currency }).format(cents / 100);
}

export default function Billing({ token, domainCount }: { token: string; domainCount: number }) {
  const [sub, setSub] = useState<SubscriptionInfo | null>(null);
  const [catalog, setCatalog] = useState<PlansResponse | null>(null);
  const [history, setHistory] = useState<BillingRecordItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyPlan, setBusyPlan] = useState('');
  const [error, setError] = useState('');
  const [actionMessage, setActionMessage] = useState('');
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError('');
    Promise.all([
      request<SubscriptionInfo>(token, '/billing/subscription', 'GET', undefined, controller.signal),
      request<PlansResponse>(token, '/billing/plans', 'GET', undefined, controller.signal),
      request<HistoryResponse>(token, '/billing/history', 'GET', undefined, controller.signal),
    ])
      .then(([subscription, plans, hist]) => {
        if (controller.signal.aborted) return;
        setSub(subscription);
        setCatalog(plans);
        setHistory(hist.records);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(errorText(e));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [token, domainCount, revision]);

  async function requestPlan(code: 'free' | 'pro' | 'business', action: 'upgrade' | 'downgrade') {
    setBusyPlan(code);
    setActionMessage('');
    try {
      const res = await request<{ status: string }>(token, '/billing/plan-change', 'POST', { plan_code: code, action });
      setActionMessage(`Plan request status: ${res.status}`);
      setRevision((v) => v + 1);
    } catch (e) {
      setActionMessage(errorText(e));
    } finally {
      setBusyPlan('');
    }
  }

  return (
    <section className="management" id="billing">
      <div className="accountbar">
        <div>
          <span className="sectiontag">BILLING FOUNDATIONS</span>
          <h3>Plan, usage and billing</h3>
        </div>
        <button type="button" disabled={loading} onClick={() => setRevision((v) => v + 1)}>
          Refresh billing
        </button>
      </div>
      <p className="muted">
        Payment processing is disabled in this preview. Existing accounts retain their 5-domain preview quota and no real charges or paid activations occur.
      </p>

      {loading && <p role="status">Loading billing status…</p>}
      {error && <p role="alert" className="error">{error}</p>}

      {sub && (
        <div className="metrics">
          <article>
            <span className="muted">Current plan</span>
            <h3>{sub.plan_name}</h3>
            <p className="muted">
              Status: {sub.status.replaceAll('_', ' ')} · Provider: {sub.provider}
            </p>
          </article>
          <article>
            <span className="muted">Active domain usage</span>
            <h3>
              {sub.domains_used} / {sub.effective_domain_quota}
            </h3>
            <meter min={0} max={Math.max(sub.effective_domain_quota, 1)} value={sub.domains_used} />
            <p className="muted">{sub.domains_remaining} remaining in current preview quota</p>
          </article>
          <article>
            <span className="muted">Billing state</span>
            <h3>{sub.payments_enabled ? 'Enabled' : 'Disabled'}</h3>
            <p className="muted">Proposed plan quota: {sub.proposed_domain_quota} domains</p>
          </article>
        </div>
      )}

      {catalog && (
        <>
          <h4>Available &amp; proposed plans</h4>
          <div className="cards">
            {catalog.plans.map((plan) => {
              const isCurrent = sub?.plan_code === plan.code;
              const action = plan.code === 'free' ? 'downgrade' : 'upgrade';
              return (
                <article key={plan.code} className="billing-card">
                  <div className="accountbar">
                    <h3>{plan.name}</h3>
                    <span className="badge">{isCurrent ? 'Current' : plan.purchasable ? 'Available' : 'Preview'}</span>
                  </div>
                  <h2>
                    {formatPrice(plan.monthly_price_cents, plan.currency)}
                    <small> / month</small>
                  </h2>
                  <p>Proposed limit: {plan.proposed_domain_quota} {plan.proposed_domain_quota === 1 ? 'domain' : 'domains'}</p>
                  <ul>
                    {plan.features.map((f) => (
                      <li key={f}>{f}</li>
                    ))}
                  </ul>
                  <button
                    type="button"
                    disabled={busyPlan !== '' || isCurrent}
                    onClick={() => void requestPlan(plan.code, action)}
                  >
                    {isCurrent
                      ? 'Current plan'
                      : busyPlan === plan.code
                        ? 'Checking…'
                        : plan.purchasable
                          ? action === 'upgrade'
                            ? `Upgrade to ${plan.name}`
                            : `Switch to ${plan.name}`
                          : `${action === 'upgrade' ? 'Upgrade' : 'Switch'} (billing disabled)`}
                  </button>
                </article>
              );
            })}
          </div>
        </>
      )}

      {actionMessage && (
        <p role="status" className="feedback">
          {actionMessage}
        </p>
      )}

      <h4>Billing history</h4>
      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Plan</th>
              <th>Description</th>
              <th>Amount</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {history.length === 0 ? (
              <tr>
                <td colSpan={5}>No billing records. Paid billing is disabled in this preview.</td>
              </tr>
            ) : (
              history.map((item) => (
                <tr key={item.id}>
                  <td>{new Date(item.created_at).toLocaleString()}</td>
                  <td>{item.plan_code}</td>
                  <td>{item.description}</td>
                  <td>{formatPrice(item.amount_cents, item.currency)}</td>
                  <td>{item.status}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
