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

function applyTheme(theme) {
  htmlEl.setAttribute("data-theme", theme);
  localStorage.setItem("imgfetch-theme", theme);
  const isLight = theme === "light";
  themeLabel.textContent = isLight ? "Light" : "Dark";
  iconSun.classList.toggle("hidden", !isLight);
  iconMoon.classList.toggle("hidden", isLight);
}

applyTheme(localStorage.getItem("imgfetch-theme") || "dark");

themeToggle.addEventListener("click", () => {
  const next = htmlEl.getAttribute("data-theme") === "dark" ? "light" : "dark";
  applyTheme(next);
  showToast(`Switched to ${next} mode`);
});

function showToast(message) {
  const toast = document.createElement("div");
  toast.className = "toast";
  toast.textContent = message;
  toastContainer.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transition = "opacity 0.2s ease";
    setTimeout(() => toast.remove(), 220);
  }, 3200);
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
  const items = loadHistory().filter((x) => x.url !== entry.url);
  items.unshift(entry);
  localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(items.slice(0, 8)));
  renderHistory();
}

function renderHistory() {
  const items = loadHistory();
  historyCount.textContent = `${items.length} saved`;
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
      urlInput.value = item.url;
      runInspect(item.url);
    });
    historyList.appendChild(row);
  });
}

renderHistory();

clearHistoryBtn.addEventListener("click", () => {
  localStorage.removeItem(HISTORY_STORAGE_KEY);
  renderHistory();
  showToast("Cleared history");
});

