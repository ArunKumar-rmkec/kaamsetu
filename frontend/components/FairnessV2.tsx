"use client";

import { Stamp } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useApp } from "@/lib/i18n";
import { useEffect, useState } from "react";

type Reason = { code: string; en: string; ta: string };

type ReportRow = {
  id: number;
  target_type: string;
  target_id: number;
  reason: string;
  reason_en: string;
  reason_ta: string;
  note: string;
  status: string;
  reviewer_note: string;
  reporter_role: string;
};

type ConflictRow = {
  id: number;
  seeker_name: string;
  employer_name: string;
  reasons: string[];
  phone_prefix: string;
  tier_label?: string;
  label: string;
};

type Fairness = {
  label: string;
  population: string;
  rings: { matches: Record<string, number>; coverage_share: Record<string, number> };
  fresher_share: { matches: number; match_count: number; hires: number; hire_count: number };
  exposure_gini: number;
  tiers: { present: boolean; rows: { tier: string; count: number; share: number }[]; note_en: string; note_ta: string };
  reach_out: { present: boolean; calls: number; consented: number; rate: number | null; note_en: string; note_ta: string };
  trials: { by_state: Record<string, number>; total: number };
  integrity: { reports_open: number; reports_reviewed: number; reports_actioned: number; conflicts: number };
};

const SIGNAL = {
  device_id: { en: "Same device id", ta: "அதே சாதன எண்" },
  phone_prefix: { en: "Same phone prefix", ta: "அதே தொலைபேசி முன்னொட்டு" },
  address_cluster: { en: "Same address cluster", ta: "அதே முகவரி குழு" },
};

type PoliceRow = {
  id: number;
  name: string;
  role: string;
  reference: string;
  status: string;
  reviewer_note: string;
  label: string;
};

type Payload = {
  label: string;
  fairness_v2: Fairness;
  reports: ReportRow[];
  conflicts: ConflictRow[];
  police?: PoliceRow[];
  reasons: Reason[];
};

