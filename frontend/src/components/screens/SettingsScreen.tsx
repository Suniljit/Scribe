import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { AboutCard } from "@/components/AboutCard";
import { BackupCard } from "@/components/BackupCard";
import { CreditsCard } from "@/components/CreditsCard";
import { SavedVoicesCard } from "@/components/SavedVoicesCard";
import { SettingsNav, SettingsSection } from "@/components/settings/SettingsNav";
import { OpenAtLoginCard } from "@/components/OpenAtLoginCard";
import { StorageCard } from "@/components/StorageCard";
import { SummarySettingsCard } from "@/components/SummarySettingsCard";
import { VocabularyCard } from "@/components/VocabularyCard";
import { AUDIO_RETENTION_OPTIONS, MARK_SHORTCUTS, NOTE_SHORTCUTS, QUIET_REMINDER_OPTIONS, type Settings } from "@/lib/settings";
import type { CaptureMode } from "@/lib/capture";

interface Props {
  settings: Settings;
  onUpdate: (patch: Partial<Settings>) => void;
  captureMode: CaptureMode;
  onOpenSetupGuide: () => void;
  /** Call after audio is deleted here, so that meetings stop offering it. */
  onAudioDeleted: () => void;
}

const SECTIONS = [
  { id: "recording", title: "Recording" },
  { id: "transcription", title: "Transcription" },
  { id: "summaries", title: "Summaries" },
  { id: "speakers", title: "Speakers" },
  { id: "storage", title: "Storage and backup" },
  { id: "about", title: "Help and about" },
] as const;

