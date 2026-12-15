export type Role = "Viewer" | "Analyst" | "Manager" | "Admin";

export interface AuthUser {
  user_id: string;
  username: string;
  role: Role;
  csrf_token: string;
}

export interface FamilyExposure {
  family: string;
  count: number;
  exposure_paisa: number;
}

export interface ControlSummary {
  control_id: string;
  control_name: string;
  family: string;
  count: number;
  exposure_paisa: number;
}

export interface DailyPoint {
  date: string;
  events: number;
  expected_paisa: number;
  primary_billed_paisa: number;
}

export interface RegionLeakage {
  region: string;
  count: number;
  exposure_paisa: number;
}

export interface OverviewResponse {
  snapshot_cutoff: string;
  synthetic: boolean;
  currency: string;
  rated_events: number;
  expected_paisa: number;
  primary_billed_paisa: number;
  exception_count: number;
  leakage_paisa: number;
  leakage_rate: number;
  families: FamilyExposure[];
  controls: ControlSummary[];
  daily: DailyPoint[];
  leakage_by_region: RegionLeakage[];
}

export interface FraudMetricRow {
  n: number;
  positives: number;
  alerts: number;
  precision: number;
  recall: number;
  f1: number;
  false_positive_rate: number;
  average_precision: number;
  roc_auc: number;
  tp: number;
  fp: number;
  tn: number;
  fn: number;
  threshold?: number;
}

export interface FraudSummaryResponse {
  note: string;
  split: {
    train: number;
    validation: number;
    test: number;
    train_end_exclusive: string;
    validation_end_exclusive: string;
    target_alert_rate: number;
    test_prevalence: number;
    operational_model: string;
    equal_budget_alerts: number;
  };
  fixed_threshold: Record<string, FraudMetricRow>;
  equal_budget: Record<string, FraudMetricRow>;
}

export interface ControlCatalogEntry {
  control_id: string;
  version: string;
  name: string;
  owner: string;
  financial_family: string;
  description: string;
  severity: string;
  control_type: string;
  status: string;
  false_positive_conditions: string;
  assumptions: string;
}

export interface CaseItem {
  case_id: string;
  event_id: number;
  control_id: string;
  category: string;
  title: string;
  exposure_paisa: number | null;
  severity: string;
  status: string;
  assignee: string;
  region: string;
  product: string;
  event_ts: string;
  version: number;
}

export interface CasesResponse {
  snapshot_cutoff: string;
  total: number;
  items: CaseItem[];
}

export interface PostingProposal {
  id: string;
  event_id: number;
  kind: "invoice" | "commission";
  amount_paisa: number;
  maker: string;
  checker: string | null;
  reason: string;
  status: "Pending" | "Blocked" | "Approved" | "Rejected";
  created_at: string;
  decided_at: string | null;
  decision_note: string | null;
}

export interface EtlStatusResponse {
  status: string;
  initialized: boolean;
  watermark?: {
    pipeline_name: string;
    last_batch_id: string;
    watermark_cutoff: string;
    updated_at: string;
  } | null;
  runs: Array<{
    batch_id: string;
    cutoff: string;
    status: string;
    reconciliation_status: string;
    rows_loaded: number;
    rows_quarantined: number;
    events_total: number;
    exceptions_total: number;
    leakage_paisa: number;
    processing_duration_ms: number;
  }>;
  quarantine_summary?: Array<{ table_name: string; reason_code: string; count: number }>;
}

export interface UserRecord {
  user_id: string;
  username: string;
  role: Role;
  is_active: number;
  created_at: string;
}
