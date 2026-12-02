"use client";

import { Notice, Shell, Stamp } from "@/components/bits";
import { api } from "@/lib/api";
import { useApp } from "@/lib/i18n";
import Link from "next/link";
import { useEffect, useState } from "react";

type Application = {
  consent_id: number;
  channel: string;
  seeker_name: string;
  seeker_phone: string;
  job_id: number | null;
  job_title: string;
  label: string;
  key: string;
  created_at: string;
};

export default function ApplicationsPage() {
  const { t, lang } = useApp();
  const [rows, setRows] = useState<Application[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ applications: Application[] }>("/api/channels/applications")
      .then((data) => setRows(data.applications))
      .catch((err) => setError(err.message));
  }, []);

  const nav = [
    { href: "/employer", label: t("jobs") },
    { href: "/employer/applications", label: lang === "ta" ? "விண்ணப்பங்கள்" : "Applications" },
    { href: "/employer/trials", label: t("trials") },
    { href: "/employer/hires", label: t("hires") },
  ];

  return (
    <Shell nav={nav} role="employer">
      <Stamp>SIMULATED</Stamp>
      <h1 className="mt-2 font-display text-4xl">{lang === "ta" ? "குரல் விண்ணப்பங்கள்" : "Channel applications"}</h1>
      <p className="mt-2 text-sm text-ink/70">
        {lang === "ta"
          ? "ஒவ்வொரு வரிசையும் பதிவான ஒப்புதலுக்குப் பிறகு வந்தது. தேடுபவர் செயலியைத் திறக்காமல் விண்ணப்பித்திருக்கலாம்."
          : "Each row was created after logged consent. The seeker may never have opened the app."}
      </p>
      {error ? (
        <div className="mt-3">
          <Notice>{error}</Notice>
        </div>
      ) : null}
      <div className="mt-4 space-y-3">
        {rows.map((row) => (
          <article key={row.consent_id} className="rounded-3xl border border-line bg-card p-4">
            <p className="text-xs font-bold uppercase tracking-widest text-clay">{row.label}</p>
            <h2 className="mt-1 font-display text-2xl">{row.seeker_name}</h2>
            <p className="text-sm text-ink/70">
              {row.seeker_phone} · {row.job_title}
              {row.key ? ` · key ${row.key}` : ""}
            </p>
            <p className="mt-1 text-xs text-ink/50">Consent #{row.consent_id}</p>
            {row.job_id ? (
              <Link className="mt-2 inline-block text-sm font-semibold text-green" href={`/employer/jobs/${row.job_id}`}>
                {lang === "ta" ? "வேலை அட்டையைத் திறக்க" : "Open the job card"}
              </Link>
            ) : null}
          </article>
        ))}
        {!rows.length ? <p className="text-sm text-ink/60">{lang === "ta" ? "இன்னும் விண்ணப்பம் இல்லை." : "No channel application yet."}</p> : null}
      </div>
    </Shell>
  );
}
