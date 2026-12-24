# Connections dashboard: short design

Approved by the owner on 24 December 2026. It gives the portal the tables the monthly trade review
shows: connections and subscriptions per product, and connections per month for B2B and B2C.

## Definitions
- **Connection:** a unique AX Job Number. **Subscription:** one agreement line.
- Every line of the file counts, charged or not, ended or not (owner's choice). A connection is
  therefore disconnected only when its Job Number leaves the file.
- **B2C:** products WITH U MOTO and WITH U CAR. **B2B:** every other product.
- **3DT:** devices on the 3DT invoice, by the unit listing's Product Info, as on Products.
- **New:** in this month's file, not in the month before's. **Disconnected:** the reverse.
- **Churn %:** disconnected / closing for a month; for the year, disconnected / the first opening.

## What is built
- Three widgets: `connections_by_product`, `connections_b2b`, `connections_b2c`; no settings.
- A fifth ready-made dashboard, "Connections", for every role. The default is unchanged.
- The monthly tables run from January to the month on screen. The month on screen uses its run's
  files; another month its published run's, else its confirmed files. So an earlier month needs only
  its agreements file. A month without a file shows dashes, never zeros.

## Left out
Euro figures (ADR 0001), ACS, Public Projects and disconnection reasons: they are in no imported file.

## Approaches
1. Count from the stored agreement lines when the dashboard opens (chosen): nothing new to store, and
   files loaded later for earlier months count at once.
2. Store the counts when a month is published: faster, but January to October would each need all
   three files and a published run.
3. Type the figures in by hand: no files needed, but the numbers could not be checked.
