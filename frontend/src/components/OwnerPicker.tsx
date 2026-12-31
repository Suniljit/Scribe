import { useContext, useState } from "react";
import { Check, ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { api, type TodoPeople } from "@/lib/api";
import { isUnnamed, OwnerContext } from "@/lib/owners";
import { cn } from "@/lib/utils";

interface Props {
  todo: { id: string; recording_id: string; task: string };
  /** Shown as the current one, which may be newer than the to-do's own. */
  owner: string | null;
}

/** A to-do's owner, as a button that lists who else it could be. */
export function OwnerPicker({ todo, owner }: Props) {
  const actions = useContext(OwnerContext);
  const [people, setPeople] = useState<TodoPeople | null>(null);
  // What a name is being typed for: this to-do's owner, or a speaker of the meeting.
  const [typing, setTyping] = useState<{ speaker: string | null; name: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const label = <span className={owner ? "font-semibold text-foreground" : "italic"}>{owner ?? "No owner"}</span>;
  if (!actions) return label;

  const load = (open: boolean) => {
    if (!open) return;
    setError(null);
    api
      .getTodoPeople(todo.recording_id)
      .then(setPeople)
      .catch((e) => setError(`Couldn't list people. ${e instanceof Error ? e.message : e}`));
  };

  const save = async (change: () => Promise<void>) => {
    setSaving(true);
    setError(null);
    try {
      await change();
      setTyping(null);
    } catch (e) {
      setError(`That didn't work. ${e instanceof Error ? e.message : e}`);
    }
    setSaving(false);
  };
  const choose = (name: string | null) => void save(() => actions.setOwner(todo.id, name));

  const submit = () => {
    const name = typing?.name.trim();
    if (!typing || !name || saving) return;
    const { speaker } = typing;
    void save(() => (speaker ? actions.nameSpeaker(todo.recording_id, speaker, name) : actions.setOwner(todo.id, name)));
  };

  const option = (name: string | null, detail?: string) => (
    <DropdownMenuItem key={name ?? ""} onClick={() => choose(name)} className="items-start">
      <Check className={cn("mt-0.5", name !== owner && "invisible")} />
      <span className="min-w-0 flex-1">
        {name ?? "No owner"}
        {detail && <span className="block truncate text-xs text-muted-foreground">“{detail}”</span>}
      </span>
    </DropdownMenuItem>
  );

  return (
    <>
      <DropdownMenu onOpenChange={load}>
        <DropdownMenuTrigger
          disabled={saving}
          title="Change who owns this"
          aria-label={`Owner of ${todo.task}: ${owner ?? "no owner"}`}
          className="inline-flex items-center gap-0.5 rounded outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
        >
          {label}
          <ChevronDown className="size-3" />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-64">
          {!!people?.speakers.length && (
            <DropdownMenuGroup>
              <DropdownMenuLabel>In this meeting</DropdownMenuLabel>
              {people.speakers.map((s) => option(s.label, s.line))}
            </DropdownMenuGroup>
          )}
          {!!people?.names.length && (
            <DropdownMenuGroup>
              <DropdownMenuLabel>Also in this project</DropdownMenuLabel>
              {people.names.map((name) => option(name))}
            </DropdownMenuGroup>
          )}
          <DropdownMenuSeparator />
          {option(null)}
          <DropdownMenuItem onClick={() => setTyping({ speaker: null, name: "" })}>
            <span className="pl-5.5">Someone else…</span>
          </DropdownMenuItem>
          {isUnnamed(owner) && people?.speakers.some((s) => s.label === owner) && (
            <DropdownMenuItem onClick={() => setTyping({ speaker: owner, name: "" })}>
              <span className="pl-5.5">Name {owner}…</span>
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      {error && !typing && (
        <span role="alert" className="ml-1 text-destructive">
          {error}
        </span>
      )}

      <Dialog open={typing !== null} onOpenChange={(open) => !open && setTyping(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{typing?.speaker ? `Who is ${typing.speaker}?` : "Who will do it?"}</DialogTitle>
            <DialogDescription>
              {typing?.speaker
                ? "The name replaces the label on all of their lines and to-dos in this meeting."
                : todo.task}
            </DialogDescription>
          </DialogHeader>
          <Input
            autoFocus
            aria-label="Name"
            placeholder="Name"
            value={typing?.name ?? ""}
            disabled={saving}
            onChange={(e) => typing && setTyping({ ...typing, name: e.target.value })}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.nativeEvent.isComposing) submit();
            }}
          />
          {error && (
            <p role="alert" className="text-xs text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button variant="ghost" onClick={() => setTyping(null)} disabled={saving}>
              Cancel
            </Button>
            <Button onClick={submit} disabled={saving || !typing?.name.trim()}>
              Save
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
