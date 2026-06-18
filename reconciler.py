"""
Tabby Settlement Reconciler
===========================
Diff a merchant's internal order ledger against Tabby's settlement report and
surface every way money can silently go missing.

Zero dependencies — pure Python stdlib. Run:  python reconciler.py

A BNPL flow has more failure modes than a normal card charge: the customer pays
Tabby in instalments, Tabby pays the merchant up front minus a fee, and refunds
/ chargebacks claw money back later. Each hop is a place where the payout the
merchant *expects* and the payout Tabby *sends* can drift apart. This tool finds
that drift.

Exception types detected
------------------------
  MISSING_SETTLEMENT  Order captured but never settled  -> merchant is owed money
  AMOUNT_MISMATCH     Net payout != expected after fee  -> wrong amount paid
  FEE_DISCREPANCY     Fee charged != contracted rate    -> overcharged on fees
  DUPLICATE_SETTLEMENT Same order settled twice          -> reconciliation noise
  ORPHAN_SETTLEMENT   Settlement with no matching order  -> data integrity issue
  UNEXPECTED_REFUND   Refund with no order on file       -> possible leakage
"""

from __future__ import annotations
from dataclasses import dataclass, field
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

# Contracted Tabby merchant fee. In a real integration this comes from the
# merchant agreement; mismatches against it are exactly what we want to catch.
CONTRACTED_FEE_RATE = Decimal("0.06")   # 6%
# Tolerance for rounding noise (in the smallest currency unit, e.g. fils).
TOLERANCE = Decimal("0.01")


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class Order:
    order_id: str
    amount: Decimal          # gross order value charged to customer
    currency: str
    captured: bool           # did the merchant actually capture / fulfil it?


@dataclass
class Settlement:
    order_id: str
    gross: Decimal           # order value Tabby is settling against
    fee: Decimal             # fee Tabby deducted
    net: Decimal             # what actually hit the merchant account
    currency: str
    kind: str = "payment"    # "payment" | "refund" | "chargeback"


@dataclass
class Exception_:
    order_id: str
    type: str
    detail: str
    at_risk: Decimal         # money exposure of this exception (AED)


@dataclass
class Report:
    exceptions: list = field(default_factory=list)
    matched: int = 0
    total_settled_net: Decimal = Decimal("0.00")

    @property
    def total_at_risk(self) -> Decimal:
        return money(sum((e.at_risk for e in self.exceptions), Decimal("0")))

    def by_type(self):
        buckets = defaultdict(list)
        for e in self.exceptions:
            buckets[e.type].append(e)
        return buckets


def reconcile(orders, settlements, fee_rate=CONTRACTED_FEE_RATE) -> Report:
    report = Report()
    orders_by_id = {o.order_id: o for o in orders}

    payments = [s for s in settlements if s.kind == "payment"]
    refunds = [s for s in settlements if s.kind in ("refund", "chargeback")]

    seen = defaultdict(int)
    for s in payments:
        seen[s.order_id] += 1
        report.total_settled_net += s.net
        order = orders_by_id.get(s.order_id)

        # 1. Settlement with no order on file.
        if order is None:
            report.exceptions.append(Exception_(
                s.order_id, "ORPHAN_SETTLEMENT",
                f"Settlement of {s.net} {s.currency} has no matching order",
                at_risk=s.net))
            continue

        # 2. Same order settled more than once.
        if seen[s.order_id] > 1:
            report.exceptions.append(Exception_(
                s.order_id, "DUPLICATE_SETTLEMENT",
                f"Order settled {seen[s.order_id]} times",
                at_risk=s.net))
            continue

        report.matched += 1

        # 3. Fee charged differs from the contracted rate.
        expected_fee = money(order.amount * fee_rate)
        if abs(s.fee - expected_fee) > TOLERANCE:
            report.exceptions.append(Exception_(
                s.order_id, "FEE_DISCREPANCY",
                f"Fee {s.fee} vs contracted {expected_fee} "
                f"({fee_rate*100:.1f}% of {order.amount})",
                at_risk=money(abs(s.fee - expected_fee))))

        # 4. Net payout differs from gross minus fee.
        expected_net = money(order.amount - s.fee)
        if abs(s.net - expected_net) > TOLERANCE:
            report.exceptions.append(Exception_(
                s.order_id, "AMOUNT_MISMATCH",
                f"Net {s.net} vs expected {expected_net} (gross {order.amount} - fee {s.fee})",
                at_risk=money(abs(s.net - expected_net))))

    # 5. Captured orders that were never settled — merchant is owed this money.
    settled_ids = {s.order_id for s in payments}
    for o in orders:
        if o.captured and o.order_id not in settled_ids:
            report.exceptions.append(Exception_(
                o.order_id, "MISSING_SETTLEMENT",
                f"Captured order of {o.amount} {o.currency} never settled",
                at_risk=money(o.amount * (1 - fee_rate))))

    # 6. Refunds / chargebacks against orders we don't recognise.
    for r in refunds:
        if r.order_id not in orders_by_id:
            report.exceptions.append(Exception_(
                r.order_id, "UNEXPECTED_REFUND",
                f"{r.kind.title()} of {r.gross} {r.currency} for unknown order",
                at_risk=r.gross))

    return report


def print_report(report: Report):
    line = "=" * 64
    print(line)
    print("  TABBY SETTLEMENT RECONCILIATION")
    print(line)
    print(f"  Orders matched cleanly : {report.matched}")
    print(f"  Total net settled      : AED {money(report.total_settled_net)}")
    print(f"  Exceptions found       : {len(report.exceptions)}")
    print(f"  Money at risk          : AED {report.total_at_risk}")
    print(line)
    if not report.exceptions:
        print("  No discrepancies. Books are clean.")
        return
    for etype, items in sorted(report.by_type().items()):
        risk = money(sum((e.at_risk for e in items), Decimal("0")))
        print(f"\n  [{etype}]  x{len(items)}   AED {risk} at risk")
        for e in items:
            print(f"    - {e.order_id}: {e.detail}")
    print("\n" + line)


if __name__ == "__main__":
    from sample_data import ORDERS, SETTLEMENTS
    print_report(reconcile(ORDERS, SETTLEMENTS))
