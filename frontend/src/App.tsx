import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent } from "react";
import {
  findJobs,
  getStatus,
  healthCheck,
  uploadResume,
  uploadResumePdf,
  type SessionStatusResponse,
  type UserProfile,
} from "./api";

type Tab = "profile" | "jobs" | "research" | "drafts";

export default function App() {
  const [apiOk, setApiOk] = useState<boolean | null>(null);
  const [resumeText, setResumeText] = useState("");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const pdfInputRef = useRef<HTMLInputElement>(null);
  const [sessionId, setSessionId] = useState<string | null>(() => localStorage.getItem("session_id"));
  const [profile, setProfile] = useState<UserProfile | null>(() => {
    const s = localStorage.getItem("user_profile");
    return s ? JSON.parse(s) : null;
  });
  const [uploading, setUploading] = useState(false);
  const [searchQuery, setSearchQuery] = useState("software engineer");
  const [maxJobs, setMaxJobs] = useState(6);
  const [finding, setFinding] = useState(false);
  const [status, setStatus] = useState<SessionStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("profile");

  useEffect(() => {
    void healthCheck().then(setApiOk);
  }, []);

  // Sync session to localStorage
  useEffect(() => {
    if (sessionId) localStorage.setItem("session_id", sessionId);
    else localStorage.removeItem("session_id");
  }, [sessionId]);

  useEffect(() => {
    if (profile) localStorage.setItem("user_profile", JSON.stringify(profile));
    else localStorage.removeItem("user_profile");
  }, [profile]);

  // If we have a sessionId on mount, fetch latest status
  useEffect(() => {
    if (sessionId && !status) {
      void getStatus(sessionId).then((s) => {
        setStatus(s);
        if (s.user_profile) setProfile(s.user_profile as unknown as UserProfile);
      }).catch(() => {
        // Session likely expired or store wiped (if before persistence fix)
        setSessionId(null);
        setProfile(null);
      });
    }
  }, [sessionId, status]);

  const canExtract = Boolean(pdfFile) || resumeText.trim().length >= 20;

  const onUpload = async () => {
    setError(null);
    setUploading(true);
    try {
      const res = pdfFile
        ? await uploadResumePdf(pdfFile, sessionId)
        : await uploadResume(resumeText, sessionId);
      setSessionId(res.session_id);
      setProfile(res.profile);
      setTab("profile");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setUploading(false);
    }
  };

  const onPickPdf = () => pdfInputRef.current?.click();

  const onPdfSelected = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (f) {
      if (!f.name.toLowerCase().endsWith(".pdf")) {
        setError("Please choose a .pdf file.");
        e.target.value = "";
        return;
      }
      setPdfFile(f);
      setError(null);
    }
    e.target.value = "";
  };

  const clearPdf = () => {
    setPdfFile(null);
    if (pdfInputRef.current) pdfInputRef.current.value = "";
  };

  const pollUntilDone = useCallback(async (sid: string) => {
    let n = 0;
    const tick = async (): Promise<void> => {
      n += 1;
      if (n > 1000) { // Increased for slow local LLMs (approx 20 mins)
        setFinding(false);
        setError("Timed out waiting for the workflow to finish.");
        return;
      }
      const s = await getStatus(sid);
      setStatus(s);
      const step = s.step || "";
      if (s.phase === "failed") {
        setFinding(false);
        setError(s.last_error ?? "Workflow failed.");
        return;
      }
      if (s.phase === "completed" && step === "completed") {
        setFinding(false);
        setTab("jobs");
        return;
      }
      const waitingForGraph =
        s.phase === "running" ||
        step === "starting" ||
        step === "matcher" ||
        step.startsWith("summarize") ||
        step === "research" ||
        step === "coach" ||
        step === "finalize";
      if (waitingForGraph) {
        window.setTimeout(() => void tick(), 1300);
        return;
      }
      if (s.phase === "completed" && step === "profile_ready") {
        window.setTimeout(() => void tick(), 400);
        return;
      }
      window.setTimeout(() => void tick(), 1100);
    };
    await tick();
  }, []);

  const onFindJobs = async () => {
    if (!sessionId) return;
    setError(null);
    setFinding(true);
    setStatus(null);
    try {
      await findJobs(sessionId, searchQuery, maxJobs);
      const s0 = await getStatus(sessionId);
      setStatus(s0);
      await pollUntilDone(sessionId);
    } catch (e) {
      setFinding(false);
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const phaseBadge = useMemo(() => {
    if (!status) return null;
    const { phase, step } = status;
    if (phase === "running" || step === "starting") {
      return (
        <span className="badge badge-running">
          <span className="spinner" aria-hidden />
          Running · {step || "…"}
        </span>
      );
    }
    if (phase === "completed" && step === "completed") {
      return <span className="badge badge-done">Done</span>;
    }
    if (phase === "failed") {
      return <span className="badge badge-fail">Failed</span>;
    }
    return (
      <span className="badge badge-done">
        {phase} · {step || "—"}
      </span>
    );
  }, [status]);

  const jobs = status?.job_search_results ?? null;
  const research = status?.research_data ?? null;
  const drafts = status?.application_drafts ?? null;
  const showResults = Boolean(sessionId && ((jobs?.length ?? 0) > 0 || (drafts?.length ?? 0) > 0));

  return (
    <div className="app-shell">
      <header className="hero">
        <h1>Career Coach &amp; Job Matcher</h1>
        <p className="hero-lede">
          Paste resume text or upload a PDF. We extract text server-side, build a structured profile with Phi-3.5,
          then run the matcher → research → coach pipeline. Rankings use local embeddings; jobs can come from
          JSearch when configured.
        </p>
        <div className="pill-row">
          <span className="pill">FastAPI backend</span>
          <span className="pill">Ollama</span>
          <span className={`pill api-dot ${apiOk ? "ok" : "bad"}`}>
            <i />
            API {apiOk === null ? "…" : apiOk ? "reachable" : "offline"}
          </span>
        </div>
      </header>

      <div className="grid grid-2">
        <section className="card">
          <h2>1 · Resume</h2>
          <input
            ref={pdfInputRef}
            type="file"
            accept=".pdf,application/pdf"
            className="visually-hidden"
            aria-hidden
            tabIndex={-1}
            onChange={onPdfSelected}
          />
          <label htmlFor="resume">Resume text (or use PDF below)</label>
          <textarea
            id="resume"
            value={resumeText}
            onChange={(e) => {
              setResumeText(e.target.value);
            }}
            placeholder="Paste plain text from your resume (20+ characters), or upload a PDF…"
            spellCheck={false}
            disabled={Boolean(pdfFile)}
          />
          <div className="file-row">
            <button type="button" className="btn btn-ghost" onClick={onPickPdf} disabled={uploading}>
              Choose PDF
            </button>
            {pdfFile ? (
              <>
                <span className="file-name" title={pdfFile.name}>
                  {pdfFile.name}
                </span>
                <button type="button" className="btn btn-ghost" onClick={clearPdf} disabled={uploading}>
                  Clear PDF
                </button>
              </>
            ) : (
              <span className="muted small">PDF max 10 MB · text extracted on the server</span>
            )}
          </div>
          <div className="row" style={{ marginTop: "0.85rem" }}>
            <button type="button" className="btn btn-primary" disabled={uploading || !canExtract} onClick={() => void onUpload()}>
              {uploading ? "Extracting…" : pdfFile ? "Extract profile from PDF" : "Extract profile"}
            </button>
          </div>
          {sessionId && (
            <div className="session-bar">
              Session <strong>{sessionId}</strong>
            </div>
          )}
          {error && !uploading && <div className="error">{error}</div>}
        </section>

        <section className="card">
          <h2>2 · Job search</h2>
          <label htmlFor="q">Search query</label>
          <input id="q" type="text" value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} />
          <label htmlFor="mj" style={{ marginTop: "0.65rem" }}>
            Max jobs (1–20)
          </label>
          <input
            id="mj"
            type="number"
            min={1}
            max={20}
            value={maxJobs}
            onChange={(e) => setMaxJobs(Number(e.target.value))}
          />
          <div className="row" style={{ marginTop: "0.85rem" }}>
            <button type="button" className="btn btn-primary" disabled={!sessionId || !profile || finding} onClick={() => void onFindJobs()}>
              {finding ? "Running workflow…" : "Run matcher workflow"}
            </button>
            {sessionId && (
              <button
                type="button"
                className="btn btn-ghost"
                disabled={finding}
                onClick={() => void getStatus(sessionId).then(setStatus)}
              >
                Refresh status
              </button>
            )}
          </div>
          {status && (
            <div className="status-line">
              {phaseBadge}
              <span className="muted">{status.step}</span>
            </div>
          )}
          {status?.last_error && status.phase === "failed" && <div className="error">{status.last_error}</div>}
        </section>
      </div>

      {profile && (
        <section className="card" style={{ marginTop: "1.25rem" }}>
          <h2>Results</h2>
          <div className="tabs" role="tablist">
            {(
              [
                ["profile", "Profile"],
                ["jobs", `Jobs (${jobs?.length ?? 0})`],
                ["research", `Research (${research?.length ?? 0})`],
                ["drafts", `Cover letters (${drafts?.length ?? 0})`],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                className="tab"
                data-active={tab === id}
                role="tab"
                aria-selected={tab === id}
                onClick={() => setTab(id)}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="panel-scroll">
            {tab === "profile" && (
              <div>
                <p className="muted" style={{ marginTop: 0 }}>
                  Parsed profile (editable upstream in the API).
                </p>
                {profile.summary && <p>{profile.summary}</p>}
                {profile.skills?.length ? (
                  <ul className="skills">
                    {profile.skills.map((s) => (
                      <li key={s}>{s}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="muted">No skills extracted.</p>
                )}
                <p className="muted">
                  Seniority: {profile.seniority ?? "—"} · Years: {profile.years_experience ?? "—"}
                </p>
              </div>
            )}

            {tab === "jobs" && (
              <div>
                {!showResults && <p className="muted">Run the workflow to see ranked jobs.</p>}
                {jobs?.map((j) => (
                  <article key={String(j.id)} className="job-card">
                    <p className="job-title">{String(j.title ?? "")}</p>
                    <p className="job-meta">
                      {String(j.company ?? "")}
                      {j.location ? ` · ${String(j.location)}` : ""}
                    </p>
                    {j.match_score != null && <p className="score">Match score: {Number(j.match_score).toFixed(4)}</p>}
                    <p className="muted" style={{ margin: "0.35rem 0 0" }}>
                      {(String(j.description ?? "").slice(0, 280) || "—")}
                      {(String(j.description ?? "").length > 280 ? "…" : "")}
                    </p>
                    {j.apply_link ? (
                      <a href={String(j.apply_link)} target="_blank" rel="noreferrer">
                        Apply link
                      </a>
                    ) : null}
                  </article>
                ))}
              </div>
            )}

            {tab === "research" && (
              <div>
                {!research?.length && <p className="muted">No research yet.</p>}
                {research?.map((r, i) => (
                  <article key={i} className="job-card">
                    <p className="job-title">{String(r.company ?? "")}</p>
                    <ul className="skills">
                      {(Array.isArray(r.summary_points) ? r.summary_points : []).map((x: unknown, k: number) => (
                        <li key={k}>{String(x)}</li>
                      ))}
                    </ul>
                  </article>
                ))}
              </div>
            )}

            {tab === "drafts" && (
              <div>
                {!drafts?.length && <p className="muted">No drafts yet.</p>}
                {drafts?.map((d, i) => (
                  <article key={i} className="job-card">
                    <p className="job-title">{String(d.title ?? "")}</p>
                    <p className="job-meta">{String(d.company ?? "")}</p>
                    <pre className="draft-block">{String(d.cover_letter ?? "")}</pre>
                    {d.tone_notes ? <p className="muted">{String(d.tone_notes)}</p> : null}
                  </article>
                ))}
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
