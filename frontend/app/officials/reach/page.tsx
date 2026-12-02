"use client";

import { Notice, Shell, Stamp } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useApp } from "@/lib/i18n";
import Link from "next/link";
import { useEffect, useState } from "react";

type Candidate = {
  seeker_id: number;
  name: string;
  phone: string;
  jobless_days: number | null;
  job_title: string;
  company: string;
  ring: number;
  distance_km: number;
  eligible_automatic: boolean;
  eligible_cue: boolean;
  automatic_blockers: string[];
};

type CallView = { id: number; status: string; seeker_name: string; label: string; policy_bypass: string[] };

export default function ReachDeskPage() {
  const { lang } = useApp();
  const [rows, setRows] = useState<Candidate[]>([]);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [call, setCall] = useState<CallView | null>(null);
  const [busy, setBusy] = useState("");

  async function load() {
    const data = await api<{ candidates: Candidate[] }>("/api/channels/reach/candidates");
    setRows(data.candidates);
  }

  useEffect(() => {
    load().catch((err) => setError(err.message));
  }, []);

  async function run(path: string, label: string, body?: unknown) {
    setBusy(label);
    setError("");
    try {
      const result = await api<CallView & { count?: number; name?: string; phone?: string; placed?: CallView[] }>(path, {
        method: "POST",
        body,
      });
      if (result.id) setCall(result);
      if (typeof result.count === "number") {
        setNote(
          lang === "ta"
            ? `தானியங்கி வரிசையில் ${result.count} அழைப்பு. 90 நாள், இரவு நேரம், வாராந்திர வரம்பு ஆகியவை பொருந்தும்.`
            : `Automatic scan placed ${result.count} call(s). The 90-day wait, quiet hours, and weekly cap all apply.`,
        );
        if (result.placed?.[0]) setCall(result.placed[0]);
      }
      if (result.phone && result.name) {
        setNote(`${result.name} · ${result.phone} marked jobless 120 days. SIMULATED.`);
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "The desk could not place the call");
    } finally {
      setBusy("");
    }
  }

  const nav = [
    { href: "/officials", label: lang === "ta" ? "மேசை" : "Desk" },
    { href: "/officials/reach", label: "Reach-out" },
  ];
  const visible = rows.slice(0, 8);

  return (
    <Shell nav={nav} role="official">
      <Stamp>SIMULATED</Stamp>
      <h1 className="mt-2 font-display text-4xl">{lang === "ta" ? "நீண்ட காத்திருப்பு அழைப்பு" : "Long-wait Reach-out"}</h1>
      <p className="mt-2 text-sm text-ink/70">
        {lang === "ta"
          ? "பொருத்தத்தை ஒதுக்கிய குறியீடு ஏற்கெனவே தேர்ந்தெடுத்தது. இந்தப் பக்கம் அழைப்பைத் தொடங்கும். 1 அழுத்தினால்தான் விண்ணப்பம். காவ்யா மற்றும் பிரியா அட்டைகள் இந்த ஓட்டத்தில் பயன்படுத்தப்படாது."
          : "The allocator already chose who sees which job. This page only starts the call. An application exists only after key 1. Kavya and Priya's cards are left untouched."}
      </p>
      {error ? (
        <div className="mt-3">
          <Notice>{error}</Notice>
        </div>
      ) : null}
      {note ? <p className="mt-3 text-sm">{note}</p> : null}
      <div className="mt-4 flex flex-wrap gap-2">
        <Button variant="outline" disabled={!!busy} onClick={() => run("/api/channels/reach/prepare", "prepare")}>
          {busy === "prepare" ? "…" : lang === "ta" ? "120 நாள் காத்திருப்பு (மாதிரி)" : "Mark 120 days jobless"}
        </Button>
        <Button variant="outline" disabled={!!busy} onClick={() => run("/api/channels/reach/scan", "scan")}>
          {busy === "scan" ? "…" : lang === "ta" ? "தானியங்கி வரிசை" : "Scan automatic"}
        </Button>
        <Button disabled={!!busy} onClick={() => run("/api/channels/reach/trigger", "cue", { force: true })}>
          {busy === "cue" ? "…" : lang === "ta" ? "இப்போது அழை" : "Cue Reach-out now"}
        </Button>
      </div>
      <p className="mt-2 text-xs text-ink/50">
        {lang === "ta"
          ? "குறி பொத்தான் காத்திருப்பு, இரவு நேரம், வாராந்திர வரம்பைத் தவிர்க்கும். தானியங்கி வரிசை தவிர்க்காது. திரையில் தவிர்ப்பு எழுதப்படும்."
          : "The cue button skips the wait, quiet hours, and the weekly cap so a demo can be repeated. The scan does not. Skipped rules are written on the call."}
      </p>
      {call ? (
        <p className="mt-4 text-sm font-semibold">
          <Link className="text-green" href={`/channels/call?id=${call.id}`}>
            {call.label}: {call.seeker_name || "no match"} · {call.status}
          </Link>
        </p>
      ) : null}
      <div className="mt-4 overflow-x-auto rounded-3xl border border-line bg-card">
        <table className="w-full text-left text-sm">
          <thead className="text-xs uppercase tracking-wide text-ink/50">
            <tr>
              <th className="px-3 py-2">{lang === "ta" ? "பெயர்" : "Name"}</th>
              <th className="px-3 py-2">{lang === "ta" ? "நாட்கள்" : "Days"}</th>
              <th className="px-3 py-2">{lang === "ta" ? "வளையம்" : "Ring"}</th>
              <th className="px-3 py-2">{lang === "ta" ? "தானியங்கி" : "Automatic"}</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((row, index) => (
              <tr key={`${row.seeker_id}-${index}`} className="border-t border-line">
                <td className="px-3 py-2">
                  <div className="font-semibold">{row.name}</div>
                  <div className="text-xs text-ink/50">
                    {row.phone} · {row.job_title}
                    {row.company ? ` · ${row.company}` : ""}
                  </div>
                  {row.eligible_cue ? (
                    <button
                      type="button"
                      className="mt-1 text-xs font-semibold text-green"
                      onClick={() => run("/api/channels/reach/trigger", "cue", { seeker_id: row.seeker_id, force: true })}
                    >
                      {lang === "ta" ? "இவரை அழை" : "Call"}
                    </button>
                  ) : null}
                </td>
                <td className="px-3 py-2">{row.jobless_days ?? "—"}</td>
                <td className="px-3 py-2">
                  {row.ring} · {row.distance_km} km
                </td>
                <td className="px-3 py-2">{row.eligible_automatic ? (lang === "ta" ? "ஆம்" : "yes") : row.automatic_blockers.join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!visible.length ? <p className="mt-3 text-sm text-ink/60">No allocated matches yet. Run matching from the desk first.</p> : null}
    </Shell>
  );
}
