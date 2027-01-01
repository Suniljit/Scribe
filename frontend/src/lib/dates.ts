/** "Today", "Yesterday" or the date, in the user's time zone. */
export function formatDay(iso: string): string {
  const day = new Date(iso);
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);
  if (day.toDateString() === today.toDateString()) return "Today";
  if (day.toDateString() === yesterday.toDateString()) return "Yesterday";
  return day.toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: day.getFullYear() === today.getFullYear() ? undefined : "numeric",
  });
}

export function formatTimeOfDay(iso: string): string {
  return new Date(iso).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

/** How a meeting's date reads everywhere: "Today, 5:31 pm". */
export function formatDayTime(iso: string): string {
  return `${formatDay(iso)}, ${formatTimeOfDay(iso)}`;
}

export function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  if (minutes < 1) return "Under 1 min";
  if (minutes < 60) return `${minutes} min`;
  return minutes % 60 === 0 ? `${minutes / 60} h` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

// A date alone, like "2027-01-08", is read as UTC unless a time is added.
const localDay = (date: string) => new Date(`${date}T00:00`);

/** A due date: "Today", "Tomorrow", or like "Fri, Jan 8". */
export function formatDue(date: string): string {
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  if (localDay(date).toDateString() === tomorrow.toDateString()) return "Tomorrow";
  return formatDay(localDay(date).toISOString());
}

/** Whether a day is before today. */
export function isPast(date: string): boolean {
  return localDay(date) < new Date(new Date().setHours(0, 0, 0, 0));
}
