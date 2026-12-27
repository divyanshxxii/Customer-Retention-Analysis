# Business problem statement

## Situation
A UK online retailer of gifts and homewares sells to consumers and many small shops (wholesalers). Getting new customers is getting more expensive, and many customers buy once and never return.

## Questions from leadership
1. **Who are the most valuable customers**, and how much revenue depends on them?
2. **Which active customers are likely to stop buying in the next 90 days?**
3. **How much revenue is protected** if we win back a share of them?
4. **What should marketing do differently** for each customer segment?

## Scope
- Data: UCI Online Retail II, 1 Dec 2009 – 9 Dec 2011, 1,067,371 invoice lines
- Customer analysis: customers with a Customer ID
- Revenue: product sales minus cancellations (postage and fees excluded)

## Definitions agreed up front
| Term | Definition |
|---|---|
| Active customer | At least one order in the 365 days before a date |
| Churned | An active customer with no order in the next 90 days |
| Revenue at risk | Churn probability × the customer's average 90-day spend over the past year |
| Win-back rate | Share of contacted churners who come back (an assumption until tested) |

## Success criteria
- The churn model must beat a simple rule (days since last order) on a later, unseen period
- The forecast must beat a naive baseline
- Every number shown to leadership must trace back to a query or notebook in this repo

## Deliverables
SQL star schema and KPIs · cohort retention · RFM segments with actions · churn model with risk list · revenue forecast · Excel what-if model · Power BI dashboard · this README
