"""Versioned extended v2 simulator with separate contract/adjustment ledgers and RA09-RA16 truth."""
from __future__ import annotations

import pandas as pd

from revenueguard.generate import AS_OF, generate


def generate_extended_fixture(n: int = 2000, seed: int = 101) -> tuple[dict[str, pd.DataFrame], dict[str, set[int]]]:
    """Generate an independent v2 synthetic fixture with explicit positive/negative cases for RA09-RA16."""
    tables, _ = generate(n=n, seed=seed)

    # 1. Separate partner contracts table (default 10000 bps = 100% of expected_paisa)
    partners = tables["partners"]
    partner_contracts = pd.DataFrame(
        {
            "contract_id": [f"PC-{pid}" for pid in partners["partner_id"]],
            "partner_id": partners["partner_id"].astype(int),
            "settlement_rate_bps": 10000,
            "effective_from": "2026-09-01",
            "effective_to": "2026-12-31",
        }
    )

    events = tables["events"].copy()
    invoices = tables["invoices"].copy()
    payments = tables["payments"].copy()
    commissions = tables["commissions"].copy()
    settlements = tables["settlements"].copy()
    tariffs = tables["tariffs"].copy()

    truth: dict[str, set[int]] = {f"RA{i:02d}": set() for i in range(9, 17)}

    # Inject RA16: >25% tariff jump on SMS-2 (from 120 to 200 paisa)
    tariffs.loc[tariffs["tariff_id"] == "SMS-2", "unit_price_paisa"] = 200
    # Seq ID in tariffs ordered by (product, effective_date) where SMS-2 is row 6
    sms2_seq = int(
        tariffs.sort_values(["product", "effective_date"])
        .reset_index(drop=True)
        .index[tariffs.sort_values(["product", "effective_date"])["tariff_id"] == "SMS-2"][0]
        + 1
    )
    truth["RA16"].add(sms2_seq)

    # Inject RA09: missing tariff for event_id = n + 1 (product='Roaming')
    next_eid = int(events["event_id"].max()) + 1
    missing_tariff_event = {
        "event_id": next_eid,
        "event_ts": "2026-10-05 12:00:00",
        "customer_id": int(events.iloc[0]["customer_id"]),
        "product": "Roaming",
        "channel": "App",
        "region": "Lahore",
        "partner_id": int(partners.iloc[0]["partner_id"]),
        "units": 5,
        "failed_attempts": 0,
        "device_changed": 0,
    }
    events = pd.concat([events, pd.DataFrame([missing_tariff_event])], ignore_index=True)
    truth["RA09"].add(next_eid)

    # Inject RA10: duplicate payment on a clean paid invoice
    clean_pay = payments.iloc[0].copy()
    dup_pay_id = int(payments["payment_id"].max()) + 1
    dup_pay = clean_pay.copy()
    dup_pay["payment_id"] = dup_pay_id
    payments = pd.concat([payments, pd.DataFrame([dup_pay])], ignore_index=True)
    dup_pay_eid = int(invoices.loc[invoices["invoice_id"] == clean_pay["invoice_id"], "event_id"].iloc[0])
    truth["RA10"].add(dup_pay_eid)

    # Inject RA11: commission on a non-Retail event
    non_retail_eid = int(events.loc[events["channel"] != "Retail", "event_id"].iloc[0])
    next_cid = int(commissions["commission_id"].max()) + 1
    commissions = pd.concat(
        [
            commissions,
            pd.DataFrame(
                [
                    {
                        "commission_id": next_cid,
                        "event_id": non_retail_eid,
                        "partner_id": int(partners.iloc[0]["partner_id"]),
                        "posting_date": "2026-10-02",
                        "amount_paisa": 500,
                    }
                ]
            ),
        ],
        ignore_index=True,
    )
    truth["RA11"].add(non_retail_eid)

    # Inject RA12: underpaid retail commission (halve an existing clean retail commission)
    retail_comm_eids = set(events.loc[events["channel"] == "Retail", "event_id"])
    target_ra12 = int(commissions.loc[commissions["event_id"].isin(retail_comm_eids), "event_id"].iloc[0])
    # Ensure it only has 1 commission row and reduce amount by half
    commissions = commissions[~((commissions["event_id"] == target_ra12) & (commissions["commission_id"] != commissions.loc[commissions["event_id"] == target_ra12, "commission_id"].min()))]
    commissions.loc[commissions["event_id"] == target_ra12, "amount_paisa"] = (
        commissions.loc[commissions["event_id"] == target_ra12, "amount_paisa"] // 2
    )
    truth["RA12"].add(target_ra12)

    # Inject RA13: missing mature retail settlement (delete 1 settlement row)
    target_ra13 = int(settlements.iloc[0]["event_id"])
    settlements = settlements[settlements["event_id"] != target_ra13].copy()
    truth["RA13"].add(target_ra13)

    # Inject RA14: settlement contract mismatch (set expected_paisa != contract amount on 1 row)
    target_ra14 = int(settlements.iloc[0]["event_id"])
    settlements.loc[settlements["event_id"] == target_ra14, "expected_paisa"] += 2500
    truth["RA14"].add(target_ra14)

    # Inject RA15: adjustments (1 approved small credit = negative case, 1 unapproved reversal = positive case)
    approved_eid = int(invoices.iloc[0]["event_id"])
    unapproved_eid = int(invoices.iloc[1]["event_id"])
    adjustments = pd.DataFrame(
        [
            {
                "adjustment_id": 1,
                "event_id": approved_eid,
                "kind": "credit",
                "amount_paisa": 10,
                "posted_at": "2026-10-10 10:00:00",
                "approved_by": "manager_1",
            },
            {
                "adjustment_id": 2,
                "event_id": unapproved_eid,
                "kind": "reversal",
                "amount_paisa": 1500,
                "posted_at": "2026-10-11 10:00:00",
                "approved_by": None,
            },
        ]
    )
    truth["RA15"].add(unapproved_eid)

    out_tables = {
        "tariffs": tariffs,
        "customers": tables["customers"],
        "partners": partners,
        "partner_contracts": partner_contracts,
        "events": events,
        "invoices": invoices,
        "payments": payments,
        "commissions": commissions,
        "settlements": settlements,
        "adjustments": adjustments,
    }
    return out_tables, truth
