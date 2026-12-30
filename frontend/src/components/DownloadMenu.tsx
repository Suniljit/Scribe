import { useState } from "react";
import { ChevronDown, Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

interface DownloadOption {
  label: string;
  hint: string;
  recommended?: boolean;
  filename: string;
  load: () => Promise<Response>;
}

interface Props {
  options: DownloadOption[];
  size?: "sm" | "default";
}

// Fetched first, not linked to: the backend is another origin, where the browser
// ignores a link's file name and would replace the app with any error page.
async function download({ load, filename }: DownloadOption) {
  const url = URL.createObjectURL(await (await load()).blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  // Not at once, because the download may not have started reading it yet.
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export function DownloadMenu({ options, size = "default" }: Props) {
  const [error, setError] = useState<string | null>(null);

  const choose = (option: DownloadOption) => {
    setError(null);
    download(option).catch((e: Error) => setError(e.message));
  };

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger render={<Button variant="outline" size={size} />}>
          <Download className="size-4" />
          Download
          <ChevronDown className="size-4" />
        </DropdownMenuTrigger>
        <DropdownMenuContent className="w-72">
          {options.map((option) => (
            <DropdownMenuItem key={option.label} onClick={() => choose(option)}>
              <span className="flex min-w-0 flex-1 flex-col">
                <span>{option.label}</span>
                <span className="text-xs text-muted-foreground">{option.hint}</span>
              </span>
              {option.recommended && <span className="text-xs font-semibold text-brand">Recommended</span>}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
      {error && (
        <p role="alert" className="self-center text-sm text-destructive">
          Download failed: {error}
        </p>
      )}
    </>
  );
}
