import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

interface Section {
  id: string;
  title: string;
}

const sectionElementId = (id: string) => `settings-${id}`;

export function SettingsSection({ id, title, children }: Section & { children: React.ReactNode }) {
  const headingId = `${sectionElementId(id)}-heading`;
  return (
    // The margin keeps a heading clear of the list when it sits above the page.
    <section id={sectionElementId(id)} aria-labelledby={headingId} className="flex scroll-mt-24 flex-col gap-3 @2xl:scroll-mt-0">
      <h2 id={headingId} className="text-base font-semibold">
        {title}
      </h2>
      {children}
    </section>
  );
}

/** The sections of the page, marking the one being read. Choosing one scrolls to it. */
export function SettingsNav({ sections }: { sections: readonly Section[] }) {
  const ref = useRef<HTMLElement>(null);
  const [active, setActive] = useState(sections[0].id);
  // The last sections can be too short to reach the top, so a chosen one stays
  // marked until the user scrolls for themselves.
  const chosenRef = useRef(false);

  useEffect(() => {
    let scroller = ref.current?.parentElement ?? null;
    while (scroller && !/auto|scroll/.test(getComputedStyle(scroller).overflowY)) scroller = scroller.parentElement;
    if (!scroller) return;
    const box = scroller;

    const update = () => {
      if (chosenRef.current) return;
      const line = box.getBoundingClientRect().top + 96;
      const atEnd = box.scrollTop > 0 && box.scrollTop + box.clientHeight >= box.scrollHeight - 2;
      const passed = sections.filter((s) => {
        const top = document.getElementById(sectionElementId(s.id))?.getBoundingClientRect().top;
        return top !== undefined && top <= line;
      });
      setActive((atEnd ? sections[sections.length - 1] : (passed[passed.length - 1] ?? sections[0])).id);
    };
    const release = () => {
      chosenRef.current = false;
    };
    const inputs = ["wheel", "touchmove", "pointerdown", "keydown"];
    inputs.forEach((type) => box.addEventListener(type, release, { passive: true }));
    box.addEventListener("scroll", update, { passive: true });
    return () => {
      inputs.forEach((type) => box.removeEventListener(type, release));
      box.removeEventListener("scroll", update);
    };
  }, [sections]);

  return (
    <nav
      ref={ref}
      aria-label="Settings sections"
      className="sticky -top-6 z-10 flex shrink-0 flex-wrap gap-1 self-stretch bg-background py-2 @2xl:top-0 @2xl:w-40 @2xl:flex-col @2xl:flex-nowrap @2xl:self-start @2xl:bg-transparent @2xl:py-0"
    >
      {sections.map((s) => (
        <button
          key={s.id}
          type="button"
          aria-current={active === s.id ? "true" : undefined}
          className={cn(
            "rounded-lg px-3 py-1.5 text-left text-sm",
            active === s.id ? "bg-brand-soft font-semibold text-brand" : "text-muted-foreground hover:bg-hairline",
          )}
          onClick={() => {
            chosenRef.current = true;
            setActive(s.id);
            document.getElementById(sectionElementId(s.id))?.scrollIntoView();
          }}
        >
          {s.title}
        </button>
      ))}
    </nav>
  );
}
