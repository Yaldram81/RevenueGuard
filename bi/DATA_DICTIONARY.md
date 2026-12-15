# RevenueGuard AI — Power BI Data Dictionary

All monetary amounts are stored as **64-bit integer paisa** (`Int64.Type`, `100 paisa = PKR 1`) and converted to PKR only in DAX measures.

## Fact Tables

| Table | Source CSV | Key Columns | Value / Measure Columns |
|---|---|---|---|
| `Transactions` | `bi/data/Transactions.csv` | `date` (`date`), `region` (`text`), `product` (`text`), `channel` (`text`) | `events` (`Int64`), `expected_paisa` (`Int64`), `primary_billed_paisa` (`Int64`) |
| `Exceptions` | `bi/data/Exceptions.csv` | `date`, `region`, `product`, `channel`, `control_id`, `family` | `count` (`Int64`), `exposure_paisa` (`Int64`) |
| `ExceptionDetail` | `bi/data/ExceptionDetail.csv` | `date`, `region`, `product`, `channel`, `control_id`, `partner_id`, `event_id` (`Int64`) | `exposure_paisa` (`Int64`), `control_name` (`text`), `family` (`text`), `event_ts` (`datetime`) |

## Dimension & Disconnected Tables

| Table | Source CSV | Key | Relationship Targets (Single Direction `1:*`) |
|---|---|---|---|
| `Date` | `bi/data/Date.csv` | `date` (`date`, mark as Date Table) | `Transactions[date]`, `Exceptions[date]`, `ExceptionDetail[date]` |
| `Region` | `bi/data/Region.csv` | `region` (`text`) | `Transactions[region]`, `Exceptions[region]`, `ExceptionDetail[region]` |
| `Product` | `bi/data/Product.csv` | `product` (`text`) | `Transactions[product]`, `Exceptions[product]`, `ExceptionDetail[product]` |
| `Channel` | `bi/data/Channel.csv` | `channel` (`text`) | `Transactions[channel]`, `Exceptions[channel]`, `ExceptionDetail[channel]` |
| `Control` | `bi/data/Control.csv` | `control_id` (`text`), `family` (`text`) | `Exceptions[control_id]`, `ExceptionDetail[control_id]` **ONLY** (never `Transactions`) |
| `Partner` | `bi/data/Partner.csv` | `partner_id` (`Int64`), `region` (`text`) | `ExceptionDetail[partner_id]` |
| `FraudSnapshot` | `bi/data/FraudSnapshot.csv` | `model` (`text`) | **Disconnected** (chronological holdout evaluation only) |
