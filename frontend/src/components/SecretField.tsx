import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { KeySource } from "@/lib/api";

/** A write-only key. `onSave` gets an empty string to forget the saved one. */
export function SecretField({
  id,
  label,
  source,
  onSave,
}: {
  id: string;
  label: string;
  source: KeySource | null;
  onSave: (value: string) => void;
}) {
  const [value, setValue] = useState("");

  return (
    <form
      className="py-2"
      onSubmit={(e) => {
        e.preventDefault();
        onSave(value.trim());
        setValue("");
      }}
    >
      <div className="flex items-center justify-between gap-4">
        <label htmlFor={id} className="text-sm">
          {label}
        </label>
        {source === "saved" ? (
          <span className="flex items-center gap-2 text-sm text-muted-foreground">
            Saved
            <Button type="button" variant="outline" size="sm" onClick={() => onSave("")}>
              Remove
            </Button>
          </span>
        ) : (
          <span className="flex w-56 items-center gap-2">
            <Input
              id={id}
              type="password"
              autoComplete="off"
              value={value}
              onChange={(e) => setValue(e.target.value)}
            />
            <Button type="submit" size="sm" disabled={!value.trim()}>
              Save
            </Button>
          </span>
        )}
      </div>
      {source === "environment" && (
        <p className="mt-1 text-xs text-muted-foreground">
          Using the one from this computer's environment variables. One saved here is used instead.
        </p>
      )}
    </form>
  );
}
