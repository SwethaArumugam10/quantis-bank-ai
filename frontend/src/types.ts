export type Role = "trader" | "ops" | "approver" | "admin";
export interface User { id: string; username: string; full_name: string; role: Role; is_active: boolean }
export interface Trade {
  id: string; trade_ref: string; trade_type: string; counterparty: string; currency: string;
  notional: string; price: string; trade_date: string; settlement_date: string;
  status: string; created_by: string; created_at: string; updated_at: string;
}
export interface Payment {
  payment_ref: string; currency: string; amount: string; beneficiary: string;
  beneficiary_account: string; value_date: string; status: string; reject_reason: string | null;
}
export interface Settlement {
  expected_date: string; status: string; confirmed_at: string | null; failure_reason: string | null;
}
export interface AuditEvent {
  id: number; occurred_at: string; correlation_id: string; actor: string; action: string;
  from_status: string | null; to_status: string | null; details: Record<string, unknown> | null;
}
export interface WorkflowResult {
  trade_id: string; outcome: string | null; trade_status: string | null; exception_id: string | null;
  events: string[]; issues: { name: string; status: string; detail: string }[]; explanation: string | null;
}


export interface Approval {
  id: string; trade_id: string; requested_by: string; status: string;
  decided_by: string | null; decision_comment: string | null;
  requested_at: string; decided_at: string | null;
}
export interface ExceptionTicket {
  id: string; trade_id: string; stage: string; category: string; severity: string;
  detail: string; suggested_action: string; explanation: string | null; status: string;
  created_at: string; resolved_at: string | null; resolved_by: string | null;
  resolution_action: string | null; resolution_note: string | null;
}
export interface DocumentRow {
  id: string; doc_id: string; title: string; doc_type: string; filename: string;
  chunk_count: number; uploaded_by: string; updated_at: string;
}
export interface Citation { n: number; doc_id: string; title: string; chunk_index: number; score: number; snippet: string }
export interface AskResponse { answer: string; grounded: boolean; citations: Citation[] }