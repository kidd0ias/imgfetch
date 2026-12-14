const htmlEl = document.documentElement;
const themeToggle = document.getElementById("theme-toggle");
const themeLabel = document.getElementById("theme-label");
const iconSun = document.getElementById("icon-sun");
const iconMoon = document.getElementById("icon-moon");

const form = document.getElementById("firmware-form");
const urlInput = document.getElementById("firmware-url");
const inspectBtn = document.getElementById("inspect-btn");

const romCard = document.getElementById("rom-card");
const romLogo = document.getElementById("rom-logo");
const romFallbackIcon = document.getElementById("rom-fallback-icon");
const romCompany = document.getElementById("rom-company");
const romBadge = document.getElementById("rom-badge");
const romArchiveName = document.getElementById("rom-archive-name");
const romSize = document.getElementById("rom-size");

const devCodename = document.getElementById("dev-codename");
const devBuild = document.getElementById("dev-build");
const devFormat = document.getElementById("dev-format");
const devEntries = document.getElementById("dev-entries");

const downloadReadyCard = document.getElementById("download-ready-card");
const downloadTitle = document.getElementById("download-title");
const downloadLink = document.getElementById("download-link");
const ttlCountdown = document.getElementById("ttl-countdown");

const partitionCount = document.getElementById("partition-count");
const partitionGrid = document.getElementById("partition-grid");
const searchRow = document.getElementById("search-row");
const partitionSearch = document.getElementById("partition-search");

const selectModeBtn = document.getElementById("select-mode-btn");
const selectCommonBtn = document.getElementById("select-common-btn");
const selectAllBtn = document.getElementById("select-all-btn");
const deselectAllBtn = document.getElementById("deselect-all-btn");
const batchBar = document.getElementById("batch-bar");
const selectedCounter = document.getElementById("selected-counter");
const clearSelectionBtn = document.getElementById("clear-selection-btn");
const extractSelectedBtn = document.getElementById("extract-selected-btn");

const historyList = document.getElementById("history-list");
const historyCount = document.getElementById("history-count");
const clearHistoryBtn = document.getElementById("clear-history-btn");

const capacityPreviewBtn = document.getElementById("capacity-preview-btn");
const capacityModal = document.getElementById("capacity-modal");
const closeModalBtn = document.getElementById("close-modal-btn");
const toastContainer = document.getElementById("toast-container");

const HISTORY_STORAGE_KEY = "imgfetch-history-v1";

let currentUrl = "";
let allPartitions = [];
let selectMode = false;
let selectedSet = new Set();
let ttlInterval = null;

let activeJobId = null;
let activePollTimer = null;
let activeExtractController = null;
let lastRequestedPartitions = [];
let lastJobSnapshot = null;

function dismissToast(toast) {
  if (!toast || toast.dataset.closing === "1") return;
  toast.dataset.closing = "1";
  toast.style.opacity = "0";
  toast.style.transform = "translateY(6px)";
  toast.style.transition = "opacity 0.18s ease, transform 0.18s ease";
  setTimeout(() => toast.remove(), 190);
}

function showToast(message, type = "info", duration = 3400) {
  if (!toastContainer) return;
  const toast = document.createElement("div");
  toast.className = `toast${type === "error" ? " toast-error" : type === "warn" ? " toast-warn" : ""}`;

  const text = document.createElement("span");
  text.textContent = message;

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "toast-close";
  closeBtn.setAttribute("aria-label", "Dismiss notification");
  closeBtn.textContent = "×";
  closeBtn.addEventListener("click", () => dismissToast(toast));

  toast.append(text, closeBtn);
  toastContainer.appendChild(toast);

  if (duration > 0) {
    setTimeout(() => dismissToast(toast), duration);
  }
}

function applyTheme(theme) {
  htmlEl.setAttribute("data-theme", theme);
  try {
    localStorage.setItem("imgfetch-theme", theme);
  } catch {}
  const isLight = theme === "light";
  if (themeLabel) themeLabel.textContent = isLight ? "Light" : "Dark";
  if (iconSun) iconSun.classList.toggle("hidden", !isLight);
  if (iconMoon) iconMoon.classList.toggle("hidden", isLight);
}

let initialTheme = "dark";
try {
  initialTheme = localStorage.getItem("imgfetch-theme") || "dark";
} catch {}
applyTheme(initialTheme);

if (themeToggle) {
  themeToggle.addEventListener("click", () => {
    const next = htmlEl.getAttribute("data-theme") === "dark" ? "light" : "dark";
    applyTheme(next);
    showToast(`Switched to ${next} mode`);
  });
}

