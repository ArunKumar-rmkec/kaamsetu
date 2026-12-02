"use client";

import { Notice, Shell, Stamp } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useApp } from "@/lib/i18n";
import type { SeekerMe } from "@/lib/types";
import Link from "next/link";
import { useEffect, useState } from "react";

type Kyc = {
  status: string;
  verified: boolean;
  masked_aadhaar: string;
  name: string;
  year_of_birth: number;
  txn: string;
  label: string;
  label_ta: string;
  disclaimer_en: string;
  disclaimer_ta: string;
};

export default function KycPage() {
  const { t, lang } = useApp();
  const [kyc, setKyc] = useState<Kyc | null>(null);
  const [year, setYear] = useState(2007);
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const ta = lang === "ta";

  useEffect(() => {
    api<Kyc>("/api/seekers/kyc")
      .then(setKyc)
      .catch((err) => setError(err.message));
    api<SeekerMe>("/api/seekers/me")
      .then((me) => {
        if (me.profile.age) setYear(2026 - me.profile.age);
      })
      .catch(() => undefined);
  }, []);

  async function start() {
    setBusy(true);
    setError("");
    try {
      setKyc(await api<Kyc>("/api/seekers/kyc", { method: "POST", body: { consent, year_of_birth: year } }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not verify");
    } finally {
      setBusy(false);
    }
  }

  async function withdraw() {
    setBusy(true);
    setError("");
    try {
      setKyc(await api<Kyc>("/api/seekers/kyc/withdraw", { method: "POST" }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not withdraw");
    } finally {
      setBusy(false);
    }
  }

  const nav = [
    { href: "/seeker", label: t("matches") },
    { href: "/seeker/profile", label: t("profile") },
    { href: "/seeker/kyc", label: t("kyc") },
    { href: "/seeker/trials", label: t("trials") },
  ];

  return (
    <Shell nav={nav} role="seeker">
      <Stamp>{kyc?.label ?? "Simulated DigiLocker"} · {kyc?.label_ta ?? "உருவக டிஜிலாக்கர்"}</Stamp>
      <h1 className="mt-2 font-display text-4xl">{ta ? "மறைக்கப்பட்ட ஆதார் சரிபார்ப்பு" : "Masked Aadhaar check"}</h1>
      <p className="text-sm text-ink/60">{ta ? "Masked Aadhaar check" : "மறைக்கப்பட்ட ஆதார் சரிபார்ப்பு"}</p>
      <p className="mt-3 text-sm text-ink/80">{ta ? kyc?.disclaimer_ta : kyc?.disclaimer_en}</p>
      <p className="text-xs text-ink/50">{ta ? kyc?.disclaimer_en : kyc?.disclaimer_ta}</p>
      {error ? (
        <div className="mt-3">
          <Notice>{error}</Notice>
        </div>
      ) : null}
      {kyc?.verified ? (
        <section className="mt-4 rounded-3xl border border-line bg-card p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-green">{ta ? "அடையாளம் சரிபார்க்கப்பட்டது" : "ID verified"}</p>
          <p className="text-xs text-ink/50">{ta ? "ID verified · Simulated DigiLocker" : "அடையாளம் சரிபார்க்கப்பட்டது · உருவக டிஜிலாக்கர்"}</p>
          <p className="mt-2 font-display text-3xl">{kyc.masked_aadhaar}</p>
          <p className="mt-1 text-sm">
            {kyc.name} · {kyc.year_of_birth}
          </p>
          <p className="mt-1 text-xs text-ink/50">txn {kyc.txn}</p>
          <p className="mt-3 text-sm text-ink/70">{ta ? "முழு ஆதார் எண் சேமிக்கப்படவில்லை." : "The full Aadhaar number is not stored."}</p>
          <Button className="mt-3" variant="outline" disabled={busy} onClick={withdraw}>
            {ta ? "ஒப்புதலைத் திரும்பப் பெறு" : "Withdraw consent"}
          </Button>
        </section>
      ) : (
        <section className="mt-4 space-y-3 rounded-3xl border border-line bg-card p-4">
          <h2 className="font-display text-2xl">{ta ? "ஒப்புதல்" : "Consent"}</h2>
          <p className="text-xs text-ink/50">{ta ? "Consent" : "ஒப்புதல்"}</p>
          <p className="text-sm text-ink/80">
            {ta
              ? "காம்சேது உங்களை ஒரு நபர் என்று உறுதி செய்ய மறைக்கப்பட்ட ஆதாரை மட்டும் கேட்கிறது. கடைசி 4 இலக்கங்கள், பெயர், பிறந்த ஆண்டு மட்டும் வைக்கப்படும். இது பொருத்தத்துக்கு மட்டும். அமலாக்கத்துக்கு அல்ல."
              : "KaamSetu asks only for a masked Aadhaar, to confirm you are a real person. It keeps the last 4 digits, your name, and your year of birth. This is for matching, not for enforcement."}
          </p>
          <p className="text-xs text-ink/50">
            {ta
              ? "KaamSetu keeps the last 4 digits, your name, and your year of birth. Matching only."
              : "கடைசி 4 இலக்கங்கள், பெயர், பிறந்த ஆண்டு மட்டும். பொருத்தத்துக்கு மட்டும்."}
          </p>
          <label className="block text-sm font-semibold">
            {ta ? "பிறந்த ஆண்டு" : "Year of birth"}
            <span className="ml-2 text-xs font-normal text-ink/50">{ta ? "Year of birth" : "பிறந்த ஆண்டு"}</span>
            <Input className="mt-1" inputMode="numeric" value={year} onChange={(event) => setYear(Number(event.target.value))} />
          </label>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
            <span>
              {ta ? "உருவக டிஜிலாக்கர் சரிபார்ப்புக்கு ஒப்புகிறேன்." : "I consent to the Simulated DigiLocker check."}
              <span className="mt-1 block text-xs text-ink/50">
                {ta ? "I consent to the Simulated DigiLocker check." : "உருவக டிஜிலாக்கர் சரிபார்ப்புக்கு ஒப்புகிறேன்."}
              </span>
            </span>
          </label>
          <Button disabled={busy || !consent} onClick={start}>
            {ta ? "உருவக டிஜிலாக்கருடன் தொடரவும்" : "Continue with Simulated DigiLocker"}
          </Button>
          <p className="text-xs text-ink/50">{ta ? "Continue with Simulated DigiLocker" : "உருவக டிஜிலாக்கருடன் தொடரவும்"}</p>
        </section>
      )}
      <p className="mt-4 text-sm">
        <Link href="/seeker/profile" className="font-semibold text-green">
          {t("profile")}
        </Link>
      </p>
    </Shell>
  );
}
