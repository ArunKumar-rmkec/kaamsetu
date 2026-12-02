"use client";

import { Notice, Shell, Stamp } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { useApp } from "@/lib/i18n";
import type { JobCard } from "@/lib/types";
import { useEffect, useState } from "react";

type AnchorRow = { id: number; name: string; kind: string };
type TierResult = { tier: number; label: string; banner: string; notice: string; trust_score: number; trust_band: string };

export default function VerifyPage() {
  const { t, lang, meta } = useApp();
  const [anchors, setAnchors] = useState<AnchorRow[]>([]);
  const [tier, setTier] = useState(0);
  const [anchorId, setAnchorId] = useState<number | "">("");
  const [voucherName, setVoucherName] = useState("");
  const [note, setNote] = useState("I know this shop and the owner works here.");
  const [placeId, setPlaceId] = useState("thanjavur");
  const [udyam, setUdyam] = useState("");
  const [gstin, setGstin] = useState("");
  const [epfo, setEpfo] = useState("");
  const [result, setResult] = useState<TierResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [jobTitle, setJobTitle] = useState("Helper, paid trial");
  const [radius, setRadius] = useState(10);
  const [trialDays, setTrialDays] = useState(2);
  const [wage, setWage] = useState(600);
  const [posted, setPosted] = useState("");

  useEffect(() => {
    api<{ anchors: AnchorRow[] }>("/api/anchors")
      .then((data) => {
        setAnchors(data.anchors);
        if (data.anchors[0]) setAnchorId(data.anchors[0].id);
      })
      .catch((err) => setError(err.message));
  }, []);

  async function saveTier() {
    setBusy(true);
    setError("");
    try {
      const data = await api<TierResult>("/api/employers/tier", {
        method: "POST",
        body: {
          tier,
          anchor_id: anchorId === "" ? null : anchorId,
          voucher_name: voucherName,
          note,
          place_id: placeId,
          udyam,
          gstin,
          epfo_id: epfo,
        },
      });
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the tier");
    } finally {
      setBusy(false);
    }
  }

  async function postJob() {
    setBusy(true);
    setError("");
    try {
      const data = new FormData();
      data.append("title", jobTitle);
      data.append("sector", "garments");
      data.append("district_id", "thanjavur");
      data.append("description", "Paid trial at a vouched shop. Simulated register checks.");
      data.append("salary_min", "12000");
      data.append("salary_max", "14000");
      data.append("open_to_freshers", "true");
      data.append("will_train", "true");
      data.append("openings", "2");
      data.append("shift", "day");
      data.append("hiring_radius_km", String(radius));
      data.append("trial_days", String(trialDays));
      data.append("trial_daily_wage", String(wage));
      data.append("place_id", placeId);
      data.append("skills_json", JSON.stringify([{ code: "8152.02", min_level: 2, required: true }]));
      data.append("demo_mismatch", "false");
      const response = await api<{ job: JobCard; tier_label?: string; banner?: string }>("/api/jobs", { method: "POST", form: data });
      setPosted(`${response.tier_label || result?.label || "Listed"} · ${response.job.title} · ${trialDays} trial days · ${radius} km`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not post");
    } finally {
      setBusy(false);
    }
  }

  const nav = [
    { href: "/employer", label: t("jobs") },
    { href: "/employer/trials", label: t("trials") },
    { href: "/employer/verify", label: t("trust") },
    { href: "/employer/jobs/new", label: t("postJob") },
  ];

  return (
    <Shell nav={nav} role="employer">
      <Stamp>{t("simulatedBanner")}</Stamp>
      <h1 className="mt-2 font-display text-4xl">{t("shopVerify")}</h1>
      <p className="mt-2 text-sm font-semibold text-ink/80">{t("trustNotTax")}</p>
      <p className="mt-1 text-sm text-ink/60">Tier 1 and Tier 2 checks are simulated shape checks. The number is not stored. Tier 0 is a vouch from a named local person, SHG, or ITI.</p>
      {error ? (
        <div className="mt-3">
          <Notice>{error}</Notice>
        </div>
      ) : null}
      <div className="mt-4 grid grid-cols-3 gap-2">
        {[
          [0, "Tier 0"],
          [1, "Tier 1"],
          [2, "Tier 2"],
        ].map(([value, name]) => (
          <Button key={name} type="button" variant={tier === value ? "default" : "outline"} onClick={() => setTier(Number(value))}>
            {t(name === "Tier 0" ? "tier0" : name === "Tier 1" ? "tier1" : "tier2")}
          </Button>
        ))}
      </div>
      <label className="mt-3 block text-sm font-semibold">
        Shop pin
        <select className="mt-1 h-12 w-full rounded-2xl border border-line bg-card px-3" value={placeId} onChange={(event) => setPlaceId(event.target.value)}>
          {(meta?.places ?? []).map((item) => (
            <option key={item.id} value={item.id}>
              {lang === "ta" ? item.name_ta : item.name_en}
            </option>
          ))}
        </select>
      </label>
      {tier === 0 ? (
        <div className="mt-3 space-y-3">
          <p className="text-xs font-semibold text-clay">API Setu SIMULATED</p>
          <Label>{t("whoVouches")}</Label>
          <select className="h-12 w-full rounded-2xl border border-line bg-card px-3" value={anchorId} onChange={(event) => setAnchorId(Number(event.target.value))}>
            {anchors.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name} · {item.kind}
              </option>
            ))}
          </select>
          <Field label={t("namedPerson")} value={voucherName} onChange={setVoucherName} />
          <Field label="Note" value={note} onChange={setNote} />
        </div>
      ) : null}
      {tier === 1 ? (
        <div className="mt-3 space-y-2">
          <Stamp>{t("simulatedBanner")} · Udyam</Stamp>
          <Field label="Udyam number (not stored)" value={udyam} onChange={setUdyam} />
          <p className="text-xs text-ink/50">Shape only, for example UDYAM-TN-07-0012345. Simulated. Not sent to a register.</p>
        </div>
      ) : null}
      {tier === 2 ? (
        <div className="mt-3 space-y-2">
          <Stamp>{t("simulatedBanner")} · GST / EPFO</Stamp>
          <Field label="GSTIN (not stored)" value={gstin} onChange={setGstin} />
          <Field label="EPFO id (not stored)" value={epfo} onChange={setEpfo} />
          <p className="text-xs text-ink/50">One of the two shapes is enough. Simulated. The number is dropped after the check.</p>
        </div>
      ) : null}
      <Button className="mt-4" disabled={busy} onClick={saveTier}>
        {t("saveTier")}
      </Button>
      {result ? (
        <section className="mt-4 rounded-3xl border border-line bg-card p-4">
          <Stamp>{result.banner}</Stamp>
          <h2 className="mt-2 font-display text-2xl">{result.label}</h2>
          <p className="mt-1 text-sm">{result.notice}</p>
          <p className="mt-2 text-sm font-semibold">Employer Trust prior {Math.round(result.trust_score)} · {result.trust_band}</p>
          <p className="mt-1 text-xs text-ink/50">The tier is a priority signal on the listing. It does not remove a seeker.</p>
        </section>
      ) : null}
      {result?.tier === 0 ? (
        <section className="mt-4 rounded-3xl border border-line bg-card p-4">
          <h2 className="font-display text-2xl">{t("postTier0")}</h2>
          <p className="mt-1 text-sm text-ink/60">Trial days are required at this tier. Wage is test mode. No real money moves.</p>
          <div className="mt-3 space-y-3">
            <Field label="Title" value={jobTitle} onChange={setJobTitle} />
            <Label>Priority radius</Label>
            <div className="grid grid-cols-3 gap-2">
              {[5, 10, 20].map((km) => (
                <Button key={km} type="button" variant={radius === km ? "default" : "outline"} onClick={() => setRadius(km)}>
                  {km} km
                </Button>
              ))}
            </div>
            <Field label="Paid trial days" value={String(trialDays)} onChange={(value) => setTrialDays(Number(value) || 0)} />
            <Field label="Trial daily wage (test mode)" value={String(wage)} onChange={(value) => setWage(Number(value) || 0)} />
            <p className="text-xs font-semibold text-clay">{t("testMode")}</p>
            <Button disabled={busy} onClick={postJob}>
              Post job
            </Button>
            {posted ? <p className="text-sm font-semibold text-green">{posted}</p> : null}
          </div>
        </section>
      ) : null}
    </Shell>
  );
}

function Field({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return (
    <div>
      <Label>{label}</Label>
      <Input value={value} onChange={(event) => onChange(event.target.value)} />
    </div>
  );
}