export function FairnessV2() {
  const { lang } = useApp();
  const [data, setData] = useState<Payload | null>(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [target, setTarget] = useState("");
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [policeNotes, setPoliceNotes] = useState<Record<number, string>>({});

  async function load(nextStatus = status, nextTarget = target) {
    const query = new URLSearchParams();
    if (nextStatus) query.set("status", nextStatus);
    if (nextTarget) query.set("target_type", nextTarget);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    setData(await api<Payload>(`/api/officials/integrity${suffix}`));
  }

  useEffect(() => {
    load().catch((err) => setError(err.message));
    // The first load uses the empty filters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function decidePolice(id: number, next: "approved" | "rejected") {
    setError("");
    try {
      await api(`/api/officials/police/${id}`, { method: "POST", body: { status: next, note: policeNotes[id] || "" } });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update the badge");
    }
  }

  async function review(id: number, next: "reviewed" | "actioned") {
    setError("");
    try {
      await api(`/api/officials/reports/${id}`, { method: "POST", body: { status: next, note: notes[id] || "" } });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update the report");
    }
  }

  const fair = data?.fairness_v2;
  const ta = lang === "ta";

  return (
    <section className="mt-10" id="integrity">
      <Stamp>SIMULATED · உருவகம்</Stamp>
      <h2 className="mt-2 font-display text-3xl">{ta ? "நியாய பலகை v2" : "Fairness dashboard v2"}</h2>
      <p className="text-sm text-ink/60">{ta ? "Fairness dashboard v2" : "நியாய பலகை v2"}</p>
      <p className="mt-1 text-sm text-ink/70">
        {ta
          ? "எண்கள் இந்த தரவுத்தளத்திலிருந்து எண்ணப்பட்டவை. செயற்கை தஞ்சாவூர். கள முடிவு அல்ல."
          : "Numbers are counted from this database. Synthetic Thanjavur. Not a field result."}
      </p>
      <p className="text-xs text-ink/50">
        {ta
          ? "Numbers are counted from this database. Synthetic Thanjavur. Not a field result."
          : "எண்கள் இந்த தரவுத்தளத்திலிருந்து எண்ணப்பட்டவை. செயற்கை தஞ்சாவூர். கள முடிவு அல்ல."}
      </p>
      {error ? <p className="mt-2 text-sm text-clay">{error}</p> : null}
      {!fair ? <p className="mt-3 text-sm">Loading the desk…</p> : null}
      {fair ? (
        <>
          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Tile en="Exposure Gini" ta="வெளிப்பாடு ஜினி" value={fair.exposure_gini.toFixed(2)} lang={lang} />
            <Tile en="Fresher share of matches" ta="பொருத்தங்களில் புதியவர் பங்கு" value={`${Math.round(fair.fresher_share.matches * 100)}%`} lang={lang} />
            <Tile en="Fresher share of hires" ta="பணியமர்த்தலில் புதியவர் பங்கு" value={`${Math.round(fair.fresher_share.hires * 100)}%`} lang={lang} />
            <Tile en="Open reports" ta="திறந்த புகார்கள்" value={String(fair.integrity.reports_open)} lang={lang} />
          </div>
          <h3 className="mt-6 font-display text-xl">{ta ? "வளைய பாதுகாப்பு" : "Ring coverage"}</h3>
          <p className="text-xs text-ink/50">{ta ? "Ring coverage" : "வளைய பாதுகாப்பு"}</p>
          <div className="mt-2 grid grid-cols-3 gap-2">
            {[1, 2, 3].map((ring) => (
              <div key={ring} className="rounded-2xl border border-line bg-card p-3">
                <div className="text-xs font-bold uppercase text-ink/50">Ring {ring}</div>
                <div className="font-display text-2xl">{fair.rings.matches[String(ring)] ?? fair.rings.matches[ring] ?? 0}</div>
                <p className="text-xs text-ink/60">
                  {Math.round((fair.rings.coverage_share[String(ring)] ?? 0) * 100)}% {ta ? "தேடுபவர்கள்" : "of seekers"}
                </p>
              </div>
            ))}
          </div>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <article className="rounded-3xl border border-line bg-card p-4">
              <h3 className="font-display text-xl">{ta ? "முதலாளி அடுக்கு" : "Employer tiers"}</h3>
              <p className="text-xs text-ink/50">{ta ? fair.tiers.note_en : fair.tiers.note_ta}</p>
              <p className="mt-1 text-sm">{ta ? fair.tiers.note_ta : fair.tiers.note_en}</p>
              {fair.tiers.present && fair.tiers.rows.length ? (
                <ul className="mt-2 text-sm">
                  {fair.tiers.rows.map((row) => (
                    <li key={row.tier}>
                      {tierName(row.tier, ta)}: {row.count} ({Math.round(row.share * 100)}%)
                    </li>
                  ))}
                </ul>
              ) : null}
            </article>
            <article className="rounded-3xl border border-line bg-card p-4">
              <h3 className="font-display text-xl">{ta ? "ரிச்-அவுட் ஒப்புதல்" : "Reach-out consent"}</h3>
              <p className="text-xs text-ink/50">{ta ? fair.reach_out.note_en : fair.reach_out.note_ta}</p>
              <p className="mt-1 text-sm">{ta ? fair.reach_out.note_ta : fair.reach_out.note_en}</p>
              {fair.reach_out.present && fair.reach_out.rate !== null ? (
                <p className="mt-2 font-display text-3xl">{Math.round(fair.reach_out.rate * 100)}%</p>
              ) : (
                <p className="mt-2 text-sm text-ink/60">{ta ? `அழைப்புகள்: ${fair.reach_out.calls}` : `Calls stored: ${fair.reach_out.calls}`}</p>
              )}
            </article>
          </div>
          <h3 className="mt-6 font-display text-xl">{ta ? "சோதனை முடிவுகள்" : "Trial outcomes"}</h3>
          <p className="text-xs text-ink/50">{ta ? "Trial outcomes · TEST MODE" : "சோதனை முடிவுகள் · சோதனை முறை"}</p>
          <p className="mt-1 text-sm">
            {fair.trials.total
              ? Object.entries(fair.trials.by_state)
                  .map(([state, count]) => `${state} ${count}`)
                  .join(" · ")
              : ta
                ? "இந்த தரவுத்தளத்தில் சோதனை வரிசை இல்லை."
                : "No trial rows in this database."}
          </p>
          <h3 className="mt-6 font-display text-xl">{ta ? "உறவு மோதல் வரிசை" : "Relationship conflicts"}</h3>
          <p className="text-xs text-ink/50">{ta ? "Relationship conflicts · SIMULATED signals" : "உறவு மோதல் · உருவக சமிக்ஞைகள்"}</p>
          <p className="mt-1 text-sm text-ink/70">
            {ta
              ? `${fair.integrity.conflicts} இணைகள். மதிப்பீடு மதிப்பெண்களை நகர்த்தாது.`
              : `${fair.integrity.conflicts} pairs. Their ratings do not move scores.`}
          </p>
          <div className="mt-2 space-y-2">
            {data?.conflicts.map((row) => (
              <article key={row.id} className="rounded-2xl border border-clay/40 bg-card p-3 text-sm">
                <div className="font-semibold">
                  {row.seeker_name} · {row.employer_name}
                  {row.tier_label ? ` · ${row.tier_label}` : ""}
                </div>
                <p className="text-ink/70">
                  {row.reasons.map((code) => (ta ? SIGNAL[code as keyof typeof SIGNAL]?.ta : SIGNAL[code as keyof typeof SIGNAL]?.en) || code).join(" · ")}
                  {row.phone_prefix ? ` · ${row.phone_prefix}` : ""}
                </p>
                <p className="text-xs text-ink/50">
                  {row.reasons.map((code) => (ta ? SIGNAL[code as keyof typeof SIGNAL]?.en : SIGNAL[code as keyof typeof SIGNAL]?.ta) || code).join(" · ")}
                </p>
                <p className="text-xs font-bold uppercase tracking-wide text-clay">{row.label}</p>
              </article>
            ))}
          </div>
          <h3 className="mt-6 font-display text-xl">{ta ? "காவல் சரிபார்ப்பு" : "Police Verified queue"}</h3>
          <p className="text-xs text-ink/50">{ta ? "Police Verified · badge only, not a filter" : "காவல் சரிபார்ப்பு · பதக்கம் மட்டும், வடிகட்டி அல்ல"}</p>
          <p className="mt-1 text-sm text-ink/70">{ta ? "உருவகம். காவல் இணைப்பு இல்லை. கைமுறை சரிபார்ப்பு." : "Simulated. No police API. Manual review."}</p>
          <div className="mt-2 space-y-2">
            {(data?.police ?? []).map((row) => (
              <article key={row.id} className="rounded-2xl border border-line bg-card p-3 text-sm">
                <div className="font-semibold">
                  {row.name} · {row.role} · {row.status}
                </div>
                <p className="text-ink/70">{row.reference}</p>
                <p className="text-xs font-bold uppercase tracking-wide text-clay">{row.label}</p>
                {row.reviewer_note ? <p className="mt-1">{row.reviewer_note}</p> : null}
                {row.status === "open" ? (
                  <div className="mt-2 space-y-2">
                    <Textarea value={policeNotes[row.id] || ""} onChange={(event) => setPoliceNotes({ ...policeNotes, [row.id]: event.target.value })} placeholder={ta ? "மேசை குறிப்பு" : "Desk note"} />
                    <div className="flex gap-2">
                      <Button type="button" size="sm" onClick={() => decidePolice(row.id, "approved")}>
                        {ta ? "பதக்கம் வழங்கு" : "Issue badge"}
                      </Button>
                      <Button type="button" size="sm" variant="outline" onClick={() => decidePolice(row.id, "rejected")}>
                        {ta ? "நிராகரி" : "Reject"}
                      </Button>
                    </div>
                  </div>
                ) : null}
              </article>
            ))}
            {!data?.police?.length ? <p className="text-sm text-ink/60">{ta ? "கோரிக்கை இல்லை." : "No badge requests."}</p> : null}
          </div>
          <h3 className="mt-6 font-display text-xl">{ta ? "புகார் வரிசை" : "Report queue"}</h3>
          <p className="text-xs text-ink/50">
            {ta ? "Report queue" : "புகார் வரிசை"} · {fair.integrity.reports_open} open · {fair.integrity.reports_reviewed} reviewed · {fair.integrity.reports_actioned} actioned
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            <select
              className="h-11 rounded-full border border-line bg-card px-3"
              value={status}
              onChange={(event) => {
                setStatus(event.target.value);
                load(event.target.value, target).catch((err) => setError(err.message));
              }}
            >
              <option value="">{ta ? "அனைத்து நிலை" : "All statuses"}</option>
              <option value="open">open</option>
              <option value="reviewed">reviewed</option>
              <option value="actioned">actioned</option>
            </select>
            <select
              className="h-11 rounded-full border border-line bg-card px-3"
              value={target}
              onChange={(event) => {
                setTarget(event.target.value);
                load(status, event.target.value).catch((err) => setError(err.message));
              }}
            >
              <option value="">{ta ? "அனைத்து வகை" : "All types"}</option>
              <option value="listing">listing</option>
              <option value="employer">employer</option>
              <option value="seeker">seeker</option>
            </select>
          </div>
          <div className="mt-3 space-y-2">
            {data?.reports.map((row) => (
              <article key={row.id} className="rounded-2xl border border-line bg-card p-3 text-sm">
                <div className="font-semibold">
                  {row.target_type} #{row.target_id} · {ta ? row.reason_ta : row.reason_en}
                </div>
                <p className="text-xs text-ink/50">{ta ? row.reason_en : row.reason_ta}</p>
                {row.note ? <p className="mt-1 text-ink/70">{row.note}</p> : null}
                <p className="mt-1 text-xs uppercase tracking-wide text-ink/50">
                  {row.status} · {row.reporter_role}
                </p>
                {row.reviewer_note ? <p className="mt-1 text-ink/70">{row.reviewer_note}</p> : null}
                {row.status !== "actioned" ? (
                  <div className="mt-2 space-y-2">
                    <Textarea
                      value={notes[row.id] || ""}
                      onChange={(event) => setNotes({ ...notes, [row.id]: event.target.value })}
                      placeholder={ta ? "மேசை குறிப்பு" : "Desk note"}
                    />
                    <div className="flex gap-2">
                      <Button type="button" size="sm" variant="outline" onClick={() => review(row.id, "reviewed")}>
                        {ta ? "பார்க்கப்பட்டது" : "Mark reviewed"}
                      </Button>
                      <Button type="button" size="sm" onClick={() => review(row.id, "actioned")}>
                        {ta ? "நடவடிக்கை" : "Mark actioned"}
                      </Button>
                    </div>
                  </div>
                ) : null}
              </article>
            ))}
            {!data?.reports.length ? <p className="text-sm text-ink/60">{ta ? "இந்த வடிகட்டலில் புகார் இல்லை." : "No reports in this filter."}</p> : null}
          </div>
        </>
      ) : null}
    </section>
  );
}

function tierName(tier: string, ta: boolean) {
  const names: Record<string, { en: string; ta: string }> = {
    "0": { en: "Tier 0 · Local Vouched", ta: "நிலை 0 · உள்ளூர் உறுதி" },
    "1": { en: "Tier 1 · Udyam", ta: "நிலை 1 · உத்யம்" },
    "2": { en: "Tier 2 · GST or EPFO", ta: "நிலை 2 · ஜிஎஸ்டி அல்லது இபிஎஃப்ஓ" },
    unset: { en: "No tier yet", ta: "அடுக்கு இல்லை" },
  };
  const row = names[tier];
  if (!row) return tier;
  return ta ? row.ta : row.en;
}

function Tile({ en, ta, value, lang }: { en: string; ta: string; value: string; lang: string }) {
  return (
    <div className="rounded-3xl border border-line bg-card p-3">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-ink/50">{lang === "ta" ? ta : en}</div>
      <div className="text-[10px] text-ink/40">{lang === "ta" ? en : ta}</div>
      <div className="font-display text-3xl leading-none">{value}</div>
    </div>
  );
}
