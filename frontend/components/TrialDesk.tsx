"use client";

import { Notice, Shell, Stamp } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useApp } from "@/lib/i18n";
import { useEffect, useState } from "react";

export type TrialRow = {
  id: number;
  match_id: number;
  state: string;
  days: number;
  days_done: number;
  daily_wage: number;
  payment_label: string;
  payment_ref: string;
  wage_status: string;
  my_rating: number | null;
  their_rating: number | null;
  ratings_revealed: boolean;
  job_title: string;
  counterpart: string;
  scores_applied: boolean;
  scores_excluded?: boolean;
  rating_weight_note?: string;
  cancel_reason: string;
  no_show_by: string;
  label: string;
};

export function TrialDesk({ role }: { role: "seeker" | "employer" }) {
  const { t } = useApp();
  const [rows, setRows] = useState<TrialRow[]>([]);
  const [banner, setBanner] = useState(t("testMode"));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<number | null>(null);
  const [upi, setUpi] = useState("UPI-TEST-600");
  const [stars, setStars] = useState(5);
  const [note, setNote] = useState("");

  const path = role === "seeker" ? "/api/seekers/trials" : "/api/employers/trials";
  const nav =
    role === "seeker"
      ? [
          { href: "/seeker", label: t("matches") },
          { href: "/seeker/trials", label: t("trials") },
          { href: "/seeker/profile", label: t("profile") },
          { href: "/seeker/week", label: t("week") },
        ]
      : [
          { href: "/employer", label: t("jobs") },
          { href: "/employer/trials", label: t("trials") },
          { href: "/employer/jobs/new", label: t("postJob") },
          { href: "/employer/hires", label: t("hires") },
        ];

  async function load() {
    const data = await api<{ trials: TrialRow[]; label: string }>(path);
    setRows(data.trials);
    setBanner(data.label);
  }

  useEffect(() => {
    load().catch((err) => setError(err.message));
  }, [path]);

  async function act(id: number, action: string, body?: unknown) {
    setBusy(id);
    setError("");
    try {
      await api(`/api/trials/${id}/${action}`, { method: "POST", body: body ?? {} });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update the trial");
    } finally {
      setBusy(null);
    }
  }

  return (
    <Shell nav={nav} role={role}>
      <Stamp>{banner}</Stamp>
      <h1 className="mt-2 font-display text-4xl">{t("trials")}</h1>
      <p className="mt-2 text-sm text-ink/70">
        Proposed, then accepted, then in progress, then completed, then rated. Both ratings stay hidden until the second one is filed. {t("testMode")}
      </p>
      {error ? (
        <div className="mt-3">
          <Notice>{error}</Notice>
        </div>
      ) : null}
      <div className="mt-4 space-y-3">
        {rows.map((row) => (
          <article key={row.id} className="rounded-3xl border border-line bg-card p-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="font-display text-2xl leading-none">{row.job_title}</h2>
                <p className="mt-1 text-sm text-ink/70">{row.counterpart}</p>
              </div>
              <span className="rounded-full bg-paper px-2 py-1 text-xs font-bold uppercase">{row.state.replaceAll("_", " ")}</span>
            </div>
            <p className="mt-3 text-sm">
              {row.days} paid days · ₹{row.daily_wage}/day · day {row.days_done} of {row.days}
            </p>
            <p className="mt-1 text-xs font-bold uppercase tracking-wide text-clay">
              {row.payment_label}
              {row.payment_ref ? ` · ${row.payment_ref}` : ""} · wage {row.wage_status}
            </p>
            {row.ratings_revealed ? (
              <p className="mt-2 text-sm">
                Your rating {row.my_rating} · their rating {row.their_rating}
                {row.scores_excluded
                  ? " · Scores were not moved: relationship conflict."
                  : row.scores_applied
                    ? " · Skill and Employer Trust updated"
                    : ""}
              </p>
            ) : row.my_rating ? (
              <p className="mt-2 text-sm">Your rating is filed. Theirs stays hidden until they rate.</p>
            ) : null}
            {row.state === "cancelled" || row.state === "no_show" ? (
              <p className="mt-2 text-sm text-ink/70">
                {row.cancel_reason || row.no_show_by ? `Closed: ${row.cancel_reason || `no-show by ${row.no_show_by}`}. Scores were not moved.` : "Closed. Scores were not moved."}
              </p>
            ) : null}
            <div className="mt-3 flex flex-wrap gap-2">
              {role === "seeker" && row.state === "proposed" ? (
                <Button disabled={busy === row.id} onClick={() => act(row.id, "accept")}>
                  Accept trial
                </Button>
              ) : null}
              {role === "employer" && row.state === "accepted" ? (
                <>
                  <Input className="max-w-[180px]" value={upi} onChange={(event) => setUpi(event.target.value)} aria-label="Test-mode UPI reference" />
                  <Button disabled={busy === row.id} onClick={() => act(row.id, "fund", { upi_ref: upi })}>
                    {t("fundTrial")}
                  </Button>
                </>
              ) : null}
              {row.state === "in_progress" ? (
                <>
                  <Button variant="outline" disabled={busy === row.id} onClick={() => act(row.id, "checkin")}>
                    Check in today
                  </Button>
                  <Button disabled={busy === row.id} onClick={() => act(row.id, "advance")}>
                    TEST MODE · advance trial day
                  </Button>
                  <Button variant="clay" disabled={busy === row.id} onClick={() => act(row.id, "no-show", { by: role })}>
                    No-show
                  </Button>
                </>
              ) : null}
              {row.state === "completed" && row.my_rating == null ? (
                <>
                  <select className="h-11 rounded-full border border-line bg-card px-3" value={stars} onChange={(event) => setStars(Number(event.target.value))}>
                    {[5, 4, 3, 2, 1].map((value) => (
                      <option key={value} value={value}>
                        {value} stars
                      </option>
                    ))}
                  </select>
                  <Input className="max-w-[200px]" value={note} onChange={(event) => setNote(event.target.value)} placeholder="Note" />
                  <Button disabled={busy === row.id} onClick={() => act(row.id, "rate", { rating: stars, comment: note })}>
                    Rate
                  </Button>
                </>
              ) : null}
              {row.state === "proposed" || row.state === "accepted" || row.state === "in_progress" ? (
                <Button variant="outline" disabled={busy === row.id} onClick={() => act(row.id, "cancel", { reason: "Cancelled in the demo" })}>
                  Cancel
                </Button>
              ) : null}
            </div>
          </article>
        ))}
        {!rows.length ? <p className="text-sm text-ink/60">No trial yet. Accept a match on a job that has paid trial days.</p> : null}
      </div>
    </Shell>
  );
}
