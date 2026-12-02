"use client";

import { Keypad } from "@/components/Keypad";
import { Notice, Shell, Stamp } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useApp } from "@/lib/i18n";
import { canSpeak, speak } from "@/lib/speech";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

type CallView = {
  id: number;
  label: string;
  mode: string;
  status: string;
  trigger: string;
  seeker_name: string;
  seeker_phone: string;
  job_id: number | null;
  script_ta: string;
  script_en: string;
  facts: { ring?: number; distance_km?: number; tier?: string | null; title?: string; company?: string; employer_phone?: string };
  policy_bypass: string[];
  adapter_note: string;
  consent_id: number | null;
  answer_to_apply_ms: number | null;
  application_status: string | null;
  key_pressed: string;
};

function CallScreen() {
  const params = useSearchParams();
  const id = params.get("id");
  const { lang } = useApp();
  const [call, setCall] = useState<CallView | null>(null);
  const [error, setError] = useState("");
  const [speech, setSpeech] = useState(true);
  const [clock, setClock] = useState<number | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    setSpeech(canSpeak());
  }, []);

  useEffect(() => {
    if (!id) return;
    api<CallView>(`/api/channels/reach/${id}`)
      .then(setCall)
      .catch((err) => setError(err.message));
  }, [id]);

  useEffect(() => {
    if (clock === null || call?.status === "applied" || call?.status === "declined") return;
    const handle = window.setInterval(() => setTick(Date.now()), 200);
    return () => window.clearInterval(handle);
  }, [clock, call?.status]);

  async function act(path: string, body?: unknown) {
    setError("");
    try {
      const next = await api<CallView>(path, { method: "POST", body });
      setCall(next);
      return next;
    } catch (err) {
      setError(err instanceof Error ? err.message : "The call did not move");
      return null;
    }
  }

  const nav = [
    { href: "/officials", label: lang === "ta" ? "மேசை" : "Desk" },
    { href: "/officials/reach", label: "Reach-out" },
    { href: "/channels/call", label: lang === "ta" ? "அழைப்பு" : "Call" },
  ];
  const script = call ? (lang === "ta" ? call.script_ta : call.script_en) : "";
  const other = call ? (lang === "ta" ? call.script_en : call.script_ta) : "";
  const running = clock !== null && call?.answer_to_apply_ms == null ? Math.max(0, tick - clock) : null;

  return (
    <Shell nav={nav} role="official">
      <Stamp>{call?.label ?? "Simulated call"}</Stamp>
      <h1 className="mt-2 font-display text-4xl">{lang === "ta" ? "உருவக அழைப்பு" : "Simulated call"}</h1>
      <p className="mt-2 text-sm text-ink/70">
        {lang === "ta"
          ? "வேலை தேடுபவர் செயலியைத் திறக்க வேண்டியதில்லை. இந்த விசைப்பலகை தான் தொலைபேசி. 1 ஒப்புதல். வேறு விசை தவிர்ப்பு."
          : "The seeker does not open the app. This keypad is the phone. Key 1 consents and applies. Any other key declines."}
      </p>
      {!speech ? <p className="mt-2 text-xs text-ink/50">This browser has no speech synthesis. The Tamil and English text is the call.</p> : null}
      {!id ? (
        <p className="mt-4 text-sm">
          <Link className="font-semibold text-green" href="/officials/reach">
            {lang === "ta" ? "மாவட்ட மேசையில் அழைப்பைத் தொடங்குங்கள்." : "Start the call from the district desk."}
          </Link>
        </p>
      ) : null}
      {error ? (
        <div className="mt-3">
          <Notice>{error}</Notice>
        </div>
      ) : null}
      {call ? (
        <div className="mt-4 rounded-[2rem] border border-ink/15 bg-card p-4">
          <p className="text-xs font-bold uppercase tracking-widest text-clay">{call.label}</p>
          <p className="mt-1 text-sm text-ink/60">
            {call.seeker_name} · {call.seeker_phone} · {call.status}
            {call.facts?.ring ? ` · Ring ${call.facts.ring}` : ""}
            {call.facts?.distance_km != null ? ` · ${call.facts.distance_km} km` : ""}
          </p>
          {call.policy_bypass?.length ? (
            <p className="mt-2 text-xs text-clay">Demo cue skipped: {call.policy_bypass.join(", ")}. An automatic scan does not skip these.</p>
          ) : null}
          <p className="mt-1 text-xs text-ink/50">{call.adapter_note}</p>
          {call.facts?.employer_phone ? (
            <p className="mt-1 text-xs text-ink/60">
              {lang === "ta" ? "முதலாளி திரை" : "Employer screen"}: {call.facts.company} · {call.facts.employer_phone}
            </p>
          ) : null}
          <p className="mt-4 text-lg leading-snug">{script}</p>
          <p className="mt-3 text-sm leading-snug text-ink/60">{other}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => speak(call.script_ta, "ta")}>
              {lang === "ta" ? "தமிழில் கேளுங்கள்" : "Hear Tamil"}
            </Button>
            <Button variant="outline" onClick={() => speak(call.script_en, "en")}>
              {lang === "ta" ? "ஆங்கிலத்தில் கேளுங்கள்" : "Hear English"}
            </Button>
          </div>
          {call.status === "ringing" ? (
            <Button
              className="mt-4"
              onClick={async () => {
                const next = await act(`/api/channels/reach/${call.id}/answer`);
                if (next) {
                  setClock(Date.now());
                  setTick(Date.now());
                  speak(lang === "ta" ? next.script_ta : next.script_en, lang);
                }
              }}
            >
              {lang === "ta" ? "அழைப்பை ஏற்க" : "Answer"}
            </Button>
          ) : null}
          {call.status === "answered" ? (
            <div className="mt-4">
              <p className="mb-2 text-sm font-semibold">
                {running != null ? `${(running / 1000).toFixed(1)} s` : ""}{" "}
                {lang === "ta" ? "ஏற்ற பிறகு" : "since answer"}
              </p>
              <Keypad disabled={false} emphasis={["1"]} onKey={(key) => act(`/api/channels/reach/${call.id}/key`, { key })} />
            </div>
          ) : null}
          {call.status === "applied" ? (
            <div className="mt-4 rounded-2xl bg-green/10 p-3">
              <p className="font-semibold text-green">
                {lang === "ta" ? "ஒப்புதல் பதிவானது. விண்ணப்பம் உருவாக்கப்பட்டது." : "Consent logged. Application created."}
              </p>
              <p className="mt-1 font-display text-4xl">{call.answer_to_apply_ms} ms</p>
              <p className="text-xs text-ink/60">
                {lang === "ta" ? "சர்வர் அளவீடு: அழைப்பை ஏற்றதிலிருந்து விண்ணப்பம் வரை." : "Server measurement: call answered to application."}
              </p>
              {call.job_id ? (
                <Link className="mt-2 inline-block text-sm font-semibold text-green" href={`/employer/jobs/${call.job_id}`}>
                  {lang === "ta" ? "முதலாளி திரையைத் திறக்க" : "Open the employer screen"}
                </Link>
              ) : null}
            </div>
          ) : null}
          {call.status === "declined" ? (
            <p className="mt-4 font-semibold">{lang === "ta" ? "தவிர்க்கப்பட்டது. விண்ணப்பம் இல்லை." : "Declined. No application was made."}</p>
          ) : null}
          {call.status === "no_match" ? <p className="mt-4 font-semibold">{call.script_en}</p> : null}
        </div>
      ) : null}
    </Shell>
  );
}

export default function CallPage() {
  return (
    <Suspense fallback={<p className="p-6">Loading the call…</p>}>
      <CallScreen />
    </Suspense>
  );
}
