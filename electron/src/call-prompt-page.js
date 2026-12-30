const byId = (id) => document.getElementById(id);

byId("title").textContent = `${new URLSearchParams(location.search).get("app")} call started`;

byId("dismiss").addEventListener("click", () => window.callPrompt.answer("dismiss"));
byId("record").addEventListener("click", () => {
  byId("record").disabled = true;
  byId("dismiss").disabled = true;
  byId("record").textContent = "Starting…";
  window.callPrompt.answer("record");
});

window.callPrompt.onRecording(() => {
  byId("title").textContent = "Recording";
  byId("detail").textContent = "Stop it from the Scribe window.";
  byId("actions").style.display = "none";
});