function startTtlTimer(seconds) {
  if (ttlInterval) clearInterval(ttlInterval);
  let remaining = seconds;
  const renderTick = () => {
    const mins = Math.floor(remaining / 60);
    const secs = remaining % 60;
    ttlCountdown.textContent = `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
    if (remaining <= 0) {
      clearInterval(ttlInterval);
      downloadReadyCard.classList.add("hidden");
      showToast("Extracted file expired after 60 minutes.");
    }
    remaining -= 1;
  };
  renderTick();
  ttlInterval = setInterval(renderTick, 1000);
}

function toggleCapacityModal(show) {
  capacityModal.classList.toggle("hidden", !show);
}

function renderRomInfo(rom, archiveSize) {
  romCard.classList.remove("hidden");
  romCompany.textContent = rom.company;
  romBadge.textContent = rom.rom;
  romArchiveName.textContent = rom.archive_name;
  romSize.textContent = formatBytes(archiveSize);

  const dev = rom.dev || {};
  devCodename.textContent = dev.codename || "Not detected";
  devBuild.textContent = dev.build_id || "Not detected";
  devFormat.textContent = dev.package_type || "Archive";
  devEntries.textContent = String(dev.archive_entries ?? 0);

  if (rom.known && rom.logo_url) {
    romLogo.src = rom.logo_url;
    romLogo.classList.remove("hidden");
    romFallbackIcon.classList.add("hidden");
    romLogo.onerror = () => {
      romLogo.classList.add("hidden");
      romFallbackIcon.textContent = rom.company.slice(0, 1).toUpperCase();
      romFallbackIcon.classList.remove("hidden");
    };
  } else {
    romLogo.classList.add("hidden");
    romFallbackIcon.textContent = "?";
    romFallbackIcon.classList.remove("hidden");
  }
}

function updateSelectionUi() {
  selectModeBtn.classList.toggle("active", selectMode);
  selectModeBtn.setAttribute("aria-pressed", String(selectMode));
  deselectAllBtn.disabled = selectedSet.size === 0;
  selectedCounter.textContent = `${selectedSet.size} selected`;
  batchBar.classList.toggle("hidden", !selectMode || selectedSet.size === 0);
}

function renderPartitions() {
  const query = partitionSearch.value.trim().toLowerCase();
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

async function extractPartitions(partitionNames) {
  if (!currentUrl || partitionNames.length === 0) return;

  extractSelectedBtn.disabled = true;
  const label =
    partitionNames.length === 1
      ? `${partitionNames[0]}.img`
      : `${partitionNames.length} partitions`;
  showToast(`Extracting ${label}...`);

  try {
    const response = await fetch("/api/extract", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: currentUrl,
        partitions: partitionNames,
      }),
    });

    const data = await response.json();
    if (response.status === 503) {
      toggleCapacityModal(true);
      return;
    }
    if (!response.ok) {
      showToast(data.detail || "Extraction failed.");
      return;
    }

    downloadTitle.textContent = `${data.filename} (${formatBytes(data.size_bytes)})`;
    downloadLink.href = data.download_url;
    downloadReadyCard.classList.remove("hidden");
    startTtlTimer(data.ttl_seconds || 3600);
    showToast(`${data.filename} is ready to download.`);
  } catch {
    showToast("Network error while extracting partitions.");
  } finally {
    extractSelectedBtn.disabled = false;
  }
}

async function runInspect(rawUrl) {
  try {
    const parsed = new URL(rawUrl);
    if (!["http:", "https:"].includes(parsed.protocol)) {
      showToast("Enter a valid HTTP or HTTPS URL.");
      return;
    }
  } catch {
    showToast("That URL is not valid.");
    return;
  }

  inspectBtn.disabled = true;
  inspectBtn.textContent = "Scanning...";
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
      showToast(data.detail || "Could not inspect firmware archive.");
      return;
    }

    currentUrl = rawUrl;
    allPartitions = data.partitions || [];
    selectedSet.clear();
    selectMode = false;

    renderRomInfo(data.rom, data.archive_size);
    partitionCount.textContent = `${allPartitions.length} found`;
    searchRow.classList.remove("hidden");
    selectCommonBtn.disabled = false;
    selectAllBtn.disabled = false;

    saveToHistory({
      url: rawUrl,
      company: data.rom.company,
      rom: data.rom.rom,
      archive_name: data.rom.archive_name,
    });

    renderPartitions();
    updateSelectionUi();
    showToast(`Detected ${data.rom.rom} (${allPartitions.length} partitions)`);
  } catch {
    showToast("Could not reach imgfetch server.");
  } finally {
    inspectBtn.disabled = false;
    inspectBtn.textContent = "Inspect";
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  runInspect(urlInput.value.trim());
});

partitionSearch.addEventListener("input", renderPartitions);

selectModeBtn.addEventListener("click", () => {
  if (allPartitions.length === 0) {
    showToast("Inspect a firmware link first.");
    return;
  }
  selectMode = !selectMode;
  if (!selectMode) selectedSet.clear();
  renderPartitions();
  updateSelectionUi();
  showToast(selectMode ? "Select Mode enabled" : "Select Mode off");
});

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

selectAllBtn.addEventListener("click", () => {
  selectMode = true;
  selectedSet = new Set(allPartitions.map((p) => p.name));
  renderPartitions();
  updateSelectionUi();
  showToast(`Selected all ${selectedSet.size} partitions`);
});

function clearAllSelections() {
  selectedSet.clear();
  renderPartitions();
  updateSelectionUi();
  showToast("Deselected all partitions");
}

deselectAllBtn.addEventListener("click", clearAllSelections);
clearSelectionBtn.addEventListener("click", clearAllSelections);

extractSelectedBtn.addEventListener("click", () => {
  extractPartitions(Array.from(selectedSet));
});

capacityPreviewBtn.addEventListener("click", () => toggleCapacityModal(true));
closeModalBtn.addEventListener("click", () => toggleCapacityModal(false));
capacityModal.addEventListener("click", (event) => {
  if (event.target === capacityModal) toggleCapacityModal(false);
});
();
  showToast(selectMode ? "Select Mode enabled" : "Select Mode off");
});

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

selectAllBtn.addEventListener("click", () => {
  selectMode = true;
  selectedSet = new Set(allPartitions.map((p) => p.name));
  renderPartitions();
  updateSelectionUi();
  showToast(`Selected all ${selectedSet.size} partitions`);
});

clearSelectionBtn.addEventListener("click", () => {
  selectedSet.clear();
  renderPartitions();
  updateSelectionUi();
});

extractSelectedBtn.addEventListener("click", () => {
  extractPartitions(Array.from(selectedSet));
});

capacityPreviewBtn.addEventListener("click", () => toggleCapacityModal(true));
closeModalBtn.addEventListener("click", () => toggleCapacityModal(false));
capacityModal.addEventListener("click", (event) => {
  if (event.target === capacityModal) toggleCapacityModal(false);
});