function formatBytes(bytes) {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let idx = 0;
  let val = bytes;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx += 1;
  }
  return `${val.toFixed(1)} ${units[idx]}`;
}

function loadHistory() {
  try {
    return JSON.parse(localStorage.getItem(HISTORY_STORAGE_KEY) || "[]");
  } catch {
    return [];
  }
}

function saveToHistory(entry) {
  try {
    const items = loadHistory().filter((x) => x.url !== entry.url);
    items.unshift(entry);
    localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(items.slice(0, 8)));
  } catch {}
  renderHistory();
}

function renderHistory() {
  if (!historyList) return;
  const items = loadHistory();
  if (historyCount) historyCount.textContent = `${items.length} saved`;
  historyList.innerHTML = "";

  if (items.length === 0) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "No firmware links inspected yet.";
    historyList.appendChild(empty);
    return;
  }

  items.forEach((item) => {
    const row = document.createElement("div");
    row.className = "history-item";

    const info = document.createElement("div");
    info.className = "history-info";

    const title = document.createElement("div");
    title.className = "history-title";
    title.textContent = `${item.company} — ${item.rom} (${item.archive_name})`;

    const urlText = document.createElement("div");
    urlText.className = "history-url";
    urlText.textContent = item.url;

    info.appendChild(title);
    info.appendChild(urlText);

    const action = document.createElement("span");
    action.className = "history-action";
    action.textContent = "Inspect";

    row.appendChild(info);
    row.appendChild(action);
    row.addEventListener("click", () => {
      if (urlInput) urlInput.value = item.url;
      runInspect(item.url);
    });
    historyList.appendChild(row);
  });
}

renderHistory();

if (clearHistoryBtn) {
  clearHistoryBtn.addEventListener("click", () => {
    try {
      localStorage.removeItem(HISTORY_STORAGE_KEY);
    } catch {}
    renderHistory();
    showToast("Cleared history");
  });
}

