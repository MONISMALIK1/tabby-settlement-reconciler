"""
Synthetic merchant ledger + Tabby settlement report.
Each row is crafted to trigger exactly one exception type so the demo shows
every detector firing. Swap these for real CSV/API pulls in production.
"""
from decimal import Decimal
from reconciler import Order, Settlement

D = Decimal

ORDERS = [
    # Clean orders — settled correctly, should NOT raise anything.
    Order("ORD-1001", D("500.00"), "AED", captured=True),
    Order("ORD-1002", D("250.00"), "AED", captured=True),
    # Captured but Tabby never settled it -> MISSING_SETTLEMENT.
    Order("ORD-1003", D("800.00"), "AED", captured=True),
    # Overcharged on fee -> FEE_DISCREPANCY.
    Order("ORD-1004", D("1000.00"), "AED", captured=True),
    # Underpaid net -> AMOUNT_MISMATCH.
    Order("ORD-1005", D("300.00"), "AED", captured=True),
    # Settled twice -> DUPLICATE_SETTLEMENT.
    Order("ORD-1006", D("450.00"), "AED", captured=True),
    # Not captured (cart abandoned) and not settled -> correctly ignored.
    Order("ORD-1007", D("999.00"), "AED", captured=False),
]

SETTLEMENTS = [
    # Clean: gross - 6% fee = net.
    Settlement("ORD-1001", gross=D("500.00"), fee=D("30.00"), net=D("470.00"), currency="AED"),
    Settlement("ORD-1002", gross=D("250.00"), fee=D("15.00"), net=D("235.00"), currency="AED"),
    # Fee should be 60.00 (6%) but Tabby charged 95.00.
    Settlement("ORD-1004", gross=D("1000.00"), fee=D("95.00"), net=D("905.00"), currency="AED"),
    # Fee correct (18.00) but net is 270 instead of 282 -> 12 AED short.
    Settlement("ORD-1005", gross=D("300.00"), fee=D("18.00"), net=D("270.00"), currency="AED"),
    # Duplicate payout for the same order.
    Settlement("ORD-1006", gross=D("450.00"), fee=D("27.00"), net=D("423.00"), currency="AED"),
    Settlement("ORD-1006", gross=D("450.00"), fee=D("27.00"), net=D("423.00"), currency="AED"),
    # Settlement for an order that isn't in the ledger -> ORPHAN_SETTLEMENT.
    Settlement("ORD-9999", gross=D("120.00"), fee=D("7.20"), net=D("112.80"), currency="AED"),
    # Refund for an unknown order -> UNEXPECTED_REFUND.
    Settlement("ORD-8888", gross=D("75.00"), fee=D("0.00"), net=D("-75.00"), currency="AED", kind="refund"),
]
