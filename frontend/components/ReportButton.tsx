"use client";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useApp } from "@/lib/i18n";
import { useState } from "react";

const REASONS = [
  { code: "fake_listing", en: "The listing does not look real", ta: "பட்டியல் உண்மையாகத் தெரியவில்லை" },
  { code: "unpaid_wages", en: "Wages were not paid", ta: "ஊதியம் வரவில்லை" },
  { code: "harassment", en: "Harassment or an unsafe workplace", ta: "தொந்தரவு அல்லது பாதுகாப்பற்ற இடம்" },
  { code: "shared_account", en: "This looks like a shared or fake account", ta: "இது பகிர்ந்த அல்லது போலி கணக்கு போல் உள்ளது" },
  { code: "other", en: "Another reason", ta: "வேறு காரணம்" },
];

export function ReportButton({
  targetType,
  targetId = 0,
  matchId,
}: {
  targetType: "listing" | "employer" | "seeker";
  targetId?: number;
  matchId?: number;
}) {
  const { lang } = useApp();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("fake_listing");
  const [note, setNote] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const title = targetType === "listing" ? { en: "Report this listing", ta: "இந்த பட்டியலைப் புகார் செய்" } : targetType === "employer" ? { en: "Report this employer", ta: "இந்த முதலாளியைப் புகார் செய்" } : { en: "Report this seeker", ta: "இந்த தேடுபவரைப் புகார் செய்" };
  const primary = lang === "ta" ? title.ta : title.en;
  const secondary = lang === "ta" ? title.en : title.ta;

  async function submit() {
    setError("");
    try {
      await api("/api/reports", { method: "POST", body: { target_type: targetType, target_id: targetId, match_id: matchId ?? null, reason, note } });
      setMessage(lang === "ta" ? "புகார் மாவட்ட மேசைக்குச் சென்றது." : "The report is on the district desk.");
      setOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not file the report");
    }
  }

  return (
    <div className="mt-3">
      <Button type="button" variant="outline" size="sm" onClick={() => setOpen((value) => !value)}>
        {primary}
      </Button>
      <p className="mt-1 text-[11px] text-ink/50">{secondary}</p>
      {message ? <p className="mt-1 text-sm text-green">{message}</p> : null}
      {open ? (
        <div className="mt-2 space-y-2 rounded-2xl border border-line bg-paper p-3">
          <label className="block text-sm font-semibold">
            {lang === "ta" ? "காரணம்" : "Reason"}
            <span className="ml-2 text-xs font-normal text-ink/50">{lang === "ta" ? "Reason" : "காரணம்"}</span>
            <select className="mt-1 h-11 w-full rounded-2xl border border-line bg-card px-3" value={reason} onChange={(event) => setReason(event.target.value)}>
              {REASONS.map((item) => (
                <option key={item.code} value={item.code}>
                  {lang === "ta" ? item.ta : item.en} · {lang === "ta" ? item.en : item.ta}
                </option>
              ))}
            </select>
          </label>
          <Textarea value={note} onChange={(event) => setNote(event.target.value)} placeholder={lang === "ta" ? "குறிப்பு (விருப்பம்)" : "Note (optional)"} />
          {error ? <p className="text-sm text-clay">{error}</p> : null}
          <Button type="button" size="sm" onClick={submit}>
            {lang === "ta" ? "மேசைக்கு அனுப்பு" : "Send to the desk"}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
