# Stay Sync Manage — Build 6034
Version: 1.0.11+6034. Base: complete Build 6033 source.

## Billing
Monthly billing counts each active owner account and each eligible active billable resident at ₹29 per person; property count, bed capacity, excluded residents, inactive users and platform admins do not increase the charge. The authoritative backend quote provides owner and resident counts, individual rates, separate charges, gross subtotal, applicable authorized discount, taxable subtotal, 18% GST and amount payable. The same breakdown is used for both estimates and new issued subscription invoices.

Example (no discount):
| Item | Amount |
|---|---:|
| 1 owner × ₹29 | ₹29.00 |
| 10 residents × ₹29 | ₹290.00 |
| Subtotal | ₹319.00 |
| GST (18%) | ₹57.42 |
| Total | ₹376.42 |

Quarterly and annual terms multiply the two charges by three and twelve months respectively. Discounts, when authorized, apply before tax. GST is rounded once on the combined taxable amount in integer paise; intra-state component rounding reconciles to that total. Existing free-trial eligibility, entitlement, payment review and supplier/customer billing-profile requirements remain in place.

## Interfaces and history
- Owner web and Android subscription displays: separate line items, GST, total and checkout confirmation from server quote; monthly estimate when covered or suspended.
- Platform admin: projected owner and resident charges including GST, owner details, subscription payment history.
- Newly issued subscription invoices: immutable line-item snapshot, PDF and CSV export. Legacy invoices retain their actual original amounts; missing historical split values are not reconstructed.
- Stay Sync AI knowledge reflects the confirmed owner/resident billing example. Build 6033 complaint details and Gemini-compatible conversational retrieval are retained. No AI service or key changes.
- iOS retains the existing status-only subscription experience; no external payment checkout added.

No DB schema migration is required for these additional quote and snapshot keys. A rolling deployment should upgrade backend before clients. Do not overwrite production environment files or payment/AI secrets. The archive includes every Build 6033 source file, plus new release documentation and regression tests. See QA_6034.md before deployment.
