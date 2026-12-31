import { api } from "@/lib/api";

export interface DownloadOption {
  label: string;
  hint: string;
  recommended?: boolean;
  filename: string;
  load: () => Promise<Response>;
}

export function transcriptExports(id: string, name: string): DownloadOption[] {
  const load = (format: Parameters<typeof api.exportTranscript>[1]) => () => api.exportTranscript(id, format);
  return [
    { label: "Plain text (.txt)", hint: "Every word, with times", recommended: true, filename: `${name} - transcript.txt`, load: load("txt") },
    { label: "Clean text for AI (.txt)", hint: "Shorter, to paste into ChatGPT or similar", filename: `${name} - clean transcript.txt`, load: load("clean") },
    { label: "Word (.docx)", hint: "For sharing and editing", filename: `${name} - transcript.docx`, load: load("docx") },
    { label: "Subtitles (.srt)", hint: "For most video players and editors", filename: `${name}.srt`, load: load("srt") },
    { label: "Web subtitles (.vtt)", hint: "For video on web pages", filename: `${name}.vtt`, load: load("vtt") },
  ];
}

export function summaryExports(id: string, name: string): DownloadOption[] {
  const load = (format: Parameters<typeof api.exportSummary>[1]) => () => api.exportSummary(id, format);
  return [
    { label: "Word (.docx)", hint: "Best for sharing and editing", recommended: true, filename: `${name} - summary.docx`, load: load("docx") },
    { label: "Markdown (.md)", hint: "For Notion, Obsidian or GitHub", filename: `${name} - summary.md`, load: load("md") },
    { label: "Plain text (.txt)", hint: "Opens anywhere", filename: `${name} - summary.txt`, load: load("txt") },
  ];
}

// Fetched first, not linked to: the backend is another origin, where the browser
// ignores a link's file name and would replace the app with any error page.
export async function download({ load, filename }: DownloadOption) {
  const url = URL.createObjectURL(await (await load()).blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  // Not at once, because the download may not have started reading it yet.
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