function startTtlTimer(seconds) {
  if (ttlInterval) clearInterval(ttlInterval);
  let remaining = seconds;
  const renderTick = () => {
    const mins = Math.floor(remaining / 60);
    const secs = remaining % 60;
    if (ttlCountdown) {
      ttlCountdown.textContent = `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
    }
    if (remaining <= 0) {
      clearInterval(ttlInterval);
      if (downloadReadyCard) downloadReadyCard.classList.add("hidden");
      showToast("Extracted file expired after 60 minutes.", "warn");
    }
    remaining -= 1;
  };
  renderTick();
  ttlInterval = setInterval(renderTick, 1000);
}

function toggleCapacityModal(show) {
  if (capacityModal) capacityModal.classList.toggle("hidden", !show);
}

function renderRomInfo(rom, archiveSize) {
  if (!romCard || !rom) return;
  romCard.classList.remove("hidden");
  if (romCompany) romCompany.textContent = rom.company || "Unknown Vendor";
  if (romBadge) romBadge.textContent = rom.rom || "Unknown ROM";
  if (romArchiveName) romArchiveName.textContent = rom.archive_name || "firmware.zip";
  if (romSize) romSize.textContent = formatBytes(archiveSize);

  const dev = rom.dev || {};
  if (devCodename) devCodename.textContent = dev.codename || "Not detected";
  if (devBuild) devBuild.textContent = dev.build_id || "Not detected";
  if (devFormat) devFormat.textContent = dev.package_type || "Archive";
  if (devEntries) devEntries.textContent = String(dev.archive_entries ?? 0);

  if (romLogo && romFallbackIcon) {
    if (rom.known && rom.logo_url) {
      romLogo.src = rom.logo_url;
      romLogo.classList.remove("hidden");
      romFallbackIcon.classList.add("hidden");
      romLogo.onerror = () => {
        romLogo.classList.add("hidden");
        romFallbackIcon.textContent = (rom.company || "?").slice(0, 1).toUpperCase();
        romFallbackIcon.classList.remove("hidden");
      };
    } else {
      romLogo.classList.add("hidden");
      romFallbackIcon.textContent = "?";
      romFallbackIcon.classList.remove("hidden");
    }
  }
}

function updateSelectionUi() {
  if (selectModeBtn) {
    selectModeBtn.classList.toggle("active", selectMode);
    selectModeBtn.setAttribute("aria-pressed", String(selectMode));
  }
  if (deselectAllBtn) deselectAllBtn.disabled = selectedSet.size === 0;
  if (selectedCounter) selectedCounter.textContent = `${selectedSet.size} selected`;
  if (batchBar) batchBar.classList.toggle("hidden", !selectMode || selectedSet.size === 0);
}

function renderPartitions() {
  if (!partitionGrid) return;
  const query = partitionSearch ? partitionSearch.value.trim().toLowerCase() : "";
  const filtered = allPartitions.filter((p) =>
    p.filename.toLowerCase().includes(query)
  );

  partitionGrid.innerHTML = "";
  if (filtered.length === 0) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "No partitions match your filter.";
    partitionGrid.appendChild(empty);
    return;
  }

  filtered.forEach((part) => {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "part-card";
    if (selectMode && selectedSet.has(part.name)) {
      card.classList.add("selected");
    }

    const top = document.createElement("div");
    top.className = "part-top";

    const nameSpan = document.createElement("span");
    nameSpan.className = "part-name";
    nameSpan.textContent = part.filename;
    top.appendChild(nameSpan);

    if (part.common) {
      const dot = document.createElement("span");
      dot.className = "common-dot";
      dot.title = "Commonly extracted partition";
      top.appendChild(dot);
    }

    const sizeSpan = document.createElement("span");
    sizeSpan.className = "part-size";
    sizeSpan.textContent = formatBytes(part.size_bytes);

    card.appendChild(top);
    card.appendChild(sizeSpan);

    card.addEventListener("click", () => {
      if (selectMode) {
        if (selectedSet.has(part.name)) {
          selectedSet.delete(part.name);
        } else {
          selectedSet.add(part.name);
        }
        renderPartitions();
        updateSelectionUi();
      } else {
        extractPartitions([part.name]);
      }
    });

    partitionGrid.appendChild(card);
  });
                   }

function renderJobProgress(job) {
  lastJobSnapshot = job;
  const panel = document.getElementById("job-progress-card");
  if (!panel) return;
  panel.classList.remove("hidden");
  panel.replaceChildren();

  const heading = document.createElement("div");
  heading.className = "job-heading";
  heading.textContent =
    job.status === "completed" ? "Extraction complete" :
    job.status === "failed" ? "Extraction failed" :
    job.status === "cancelled" ? "Extraction cancelled" :
    "Extracting firmware partitions";

  const detail = document.createElement("p");
  detail.className = "job-detail";
  detail.textContent = job.current_partition
    ? `${job.message || "Extracting"} · ${job.current_partition}.img`
    : (job.message || job.status);

  const track = document.createElement("div");
  track.className = "job-progress-track";
  const fill = document.createElement("div");
  fill.className = "job-progress-fill";
  fill.style.width = `${Math.max(0, Math.min(100, job.progress || 0))}%`;
  track.appendChild(fill);

  const percent = document.createElement("div");
  percent.className = "job-percent";
  percent.textContent = `${Math.round(job.progress || 0)}%`;

  panel.append(heading, detail, track, percent);

  if (["queued", "running"].includes(job.status)) {
    const actions = document.createElement("div");
    actions.className = "job-actions";

    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "btn-danger job-action";
    cancel.textContent = "Cancel extraction";
    cancel.addEventListener("click", cancelActiveJob);

    actions.appendChild(cancel);
    panel.appendChild(actions);
  } else if (job.status === "failed" || job.status === "cancelled") {
    const error = document.createElement("p");
    error.className = "job-error";
    error.textContent = job.error || (job.status === "cancelled" ? "Extraction was cancelled." : "The job did not finish.");
    panel.appendChild(error);

    const actions = document.createElement("div");
    actions.className = "job-actions";

    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "btn-ghost job-action";
    retry.textContent = "Retry extraction";
    retry.addEventListener("click", () => {
      const targets = lastRequestedPartitions.length > 0 ? lastRequestedPartitions : Array.from(selectedSet);
      extractPartitions(targets, { isRetry: true });
    });

    actions.appendChild(retry);
    panel.appendChild(actions);
  } else if (job.status === "completed" && job.result) {
    const result = job.result;
    if (downloadTitle) downloadTitle.textContent = `${result.filename} (${formatBytes(result.size_bytes)})`;
    if (downloadLink) downloadLink.href = result.download_url;
    if (downloadReadyCard) downloadReadyCard.classList.remove("hidden");
    startTtlTimer(result.ttl_seconds || 3600);

    if (Array.isArray(result.images) && result.images.length) {
      const summary = document.createElement("div");
      summary.className = "job-image-summary";
      result.images.forEach((image) => {
        const row = document.createElement("div");
        row.className = "job-image-row";
        const name = document.createElement("strong");
        name.textContent = `${image.filename} · ${formatBytes(image.size_bytes)}`;
        const hash = document.createElement("code");
        hash.textContent = `SHA-256: ${image.sha256}`;
        const verification = document.createElement("span");
        verification.textContent = image.verification === "manifest_verified"
          ? "Manifest hash verified"
          : "SHA-256 calculated (no reference hash)";
        row.append(name, hash, verification);
        summary.appendChild(row);
      });
      panel.appendChild(summary);
    }
    showToast(`${result.filename} is ready to download.`);
  }
}

async function pollExtractionJob(jobId, signal) {
  if (!jobId || signal?.aborted) return;
  try {
    const response = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`, { signal });
    const job = await response.json();
    if (!response.ok) throw new Error(job.detail || "Could not read job status.");
    if (signal?.aborted) return;

    renderJobProgress(job);

    if (["queued", "running"].includes(job.status)) {
      activePollTimer = setTimeout(() => pollExtractionJob(jobId, signal), 700);
    } else {
      activeJobId = null;
      activeExtractController = null;
      if (extractSelectedBtn) extractSelectedBtn.disabled = false;
      if (job.status === "failed") {
        showToast(job.error || "Extraction failed.", "error");
      } else if (job.status === "cancelled") {
        showToast("Extraction cancelled.", "warn");
      }
    }
  } catch (error) {
    if (error && error.name === "AbortError") return;
    const msg = error && error.message ? error.message : "Lost connection to extraction job.";
    showToast(msg, "error");
    renderJobProgress({
      ...(lastJobSnapshot || {}),
      status: "failed",
      progress: lastJobSnapshot?.progress || 0,
      message: "Connection interrupted",
      error: msg,
    });
    activeJobId = null;
    activeExtractController = null;
    if (extractSelectedBtn) extractSelectedBtn.disabled = false;
  }
}

