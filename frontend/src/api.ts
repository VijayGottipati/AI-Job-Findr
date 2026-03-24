const API_BASE = import.meta.env.VITE_API_BASE ?? "";

async function parseJson<T>(r: Response): Promise<T> {
  const text = await r.text();
  if (!r.ok) {
    let detail = text;
    try {
      const j = JSON.parse(text) as { detail?: string | string[] | unknown };
      const d = j?.detail;
      if (typeof d === "string") detail = d;
      else if (Array.isArray(d)) detail = d.map((x) => (typeof x === "object" && x && "msg" in x ? String((x as { msg: string }).msg) : String(x))).join("; ");
    } catch {
      /* ignore */
    }
    throw new Error(detail || `HTTP ${r.status}`);
  }
  return text ? (JSON.parse(text) as T) : ({} as T);
}

export type UserProfile = {
  full_name?: string | null;
  email?: string | null;
  skills: string[];
  summary: string;
  years_experience?: number | null;
  seniority?: string | null;
  education: string[];
};

export type ResumeUploadResponse = {
  session_id: string;
  profile: UserProfile;
  message: string;
};

export type SessionStatusResponse = {
  session_id: string;
  phase: "idle" | "running" | "completed" | "failed";
  step: string;
  last_error: string | null;
  user_profile: Record<string, unknown> | null;
  job_search_results: Record<string, unknown>[] | null;
  research_data: Record<string, unknown>[] | null;
  application_drafts: Record<string, unknown>[] | null;
};

export async function uploadResume(
  resumeText: string,
  sessionId: string | null,
): Promise<ResumeUploadResponse> {
  const r = await fetch(`${API_BASE}/upload-resume`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resume_text: resumeText, session_id: sessionId }),
  });
  return parseJson<ResumeUploadResponse>(r);
}

/** Multipart PDF upload; server extracts text with pypdf then runs ProfileAgent. */
export async function uploadResumePdf(file: File, sessionId: string | null): Promise<ResumeUploadResponse> {
  const fd = new FormData();
  fd.append("file", file);
  if (sessionId) fd.append("session_id", sessionId);
  const r = await fetch(`${API_BASE}/upload-resume-pdf`, {
    method: "POST",
    body: fd,
  });
  return parseJson<ResumeUploadResponse>(r);
}

export async function findJobs(
  sessionId: string,
  searchQuery: string,
  maxJobs: number,
): Promise<{ session_id: string; status: string; message: string }> {
  const r = await fetch(`${API_BASE}/find-jobs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      session_id: sessionId,
      search_query: searchQuery,
      max_jobs: maxJobs,
    }),
  });
  return parseJson(r);
}

export async function getStatus(sessionId: string): Promise<SessionStatusResponse> {
  const q = new URLSearchParams({ session_id: sessionId });
  const r = await fetch(`${API_BASE}/status?${q.toString()}`);
  return parseJson<SessionStatusResponse>(r);
}

export async function healthCheck(): Promise<boolean> {
  try {
    const r = await fetch(`${API_BASE}/health`);
    return r.ok;
  } catch {
    return false;
  }
}
