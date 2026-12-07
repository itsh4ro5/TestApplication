export function safeExternalUrl(rawUrl?: string | null): string | null {
  if (!rawUrl) return null;
  const trimmed = rawUrl.trim();
  if (/^https?:\/\/[^\s]+$/i.test(trimmed)) {
    return trimmed;
  }
  return null;
}

export function categoryLabel(category: string): string {
  switch (category) {
    case "latest_job":
      return "Latest Job";
    case "admit_card":
      return "Admit Card";
    case "result":
      return "Result";
    case "answer_key":
      return "Answer Key";
    default:
      return "Update";
  }
}
