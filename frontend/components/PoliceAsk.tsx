"use client";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useApp } from "@/lib/i18n";
import { useEffect, useState } from "react";

type Status = {
  status: string;
  verified: boolean;
  label_en: string;
  label_ta: string;
  reference?: string;
  reviewer_note?: string;
};

export function PoliceAsk() {
  const { lang } = useApp();
  const [row, setRow] = useState<Status | null>(null);
  const [reference, setReference] = useState("");
  const [error, setError] = useState("");
  const ta = lang === "ta";

  useEffect(() => {
    api<Status>("/api/police-verification")
      .then(setRow)
      .catch((err) => setError(err.message));
  }, []);

  async function ask() {
    setError("");
    try {
      setRow(await api<Status>("/api/police-verification", { method: "POST", body: { reference } }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send the request");
    }
  }

  return (
    <section className="rounded-3xl border border-line bg-card p-4">
      <h2 className="font-display text-xl">{ta ? "காவல் சரிபார்ப்பு பதக்கம்" : "Police Verified badge"}</h2>
      <p className="text-xs text-ink/50">{ta ? "Police Verified badge" : "காவல் சரிபார்ப்பு பதக்கம்"}</p>
      <p className="mt-2 text-sm text-ink/70">{ta ? row?.label_ta : row?.label_en}</p>
      <p className="text-xs text-ink/50">{ta ? row?.label_en : row?.label_ta}</p>
      {row?.verified ? (
        <p className="mt-3 inline-block rounded-full bg-green px-3 py-1 text-sm font-bold text-paper">
          {ta ? "காவல் சரிபார்ப்பு · உருவகம்" : "Police Verified · Simulated"}
        </p>
      ) : row && row.status !== "none" ? (
        <p className="mt-3 text-sm">
          {row.status} · {row.reference}
          {row.reviewer_note ? ` · ${row.reviewer_note}` : ""}
        </p>
      ) : (
        <div className="mt-3 space-y-2">
          <Input
            value={reference}
            onChange={(event) => setReference(event.target.value)}
            placeholder={ta ? "சான்றிதழ் குறிப்பு. கோப்பு இல்லை." : "Certificate note. No file is uploaded."}
          />
          <Button type="button" size="sm" onClick={ask}>
            {ta ? "மேசை சரிபார்ப்புக்கு அனுப்பு" : "Ask the desk to review"}
          </Button>
        </div>
      )}
      {error ? <p className="mt-2 text-sm text-clay">{error}</p> : null}
    </section>
  );
}
