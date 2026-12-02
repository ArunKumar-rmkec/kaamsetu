"use client";

const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"];

export function Keypad({
  onKey,
  disabled,
  emphasis,
}: {
  onKey: (key: string) => void;
  disabled?: boolean;
  emphasis?: string[];
}) {
  return (
    <div className="grid grid-cols-3 gap-2">
      {KEYS.map((key) => {
        const hot = emphasis?.includes(key);
        return (
          <button
            key={key}
            type="button"
            disabled={disabled}
            aria-label={`Key ${key}`}
            onClick={() => onKey(key)}
            className={
              hot
                ? "min-h-14 rounded-2xl bg-green text-lg font-bold text-paper disabled:opacity-40"
                : "min-h-14 rounded-2xl border border-line bg-card text-lg font-bold disabled:opacity-40"
            }
          >
            {key}
          </button>
        );
      })}
    </div>
  );
}
