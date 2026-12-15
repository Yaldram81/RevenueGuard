"""Generate separate source ledgers and labels. All amounts are integer paisa (100 = PKR 1)."""
import numpy as np
import pandas as pd

REGIONS = ['Islamabad','Rawalpindi','Lahore','Karachi','Peshawar','Multan','Quetta']
CHANNELS = ['App','Retail','USSD','Web']
PRODUCTS = ['Voice','Data','Bundle','SMS']
START = pd.Timestamp('2026-09-01')
AS_OF = pd.Timestamp('2026-12-15')  # all ledger postings are strictly earlier than this cutoff


def generate(n=100_000, seed=42):
    rng = np.random.default_rng(seed)
    # A known effective-dated rate card, independent of recorded billed amount.
    tariffs = pd.DataFrame([(f'{p}-{j+1}',p,str(d.date()),int(rate),int(comm))
          for p,r,c in zip(PRODUCTS,[250,110,35000,120],[400,500,700,300])
          for j,(d,rate,comm) in enumerate([(START,r,c),(pd.Timestamp('2026-10-20'),round(r*1.06),c)])],
          columns=['tariff_id','product','effective_date','unit_price_paisa','commission_bps'])
    cust_n, partner_n = max(100, n//7), 150
    cust_home = rng.choice(REGIONS,cust_n,p=[.12,.13,.22,.25,.12,.10,.06])
    customers = pd.DataFrame({'customer_id':np.arange(1,cust_n+1),'home_region':cust_home,
                              'activation_date':(START-pd.to_timedelta(rng.integers(5,1200,cust_n),unit='D')).strftime('%Y-%m-%d')})
    partners = pd.DataFrame({'partner_id':np.arange(1,partner_n+1),'region':rng.choice(REGIONS,partner_n)})
    days = rng.integers(0,(AS_OF-START).days,n)
    hour_weights=np.array([1,1,1,1,1,2,2,3,4,5,6,6,6,6,6,6,6,6,7,7,7,6,4,3]); hours = rng.choice(24,n,p=hour_weights/hour_weights.sum())
    # Sort before assigning identifiers so cumulative features can be causal.
    dates = START + pd.to_timedelta(days,unit='D') + pd.to_timedelta(hours,unit='h')+pd.to_timedelta(rng.integers(0,3600,n),unit='s')
    order = np.argsort(dates); dates=dates[order]; hours=hours[order]
    customer_id=rng.integers(1,cust_n+1,n)
    product=rng.choice(PRODUCTS,n,p=[.27,.36,.29,.08]); channel=rng.choice(CHANNELS,n,p=[.44,.32,.18,.06])
    units=np.select([product=='Voice',product=='Data',product=='Bundle',product=='SMS'],[rng.integers(1,181,n),rng.integers(1,1000,n),np.ones(n,int),rng.integers(1,51,n)]).astype(int)
    region=cust_home[customer_id-1].copy(); traveling=rng.random(n)<.09; region[traveling]=rng.choice(REGIONS,traveling.sum())
    partner_id=rng.integers(1,partner_n+1,n)
    failed_attempts=rng.poisson(.22,n); device_changed=(rng.random(n)<.055).astype(int)
    # Fraud ground truth is a hidden simulator scenario, not the detector's decision.
    # Overlap with legitimate behavior is intentional. Not every fraud is anomalous.
    fraud=rng.random(n)<.018
    patterns=np.full(n,'none',dtype=object)
    patterns[fraud]=rng.choice(['account_takeover','partner_abuse','subtle_abuse'],fraud.sum(),p=[.40,.36,.24])
    a=patterns=='account_takeover'; b=patterns=='partner_abuse'; c=patterns=='subtle_abuse'
    failed_attempts[a]+=rng.poisson(1.9,a.sum()); device_changed[a]=np.maximum(device_changed[a],(rng.random(a.sum())<.51).astype(int)); region[a]=rng.choice(REGIONS,a.sum())
    units[b]=np.maximum(1,np.round(units[b]*rng.uniform(1.2,3.6,b.sum())).astype(int)); failed_attempts[b]+=rng.poisson(.55,b.sum())
    failed_attempts[c]+=rng.poisson(.20,c.sum())
    # Limit amount multipliers to plausible units; bundle is per bundle purchase.
    units=np.clip(units,1,5000)
    revised=dates>=pd.Timestamp('2026-10-20')
    tariff_id=np.array([f'{p}-{2 if rev else 1}' for p,rev in zip(product,revised)])
    rates=pd.Series(tariffs.unit_price_paisa.values,index=tariffs.tariff_id).loc[tariff_id].to_numpy()
    bps=pd.Series(tariffs.commission_bps.values,index=tariffs.tariff_id).loc[tariff_id].to_numpy()
    expected=units*rates
    commission=(expected*bps+5000)//10000
    event_id=np.arange(1,n+1)
    events=pd.DataFrame(dict(event_id=event_id,event_ts=dates.strftime('%Y-%m-%d %H:%M:%S'),customer_id=customer_id,product=product,channel=channel,region=region,partner_id=partner_id,units=units,failed_attempts=failed_attempts,device_changed=device_changed))
    # Independent control anomalies; disjoint billing anomalies but other families can overlap.
    bill_issue=rng.choice(['none','missing_bill','underbill','overbill','duplicate_bill'],n,p=[.968,.008,.012,.006,.006]); amount=expected.copy()
    mask=bill_issue=='underbill'; amount[mask]=(expected[mask]*rng.integers(40,89,mask.sum()))//100
    mask=bill_issue=='overbill'; amount[mask]=(expected[mask]*rng.integers(110,170,mask.sum())+99)//100
    # Billing SLA 24h, invoice on event day in normal cases. Ledger snapshot has recent unbilled events in grace.
    bill_days=dates.normalize(); is_missing=bill_issue=='missing_bill'; invoice_due=bill_days+pd.Timedelta(days=7)
    invoices=pd.DataFrame(dict(invoice_id=event_id,event_id=event_id,invoice_date=bill_days.strftime('%Y-%m-%d'),due_date=invoice_due.strftime('%Y-%m-%d'),amount_paisa=amount))[~is_missing].copy()
    duplicate=invoices[invoices.event_id.isin(event_id[bill_issue=='duplicate_bill'])].copy(); duplicate['invoice_id']=n+duplicate.event_id
    invoices=pd.concat([invoices,duplicate],ignore_index=True).sort_values('invoice_id')
    # Payments only posted by cutoff, each original invoice can have a partial or delayed payment.
    pay_issue=rng.choice(['none','partial_payment','missing_payment'],n,p=[.962,.023,.015]); pay_days=bill_days+pd.to_timedelta(rng.integers(0,7,n),unit='D'); pay_amt=amount.copy()
    mask=pay_issue=='partial_payment'; pay_amt[mask]=(amount[mask]*rng.integers(35,85,mask.sum()))//100
    present=(~is_missing)&(pay_issue!='missing_payment')&(pay_days<AS_OF)
    payments=pd.DataFrame(dict(payment_id=event_id,invoice_id=event_id,payment_date=pay_days.strftime('%Y-%m-%d'),amount_paisa=pay_amt))[present].copy()
    # Only retail events create commission obligations; payment can be duplicate or wrong amount.
    retail=channel=='Retail'; comm_issue=np.full(n,'none',dtype=object); comm_issue[retail]=rng.choice(['none','commission_overpay','duplicate_commission'],retail.sum(),p=[.969,.019,.012]); comm_paid=commission.copy(); mask=comm_issue=='commission_overpay'; comm_paid[mask]=(commission[mask]*rng.integers(120,210,mask.sum())+99)//100
    commissions=pd.DataFrame(dict(commission_id=event_id,event_id=event_id,partner_id=partner_id,posting_date=bill_days.strftime('%Y-%m-%d'),amount_paisa=comm_paid))[retail].copy(); extra=commissions[commissions.event_id.isin(event_id[comm_issue=='duplicate_commission'])].copy(); extra['commission_id']=n+extra.event_id; commissions=pd.concat([commissions,extra],ignore_index=True)
    # Settlement is a distinct partner-remittance control, derived from independently approved receivables.
    # It can overlap with billed revenue; do not add to leakage or overdue receivables.
    settle_eligible=(channel=='Retail')&(bill_days+pd.Timedelta(days=3)<AS_OF)
    settle_issue=np.full(n,'none',dtype=object); settle_issue[settle_eligible]=rng.choice(['none','settlement_shortfall'],settle_eligible.sum(),p=[.978,.022]); settlement_expected=expected.copy(); settled=settlement_expected.copy(); mask=settle_issue=='settlement_shortfall'; settled[mask]=(settled[mask]*rng.integers(30,90,mask.sum()))//100
    settlements=pd.DataFrame(dict(settlement_id=event_id,event_id=event_id,partner_id=partner_id,settlement_date=(bill_days+pd.Timedelta(days=3)).strftime('%Y-%m-%d'),expected_paisa=settlement_expected,received_paisa=settled))[settle_eligible].copy()
    labels=pd.DataFrame(dict(event_id=event_id,billing_scenario=bill_issue,payment_scenario=pay_issue,commission_scenario=comm_issue,settlement_scenario=settle_issue,fraud_label=fraud.astype(int),fraud_scenario=patterns))
    return dict(tariffs=tariffs,customers=customers,partners=partners,events=events,invoices=invoices,payments=payments,commissions=commissions,settlements=settlements),labels
