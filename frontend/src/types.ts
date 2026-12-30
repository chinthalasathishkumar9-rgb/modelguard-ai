export interface Finding {
  id: string; title: string; severity: string; category: string;
  status: string; evidence: string; remediation: string; file?: string | null;
}
export interface Risk {
  score: number; grade: string; verdict: string; confirmed: number;
  suspicious: number; not_completed: string[];
  by_severity: Record<string, number>; by_category: Record<string, number>;
  explanation: string[];
}
export interface EngineResult {
  verdict: string; caveat: string;
  clean_accuracy?: number; exposure_rate?: number;
  triggers?: { trigger: string; attack_success_rate: number;
               label_flip_rate: number; mean_l1_divergence: number; flagged: boolean }[];
}
export interface Report {
  schema: string; generated_at: string;
  model: { name: string; package_hash: string; total_size: number; file_count: number };
  findings: Finding[]; risk: Risk;
  engines: { backdoor: EngineResult | null; leakage: EngineResult | null };
  tests_run: string[]; tests_not_completed: string[]; caveats: string[];
  package: { files: { path: string; size: number; detected_type: string; sha256: string }[] };
}
export interface Scan {
  id: string; created_at: string; model_name: string; source: string;
  status: string; verdict: string | null; risk_score: number | null;
  error: string | null; report?: Report | null;
}
export interface Comparison {
  summary: string; risk_delta: number; identical_package: boolean;
  files: { added: string[]; removed: string[]; changed: string[]; unchanged_count: number };
  findings: { new: string[]; resolved: string[] };
  dependencies: { added: string[]; removed: string[] };
}