async function cancelActiveJob() {
  if (activePollTimer) {
    clearTimeout(activePollTimer);
    activePollTimer = null;
  }
  if (activeExtractController) {
    activeExtractController.abort();
    activeExtractController = null;
  }

  const jobIdToCancel = activeJobId;
  activeJobId = null;
  if (extractSelectedBtn) extractSelectedBtn.disabled = false;

  if (jobIdToCancel) {
    try {
      await fetch(`/api/jobs/${encodeURIComponent(jobIdToCancel)}/cancel`, { method: "POST" });
    } catch {}
  }

  renderJobProgress({
    ...(lastJobSnapshot || {}),
    status: "cancelled",
    progress: lastJobSnapshot?.progress || 0,
    message: "Cancelled by user",
    error: "Extraction was cancelled before completion.",
  });
  showToast("Extraction cancelled.", "warn");
}

async function extractPartitions(partitionNames, options = {}) {
  if (!currentUrl || !Array.isArray(partitionNames) || partitionNames.length === 0) return;

  lastRequestedPartitions = [...partitionNames];
  if (activePollTimer) {
    clearTimeout(activePollTimer);
    activePollTimer = null;
  }
  if (activeExtractController) {
    activeExtractController.abort();
  }

  const controller = new AbortController();
  activeExtractController = controller;
  if (extractSelectedBtn) extractSelectedBtn.disabled = true;

  const label = partitionNames.length === 1 ? `${partitionNames[0]}.img` : `${partitionNames.length} partitions`;
  lastJobSnapshot = {
    status: "queued",
    progress: 5,
    message: options.isRetry ? `Retrying ${label}…` : `Starting extraction of ${label}…`,
    current_partition: partitionNames[0],
  };
  renderJobProgress(lastJobSnapshot);
  showToast(options.isRetry ? `Retrying extraction of ${label}…` : `Starting extraction of ${label}…`);

  try {
    const response = await fetch("/api/extract", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: currentUrl, partitions: partitionNames }),
      signal: controller.signal,
    });
    const data = await response.json();

    if (response.status === 503) {
      toggleCapacityModal(true);
      activeExtractController = null;
      if (extractSelectedBtn) extractSelectedBtn.disabled = false;
      return;
    }
    if (!response.ok) {
      const errMsg = data.detail || "Could not start extraction.";
      showToast(errMsg, "error");
      renderJobProgress({
        ...lastJobSnapshot,
        status: "failed",
        progress: 0,
        message: "Failed to start extraction",
        error: errMsg,
      });
      activeExtractController = null;
      if (extractSelectedBtn) extractSelectedBtn.disabled = false;
      return;
    }

    activeJobId = data.job_id;
    lastJobSnapshot = {
      ...lastJobSnapshot,
      status: "running",
      progress: 15,
      message: `Job ${data.job_id || ""} queued`,
    };
    renderJobProgress(lastJobSnapshot);
    pollExtractionJob(activeJobId, controller.signal);
  } catch (error) {
    if (error && error.name === "AbortError") return;
    const errMsg = "Network error while starting extraction.";
    showToast(errMsg, "error");
    renderJobProgress({
      ...lastJobSnapshot,
      status: "failed",
      progress: 0,
      message: "Network error",
      error: errMsg,
    });
    activeExtractController = null;
    if (extractSelectedBtn) extractSelectedBtn.disabled = false;
  }
}

