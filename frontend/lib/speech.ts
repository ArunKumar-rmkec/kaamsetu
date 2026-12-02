export function canSpeak() {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export function speak(text: string, lang: "ta" | "en") {
  if (!canSpeak() || !text.trim()) return false;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = lang === "ta" ? "ta-IN" : "en-IN";
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
  return true;
}
