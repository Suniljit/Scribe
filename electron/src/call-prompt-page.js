const byId = (id) => document.getElementById(id);

const params = new URLSearchParams(location.search);

function showMessage(title, detail) {
  byId("title").textContent = title;
  byId("detail").textContent = detail;
  byId("actions").style.display = "none";
}

if (params.get("state") === "stopped") {
  showMessage("Recording stopped", `The ${params.get("app")} call ended.`);
} else {
  byId("title").textContent = `${params.get("app")} call started`;
}

byId("dismiss").addEventListener("click", () => window.callPrompt.answer("dismiss"));
byId("record").addEventListener("click", () => {
  byId("record").disabled = true;
  byId("dismiss").disabled = true;
  byId("record").textContent = "Starting…";
  window.callPrompt.answer("record");
});

window.callPrompt.onRecording(() => showMessage("Recording", "It stops when the call ends."));
