# Tabby Settlement Reconciler

A small, zero-dependency tool that diffs a merchant's internal order ledger
against Tabby's settlement report and surfaces every way money can silently go
missing in a BNPL payout flow.

> **Why I built this.** I'm applying for an engineering role at Tabby. Rather
> than only send a CV, I wanted to show how I think about the domain. BNPL
> settlement has more failure modes than a normal card charge — the customer
> pays in instalments, Tabby fronts the merchant minus a fee, and refunds /
> chargebacks claw money back later. Every hop is a place where the expected
> payout and the actual payout can drift. This is a working prototype of a
> reconciliation engine that catches that drift. It's deliberately small and
> runs in 2 seconds; the README explains how I'd take it to production.

## Run it

```bash
python3 reconciler.py
```

No installs. Pure Python stdlib (uses `Decimal` so money math is exact — never
floats for currency).

## What it catches

| Exception | Meaning | Business impact |
|---|---|---|
| `MISSING_SETTLEMENT` | Order captured but never settled | Merchant is owed money |
| `AMOUNT_MISMATCH` | Net payout ≠ gross − fee | Wrong amount paid out |
| `FEE_DISCREPANCY` | Fee charged ≠ contracted rate | Merchant overcharged |
| `DUPLICATE_SETTLEMENT` | Same order settled twice | Reconciliation noise / overpay |
| `ORPHAN_SETTLEMENT` | Settlement with no matching order | Data integrity problem |
| `UNEXPECTED_REFUND` | Refund/chargeback for unknown order | Possible leakage |

Each exception carries an **at-risk amount**, so the output is ranked by money
exposure — an ops team sees the AED 752 missing settlement before the AED 12
rounding gap.

## Sample output

```
  Orders matched cleanly : 5
  Total net settled      : AED 2838.80
  Exceptions found       : 6
  Money at risk          : AED 1409.80

  [MISSING_SETTLEMENT]  x1   AED 752.00 at risk
    - ORD-1003: Captured order of 800.00 AED never settled
  [FEE_DISCREPANCY]  x1   AED 35.00 at risk
    - ORD-1004: Fee 95.00 vs contracted 60.00 (6.0% of 1000.00)
  ...
```

## How I'd take this to production at Tabby

This prototype is the core algorithm. The real system around it:

1. **Ingestion** — replace `sample_data.py` with connectors: merchant orders
   from the ledger DB, settlements from Tabby's reports / settlement API.
   Stream as CSV batches or via a daily reconciliation job.
2. **Fee model** — pull the contracted rate per merchant (tiered rates, promo
   periods, category-specific fees) instead of one global constant.
3. **Multi-currency** — Tabby operates across AED/SAR/KWD/etc. Add FX-aware
   comparison and flag cross-currency settlements.
4. **Refund lifecycle** — full state machine for refund → partial refund →
   chargeback, matched back to the original instalment plan.
5. **Idempotency & dedup keys** — settlement IDs, not just order IDs, to handle
   legitimate re-settlements vs. true duplicates.
6. **Alerting** — push exceptions above an at-risk threshold to Slack / an ops
   dashboard; auto-open a ticket for `MISSING_SETTLEMENT` over N days old.
7. **Audit trail** — persist every reconciliation run so disputes are provable.

## About me

Built by Monis Malik — AI/ML engineer (LLM agents, RAG, AI-safety tooling) with
prior fintech work including a payout gateway and a Stripe reconciliation tool.
GitHub: https://github.com/MONISMALIK1 · Open to roles in Dubai, visa
sponsorship welcome.
