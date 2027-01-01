const byId = (id) => document.getElementById(id);

const params = new URLSearchParams(location.search);

function showMessage(title, detail) {
  byId("title").textContent = title;
  byId("detail").textContent = detail;
  byId("actions").style.display = "none";
}

const quiet = params.get("state") === "quiet";

if (quiet) {
  byId("title").textContent = "Still recording?";
  byId("detail").textContent = `No sound for ${params.get("minutes")} minutes.`;
  byId("dismiss").textContent = "Keep recording";
  byId("record").textContent = "Stop";
} else if (params.get("state") === "stopped") {
  showMessage("Recording stopped", `The ${params.get("app")} call ended.`);
} else {
  byId("title").textContent = `${params.get("app")} call started`;
}

byId("dismiss").addEventListener("click", () => window.callPrompt.answer("dismiss"));
byId("record").addEventListener("click", () => {
  byId("record").disabled = true;
  byId("dismiss").disabled = true;
  byId("record").textContent = quiet ? "Stopping…" : "Starting…";
  window.callPrompt.answer(quiet ? "stop" : "record", byId("project").value || null);
});

// Optional: Record works straight away, and leaves the meeting unassigned.
window.callPrompt.onProjects((projects) => {
  if (projects.length === 0 || byId("record").disabled) return;
  byId("project").append(...projects.map((project) => new Option(project.name, project.id)));
  byId("project").hidden = false;
});

window.callPrompt.onRecording(() => showMessage("Recording", "It stops when the call ends."));
