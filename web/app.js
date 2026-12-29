"use strict";
const el = id => document.getElementById(id);
const token = document.querySelector('meta[name="mako"]').content;
const terminal = ["Saved", "Failed", "Cancelled"];
const rows = new Map();
let serial = 0, displayed = 0, pending = false;
function warn(text) {
  el("error").textContent = text;
  el("error").hidden = !text;
}
function render(data) {
  el("location").textContent = data.folder.split(/[\\/]/).slice(-2).join(" / ");
  el("location").title = data.folder;
  el("count").textContent = data.jobs.length;
  el("empty").hidden = data.jobs.length > 0;
  el("clear").hidden = !data.jobs.some(j => terminal.includes(j.state));
  for (const [key, row] of rows) {
    if (!data.jobs.some(j => j.id === key)) { row.remove(); rows.delete(key); }
  }
  for (const job of data.jobs) {
    if (!rows.has(job.id)) {
      const node = el("row").content.firstElementChild.cloneNode(true);
      rows.set(job.id, node);
      el("jobs").append(node);
    }
    const row = rows.get(job.id);
    row.dataset.state = job.state;
    const done = terminal.includes(job.state);
    const btn = row.querySelector("button");
    btn.hidden = job.state === "Saved" || job.state === "Cancelling";
    btn.textContent = done ? "Retry" : "Cancel";
    btn.onclick = () => request(done ? "retry" : "cancel", {id: job.id});
    row.querySelector("h3").textContent = job.title;
    const meta = [job.site, job.tool, job.state].filter(Boolean);
    if (job.state === "Saved") {
      if (job.height) meta.push(job.height + "p");
      meta.push((job.size / 1e6).toFixed(1) + " MB", job.audio ? "Audio included" : "Video only");
    } else if (job.state === "Downloading") {
      if (job.part) meta.push(job.part);
      if (job.percent != null) meta.push(job.percent + "%");
      if (job.speed) meta.push(job.speed);
    } else if (job.error) meta.push(job.error);
    row.querySelector("p").textContent = meta.join(" · ");
    const bar = row.querySelector("progress");
    bar.hidden = done;
    bar.setAttribute("aria-label", job.title);
    if (job.percent == null) bar.removeAttribute("value");
    else bar.value = job.percent;
  }
}
async function request(action, body = {}) {
  const n = ++serial;
  if (action !== "list") warn("");
  try {
    const res = await fetch("/api/" + action, {
      method: "POST", headers: {"Content-Type":"application/json", "X-Mako":token},
      body: JSON.stringify(body)
    });
    const data = await res.json();
    if (!res.ok) {warn(data.error); return false;}
    el("status").textContent = "Running locally";
    el("status").className = "";
    if (n > displayed) { displayed = n; render(data); }
    return true;
  } catch {
    el("status").textContent = "Disconnected · Restart the launcher";
    el("status").className = "off";
    return false;
  }
}
function refreshEngine() {
  const raw = el("url").value.trim();
  let host = "";
  try {host = new URL(raw.includes("://") ? raw : "https://" + raw).hostname;} catch {}
  el("youtube").hidden = !/^(?:(?:www|m|music)\.)?(?:youtube\.com|youtu\.be|youtube-nocookie\.com)$/.test(host);
  const hints = {"auto":"Try yt-dlp first, then PyTubeFix if needed.",
                 "yt-dlp":"Use yt-dlp only for this link.",
                 "pytubefix":"Use PyTubeFix only for this link."};
  el("engineInfo").textContent = hints[el("form").elements.mode.value];
}
el("form").onchange = refreshEngine;
refreshEngine();
el("form").onsubmit = async e => {
  e.preventDefault();
  if (pending) return;
  pending = true;
  el("save").disabled = true;
  const url = el("url").value;
  const ok = await request("add", {url, quality:el("quality").value, audio:el("audio").checked, mode:el("youtube").hidden ? "auto" : el("form").elements.mode.value});
  if (ok && el("url").value === url) {
    el("url").value = "";
    el("form").elements.mode.value = "auto";
    refreshEngine();
  }
  el("save").disabled = false;
  pending = false;
  el("url").focus();
};
el("clear").onclick = () => request("clear");
el("folderBtn").onclick = () => request("folder");
el("url").oninput = () => {warn(""); refreshEngine();};
el("pasteBtn").onclick = async () => {
  try {el("url").value = (await navigator.clipboard.readText()).trim(); warn(""); refreshEngine();}
  catch {warn("Clipboard unavailable. Paste the URL directly into the field.");}
  el("url").focus();
};
async function refresh() {
  await request("list");
  setTimeout(refresh, document.hidden ? 3000 : 850);
}
refresh();
