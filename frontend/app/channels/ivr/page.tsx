"use client";

import { Keypad } from "@/components/Keypad";
import { Notice, Shell, Stamp } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useApp } from "@/lib/i18n";
import { canSpeak, speak } from "@/lib/speech";
import { useEffect, useState } from "react";

type Session = {
  id: number;
  label: string;
  state: string;
  prompt_ta: string;
  prompt_en: string;
  last_key: string;
  consent_id: number | null;
  application_status: string | null;
};

export default function IvrPage() {
  const { t, lang } = useApp();
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState("");
  const [speech, setSpeech] = useState(true);

  useEffect(() => {
    setSpeech(canSpeak());
  }, []);

  async function post(path: string, body?: unknown) {
    setError("");
    try {
      const next = await api<Session>(path, { method: "POST", body });
      setSession(next);
      speak(lang === "ta" ? next.prompt_ta : next.prompt_en, lang);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The keypad did not move");
    }
  }

  const nav = [
    { href: "/seeker", label: t("matches") },
    { href: "/seeker/chat", label: t("chat") },
    { href: "/seeker/whatsapp", label: lang === "ta" ? "வாட்ஸ்அப்" : "WhatsApp" },
    { href: "/channels/ivr", label: "IVR" },
  ];
  const prompt = session ? (lang === "ta" ? session.prompt_ta : session.prompt_en) : "";
  const other = session ? (lang === "ta" ? session.prompt_en : session.prompt_ta) : "";
  const menu = session?.state === "menu";

  return (
    <Shell nav={nav} role="seeker">
      <Stamp>Simulated IVR</Stamp>
      <h1 className="mt-2 font-display text-4xl">{lang === "ta" ? "விசைப்பலகை தொலைபேசி" : "Keypad phone"}</h1>
      <p className="mt-2 text-sm text-ink/70">
        {lang === "ta"
          ? "தவறிய அழைப்பு, பிறகு இலவச திரும்ப அழைப்பு. மெனுவுக்குப் பின் விசைகள் மட்டும். 1 மீண்டும். 2 பொருத்தங்கள். 3 முதல் பொருத்தத்துக்கு ஒப்புதலுடன் விண்ணப்பம். 9 மாவட்ட மேசை."
          : "Missed call, then a free callback. After the menu opens, only the keypad works. 1 repeat. 2 hear matches. 3 consent and apply to the first match. 9 talk to the desk."}
      </p>
      {!speech ? <p className="mt-2 text-xs text-ink/50">This browser has no speech synthesis. Read the Tamil and English lines.</p> : null}
      {error ? (
        <div className="mt-3">
          <Notice>{error}</Notice>
        </div>
      ) : null}
      <div className="mt-4 rounded-[2rem] border border-ink/15 bg-card p-4">
        <p className="text-xs font-bold uppercase tracking-widest text-clay">Simulated IVR</p>
        {!session ? (
          <Button className="mt-4" onClick={() => post("/api/channels/ivr/start")}>
            {lang === "ta" ? "தவறிய அழைப்பு கொடு" : "Give a missed call"}
          </Button>
        ) : null}
        {session?.state === "missed" ? (
          <Button className="mt-4" onClick={() => post(`/api/channels/ivr/${session.id}/callback`)}>
            {lang === "ta" ? "திரும்ப அழைப்பு" : "Callback"}
          </Button>
        ) : null}
        {session?.state === "callback" ? (
          <Button className="mt-4" onClick={() => post(`/api/channels/ivr/${session.id}/answer`)}>
            {lang === "ta" ? "திரும்ப அழைப்பை ஏற்க" : "Answer the callback"}
          </Button>
        ) : null}
        {prompt ? <p className="mt-4 text-lg leading-snug">{prompt}</p> : null}
        {other ? <p className="mt-3 text-sm leading-snug text-ink/60">{other}</p> : null}
        {session && menu ? (
          <div className="mt-4">
            <Keypad emphasis={["1", "2", "3", "9"]} onKey={(key) => post(`/api/channels/ivr/${session.id}/key`, { key })} />
          </div>
        ) : null}
        {session?.state === "applied" ? (
          <p className="mt-4 font-semibold text-green">
            {lang === "ta" ? "ஒப்புதல் பதிவானது. விண்ணப்பம் உருவாக்கப்பட்டது." : "Consent logged. Application created."}
          </p>
        ) : null}
        {session?.state === "desk" ? (
          <p className="mt-4 font-semibold">{lang === "ta" ? "மேசைக்கு அனுப்பப்பட்டது. விண்ணப்பம் இல்லை." : "Sent to the desk. No application was made."}</p>
        ) : null}
      </div>
    </Shell>
  );
}
