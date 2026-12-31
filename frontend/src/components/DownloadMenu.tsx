import { useState } from "react";
import { ChevronDown, Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { download, type DownloadOption } from "@/lib/exports";

interface Props {
  options: DownloadOption[];
  size?: "sm" | "default";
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
