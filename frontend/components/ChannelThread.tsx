"use client";

import { Notice, Shell, Stamp } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useApp } from "@/lib/i18n";
import { speak } from "@/lib/speech";
import { listen } from "@/lib/utils";
import { Mic } from "lucide-react";
import { useEffect, useRef, useState } from "react";

type Turn = { role: string; text: string; source?: string };

type Reply = {
  reply: string;
  label: string;
  mode: string;
  pending: boolean;
  applied: boolean;
  consent_id: number | null;
  source: string;
  used_llm: boolean;
  messages: Turn[];
};

const PROMPTS = {
  en: [
    ["Jobs near me", "what jobs near me"],
    ["What is a trial day?", "what is a trial day"],
    ["Explain my scores", "explain my skill score"],
    ["Apply", "apply"],
  ],
  ta: [
    ["அருகில் வேலை", "எனக்கு அருகில் என்ன வேலை"],
    ["சோதனை நாள்", "சோதனை நாள் என்றால் என்ன"],
    ["மதிப்பெண்", "திறன் மதிப்பெண் என்ன"],
    ["விண்ணப்பி", "விண்ணப்பி"],
  ],
} as const;

export function ChannelThread({ channel }: { channel: "in_app" | "whatsapp" }) {
  const { t, lang } = useApp();
  const [text, setText] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [error, setError] = useState("");
  const [meta, setMeta] = useState<{ label: string; source: string; used_llm: boolean; pending: boolean; applied: boolean } | null>(null);
  const [voice, setVoice] = useState(false);
  const [busy, setBusy] = useState(false);
  const sent = useRef(false);

  useEffect(() => {
    const host = window as Window & { webkitSpeechRecognition?: unknown; SpeechRecognition?: unknown };
    setVoice(Boolean(host.webkitSpeechRecognition || host.SpeechRecognition));
    let live = true;
    api<{ messages: Turn[]; label: string }>(`/api/channels/chat?channel=${channel}`)
      .then((data) => {
        if (!live || sent.current) return;
        setTurns(data.messages);
        setMeta({ label: data.label, source: "rules", used_llm: false, pending: false, applied: false });
      })
      .catch((err) => {
        if (live) setError(err.message);
      });
    return () => {
      live = false;
    };
  }, [channel]);

  async function send(message: string, source: "typed" | "speech" | "voice_note") {
    const clean = message.trim();
    if (!clean || busy) return;
    sent.current = true;
    setBusy(true);
    setError("");
    setText("");
    try {
      const result = await api<Reply>("/api/channels/chat", {
        method: "POST",
        body: { message: clean, lang, channel, source },
      });
      setTurns(result.messages);
      setMeta({
        label: result.label,
        source: result.source,
        used_llm: result.used_llm,
        pending: result.pending,
        applied: result.applied,
      });
      speak(result.reply, lang);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send");
    } finally {
      setBusy(false);
    }
  }

  const nav = [
    { href: "/seeker", label: t("matches") },
    { href: "/seeker/profile", label: t("profile") },
    { href: "/seeker/chat", label: t("chat") },
    { href: "/seeker/whatsapp", label: lang === "ta" ? "வாட்ஸ்அப்" : "WhatsApp" },
    { href: "/channels/ivr", label: "IVR" },
  ];
  const whatsapp = channel === "whatsapp";
  const prompts = PROMPTS[lang];

  return (
    <Shell nav={nav} role="seeker">
      <Stamp>{meta?.label ?? (whatsapp ? "Simulated WhatsApp" : "In-app chat")}</Stamp>
      <h1 className="mt-2 font-display text-4xl">{whatsapp ? (lang === "ta" ? "வாட்ஸ்அப்" : "WhatsApp") : t("chat")}</h1>
      <p className="mt-2 text-sm text-ink/70">
        {lang === "ta"
          ? "மொழி மாதிரி சொற்களைப் படிக்கும். விண்ணப்பத்தை குறியீடு மட்டுமே முடிவு செய்கிறது. ஆம் என்று சொன்ன பிறகே விண்ணப்பிக்கும்."
          : "The language model only reads words. Code decides every application. Nothing is applied until you type YES or ஆம்."}
      </p>
      <p className="mt-1 text-xs text-ink/50">
        {meta?.used_llm ? "LLM extract is on. Decisions stay in code." : "No model key. Rule-based extraction is answering."}
        {voice ? "" : " Typed fallback: this browser has no speech recognition."}
      </p>
      {error ? (
        <div className="mt-3">
          <Notice>{error}</Notice>
        </div>
      ) : null}
      <div className={whatsapp ? "mt-4 space-y-2 rounded-3xl bg-[#d9fdd3] p-3" : "mt-4 space-y-2"}>
        {turns.length === 0 ? (
          <p className="text-sm text-ink/60">
            {lang === "ta" ? "ஒரு செய்தி அல்லது குரல் குறிப்பை அனுப்புங்கள்." : "Send a message or a voice note."}
          </p>
        ) : null}
        {turns.map((turn, index) => (
          <div key={index} className={turn.role === "seeker" ? "ml-8 rounded-3xl bg-green px-4 py-3 text-paper" : "mr-8 rounded-3xl border border-line bg-card px-4 py-3"}>
            <p>{turn.text}</p>
            {turn.role === "agent" ? (
              <button type="button" className="mt-2 text-xs font-semibold text-green" onClick={() => speak(turn.text, lang)}>
                {lang === "ta" ? "கேளுங்கள்" : "Hear this"}
              </button>
            ) : null}
          </div>
        ))}
      </div>
      {meta?.pending ? (
        <p className="mt-3 text-sm font-semibold text-clay">
          {lang === "ta" ? "ஒப்புதல் நிலுவையில். ஆம் அல்லது இல்லை என்று பதில் சொல்லுங்கள்." : "Consent is waiting. Reply YES or NO. Nothing is saved until you do."}
        </p>
      ) : null}
      {meta?.applied ? (
        <p className="mt-3 text-sm font-semibold text-green">
          {lang === "ta" ? "ஒப்புதல் பதிவானது. விண்ணப்பம் முதலாளி திரையில் உள்ளது." : "Consent logged. The application is on the employer screen."}
        </p>
      ) : null}
      <div className="mt-3 flex flex-wrap gap-2">
        {prompts.map(([label, message]) => (
          <button key={message} type="button" className="rounded-full border border-line bg-card px-3 py-1 text-xs font-semibold" onClick={() => send(message, "typed")}>
            {label}
          </button>
        ))}
      </div>
      <Textarea className="mt-3" value={text} onChange={(event) => setText(event.target.value)} placeholder={lang === "ta" ? "தமிழ் அல்லது ஆங்கிலம்" : "Tamil or English"} />
      <div className="mt-2 flex gap-2">
        <Button disabled={busy} onClick={() => send(text, "typed")}>
          {t("submit")}
        </Button>
        {voice ? (
          <Button variant="outline" disabled={busy} onClick={() => listen(lang, (heard) => send(heard, whatsapp ? "voice_note" : "speech"))}>
            <Mic className="h-4 w-4" />
            {lang === "ta" ? "குரல்" : "Voice"}
          </Button>
        ) : null}
      </div>
    </Shell>
  );
}