async function runInspect(rawUrl) {
  try {
    const parsed = new URL(rawUrl);
    if (!["http:", "https:"].includes(parsed.protocol)) {
      showToast("Enter a valid HTTP or HTTPS URL.", "error");
      return;
    }
  } catch {
    showToast("That URL is not valid.", "error");
    return;
  }

  if (inspectBtn) {
    inspectBtn.disabled = true;
    inspectBtn.textContent = "Scanning...";
  }
  showToast("Inspecting archive via HTTP Range...");

  try {
    const response = await fetch("/api/inspect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: rawUrl }),
    });

    const data = await response.json();
    if (response.status === 503) {
      toggleCapacityModal(true);
      return;
    }
    if (!response.ok) {
      showToast(data.detail || "Could not inspect firmware archive.", "error");
      return;
    }

    currentUrl = rawUrl;
    allPartitions = data.partitions || [];
    selectedSet.clear();
    selectMode = false;

    renderRomInfo(data.rom, data.archive_size);
    if (partitionCount) partitionCount.textContent = `${allPartitions.length} found`;
    if (searchRow) searchRow.classList.remove("hidden");
    if (selectCommonBtn) selectCommonBtn.disabled = false;
    if (selectAllBtn) selectAllBtn.disabled = false;

    saveToHistory({
      url: rawUrl,
      company: (data.rom && data.rom.company) || "Unknown Vendor",
      rom: (data.rom && data.rom.rom) || "Unknown ROM",
      archive_name: (data.rom && data.rom.archive_name) || "firmware.zip",
    });

    renderPartitions();
    updateSelectionUi();
    showToast(`Detected ${(data.rom && data.rom.rom) || "ROM"} (${allPartitions.length} partitions)`);
  } catch {
    showToast("Could not reach imgfetch server.", "error");
  } finally {
    if (inspectBtn) {
      inspectBtn.disabled = false;
      inspectBtn.textContent = "Inspect";
    }
  }
}

if (form) {
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const val = urlInput ? urlInput.value.trim() : "";
    runInspect(val);
  });
}

if (inspectBtn && !form) {
  inspectBtn.addEventListener("click", (event) => {
    event.preventDefault();
    const val = urlInput ? urlInput.value.trim() : "";
    runInspect(val);
  });
}

if (partitionSearch) {
  partitionSearch.addEventListener("input", renderPartitions);
}

if (selectModeBtn) {
  selectModeBtn.addEventListener("click", () => {
    if (allPartitions.length === 0) {
      showToast("Inspect a firmware link first.", "warn");
      return;
    }
    selectMode = !selectMode;
    if (!selectMode) selectedSet.clear();
    renderPartitions();
    updateSelectionUi();
    showToast(selectMode ? "Select Mode enabled" : "Select Mode off");
  });
}

if (selectCommonBtn) {
  selectCommonBtn.addEventListener("click", () => {
    selectMode = true;
    selectedSet.clear();
    allPartitions.forEach((p) => {
      if (p.common) selectedSet.add(p.name);
    });
    renderPartitions();
    updateSelectionUi();
    showToast(`Selected ${selectedSet.size} common partitions`);
  });
}

if (selectAllBtn) {
  selectAllBtn.addEventListener("click", () => {
    selectMode = true;
    selectedSet = new Set(allPartitions.map((p) => p.name));
    renderPartitions();
    updateSelectionUi();
    showToast(`Selected all ${selectedSet.size} partitions`);
  });
}

function clearAllSelections() {
  selectedSet.clear();
  renderPartitions();
  updateSelectionUi();
  showToast("Deselected all partitions");
}

if (deselectAllBtn) deselectAllBtn.addEventListener("click", clearAllSelections);
if (clearSelectionBtn) clearSelectionBtn.addEventListener("click", clearAllSelections);
if (extractSelectedBtn) {
  extractSelectedBtn.addEventListener("click", () => {
    extractPartitions(Array.from(selectedSet));
  });
}

if (capacityPreviewBtn) capacityPreviewBtn.addEventListener("click", () => toggleCapacityModal(true));
if (closeModalBtn) closeModalBtn.addEventListener("click", () => toggleCapacityModal(false));
if (capacityModal) {
  capacityModal.addEventListener("click", (event) => {
    if (event.target === capacityModal) toggleCapacityModal(false);
  });
      }
