import { useEffect, useState } from "react";
import { Combobox } from "@base-ui/react/combobox";
import { CheckIcon, ChevronDownIcon } from "lucide-react";
import { api, type ModelChoice, type SummaryProvider, type SummarySettings } from "@/lib/api";

/** A searchable drop-down of the models a provider offers. */
export function ModelPicker({
  provider,
  info,
  onSelect,
}: {
  provider: SummaryProvider;
  /** A new object each time settings are saved, which is when the list can change. */
  info: SummarySettings["providers"][SummaryProvider];
  onSelect: (model: string) => void;
}) {
  const [list, setList] = useState<{ models: ModelChoice[]; error: string | null } | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .listSummaryModels(provider)
      .then((models) => {
        if (!cancelled) setList({ models, error: null });
      })
      .catch((e: Error) => {
        if (!cancelled) setList({ models: [], error: e.message });
      });
    return () => {
      cancelled = true;
    };
  }, [provider, info]);

  // The default and the saved model can always be chosen, listed or not.
  const models = [...(list?.models ?? [])];
  for (const id of [info.default_model, info.model]) {
    if (!models.some((m) => m.id === id)) models.unshift({ id, name: id });
  }
  const selected = models.find((m) => m.id === info.model) ?? null;

  // With nothing to choose between, the name is enough.
  if (provider === "local" && models.length === 1) {
    return (
      <div className="flex items-center justify-between gap-4 py-2 text-sm">
        <span>Model</span>
        <span className="text-muted-foreground">{models[0].name}</span>
      </div>
    );
  }

  return (
    <div className="py-2">
      <div className="flex items-center justify-between gap-4">
        <span id="summary-model-label" className="text-sm">
          Model
        </span>
        <Combobox.Root
          items={models}
          value={selected}
          onValueChange={(model: ModelChoice | null) => {
            if (model && model.id !== info.model) onSelect(model.id);
          }}
          itemToStringLabel={(m: ModelChoice) => m.name}
          isItemEqualToValue={(a: ModelChoice, b: ModelChoice) => a.id === b.id}
          filter={(m: ModelChoice, query: string) =>
            `${m.name} ${m.id}`.toLowerCase().includes(query.trim().toLowerCase())
          }
        >
          <Combobox.Trigger
            aria-labelledby="summary-model-label"
            className="flex h-8 w-72 items-center justify-between gap-1.5 rounded-lg border border-input bg-transparent pr-2 pl-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30 dark:hover:bg-input/50"
          >
            <span className="truncate">{selected?.name}</span>
            <ChevronDownIcon className="size-4 shrink-0 text-muted-foreground" />
          </Combobox.Trigger>
          <Combobox.Portal>
            <Combobox.Positioner sideOffset={4} align="end" className="isolate z-50">
              <Combobox.Popup className="flex max-h-[min(20rem,var(--available-height))] w-80 flex-col rounded-lg bg-popover text-popover-foreground shadow-md ring-1 ring-foreground/10">
                <Combobox.Input
                  aria-label="Search models"
                  placeholder="Search models"
                  spellCheck={false}
                  className="border-b border-hairline bg-transparent px-2.5 py-2 text-sm outline-none placeholder:text-muted-foreground"
                />
                <Combobox.Empty>
                  <p className="px-2.5 py-2 text-sm text-muted-foreground">No model matches.</p>
                </Combobox.Empty>
                <Combobox.List className="overflow-y-auto p-1 data-empty:p-0">
                  {(m: ModelChoice) => (
                    <Combobox.Item
                      key={m.id}
                      value={m}
                      className="flex cursor-default items-center gap-2 rounded-md py-1 pr-2 pl-1.5 text-sm outline-hidden select-none data-highlighted:bg-accent data-highlighted:text-accent-foreground"
                    >
                      <span className="flex-1 break-all">{m.name}</span>
                      <Combobox.ItemIndicator>
                        <CheckIcon className="size-4" />
                      </Combobox.ItemIndicator>
                    </Combobox.Item>
                  )}
                </Combobox.List>
              </Combobox.Popup>
            </Combobox.Positioner>
          </Combobox.Portal>
        </Combobox.Root>
      </div>
      {!list && <p className="mt-1 text-xs text-muted-foreground">Loading models…</p>}
      {list?.error && <p className="mt-1 text-xs text-muted-foreground">{list.error}</p>}
    </div>
  );
}