export function SettingsScreen({ settings, onUpdate, captureMode, onOpenSetupGuide, onAudioDeleted }: Props) {
  // Bumped when a model is removed, so the cards above look again.
  const [removals, setRemovals] = useState(0);

  const setAudioRetention = (days: number) => {
    const current = settings.audioRetentionDays;
    // Asks only when the change deletes more than before.
    const deletesMore = days > 0 && (current === 0 || days < current);
    const warning = `Delete audio older than ${days} days? It is deleted now, and each recording's audio once it reaches that age. Deleted audio can't be recovered.`;
    if (deletesMore && !window.confirm(warning)) return;
    onUpdate({ audioRetentionDays: days });
  };

  return (
    <div className="@container flex flex-col gap-4">
      <h1 className="text-xl font-bold">Settings</h1>

      <div className="flex flex-col gap-4 @2xl:flex-row @2xl:gap-6">
        <SettingsNav sections={SECTIONS} />

        <div className="flex min-w-0 flex-1 flex-col gap-8">
          <SettingsSection {...SECTIONS[0]}>
          {captureMode === "coreaudio-manual" && (
            <p className="text-sm text-muted-foreground">Choose your microphone when you start a recording.</p>
          )}

          {captureMode === "electron-loopback" && <OpenAtLoginCard />}

          {captureMode === "electron-loopback" && (
            <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
              <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Calls</p>
              <div className="flex items-center justify-between gap-4 py-2">
                <div>
                  <p id="call-prompt-label" className="text-sm">
                    Ask to record when a call starts
                  </p>
                  <p className="text-xs text-muted-foreground">
                    For the Teams, Slack and Zoom apps, while Scribe is open. Recording stops when the call ends. Needs macOS
                    14.2 or later.
                  </p>
                </div>
                <Switch
                  aria-labelledby="call-prompt-label"
                  checked={settings.callPrompt}
                  onCheckedChange={(checked) => onUpdate({ callPrompt: checked })}
                />
              </div>
            </div>
          )}

          {captureMode !== "coreaudio-manual" && (
            <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
              <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Forgotten recordings</p>
              <div className="flex items-center justify-between gap-4 py-2">
                <div>
                  <p id="quiet-reminder-label" className="text-sm">
                    Ask “Still recording?” after silence
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Reminds you if you and the call have both been quiet. It never stops the recording by itself.
                  </p>
                </div>
                <Select
                  value={String(settings.quietReminderMinutes)}
                  onValueChange={(v) => onUpdate({ quietReminderMinutes: Number(v) })}
                >
                  <SelectTrigger aria-labelledby="quiet-reminder-label" className="w-64">
                    <SelectValue>{QUIET_REMINDER_OPTIONS[settings.quietReminderMinutes]}</SelectValue>
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(QUIET_REMINDER_OPTIONS).map(([minutes, label]) => (
                      <SelectItem key={minutes} value={minutes}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
          )}

          {captureMode === "electron-loopback" && (
            <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
              <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Shortcuts while recording</p>
              <div className="flex items-center justify-between gap-4 py-2">
                <div>
                  <p id="mark-shortcut-label" className="text-sm">
                    Shortcut to mark a moment
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Works from any app, only while Scribe is recording. Change it if it clashes with another shortcut.
                  </p>
                </div>
                <Select value={settings.markShortcut} onValueChange={(v) => onUpdate({ markShortcut: v as string })}>
                  <SelectTrigger aria-labelledby="mark-shortcut-label" className="w-64">
                    <SelectValue>{MARK_SHORTCUTS[settings.markShortcut]}</SelectValue>
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(MARK_SHORTCUTS).map(([key, label]) => (
                      <SelectItem key={key} value={key}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="flex items-center justify-between gap-4 py-2">
                <div>
                  <p id="note-shortcut-label" className="text-sm">
                    Shortcut to write a note
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Opens a small notes box over your call. Press it again, or Escape, to close it.
                  </p>
                </div>
                <Select value={settings.noteShortcut} onValueChange={(v) => onUpdate({ noteShortcut: v as string })}>
                  <SelectTrigger aria-labelledby="note-shortcut-label" className="w-64">
                    <SelectValue>{NOTE_SHORTCUTS[settings.noteShortcut]}</SelectValue>
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(NOTE_SHORTCUTS).map(([key, label]) => (
                      <SelectItem key={key} value={key}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
          )}
          </SettingsSection>

          <SettingsSection {...SECTIONS[1]}>
          <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
            <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Live transcription</p>
            <label className="flex items-center justify-between gap-4 py-2">
              <span>
                <span className="block text-sm">Real-time transcription</span>
                <span className="block text-xs text-muted-foreground">
                  Transcribe while you record. When off, click Transcribe after the meeting. Applies to
                  new recordings.
                </span>
              </span>
              <Switch
                checked={settings.liveTranscription}
                onCheckedChange={(checked) => onUpdate({ liveTranscription: checked })}
              />
            </label>
          </div>

          <VocabularyCard />
          </SettingsSection>

          <SettingsSection {...SECTIONS[2]}>
          <SummarySettingsCard key={removals} />
          </SettingsSection>

          <SettingsSection {...SECTIONS[3]}>
          <SavedVoicesCard />
          </SettingsSection>

          <SettingsSection {...SECTIONS[4]}>
          <StorageCard onModelRemoved={() => setRemovals((n) => n + 1)} onAudioDeleted={onAudioDeleted} />

          <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
            <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Old audio</p>
            <div className="flex items-center justify-between gap-4 py-2">
              <div>
                <p id="audio-retention-label" className="text-sm">
                  Delete old audio automatically
                </p>
                <p className="text-xs text-muted-foreground">
                  Transcripts, summaries and notes are kept, and so is the audio of recordings you haven't transcribed. Runs
                  while Scribe is open.
                </p>
              </div>
              <Select value={String(settings.audioRetentionDays)} onValueChange={(v) => setAudioRetention(Number(v))}>
                <SelectTrigger aria-labelledby="audio-retention-label" className="w-56 shrink-0">
                  <SelectValue>{AUDIO_RETENTION_OPTIONS[settings.audioRetentionDays]}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(AUDIO_RETENTION_OPTIONS).map(([days, label]) => (
                    <SelectItem key={days} value={days}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          <BackupCard />
          </SettingsSection>

          <SettingsSection {...SECTIONS[5]}>
          <div className="flex items-center justify-between gap-4 rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
            <div>
              <p className="text-sm">Setup guide</p>
              <p className="text-xs text-muted-foreground">Check the microphone and call audio, and download the models.</p>
            </div>
            <Button size="sm" variant="outline" onClick={onOpenSetupGuide}>
              Open
            </Button>
          </div>

          <AboutCard />

          <CreditsCard />
          </SettingsSection>
        </div>
      </div>
    </div>
  );
}
