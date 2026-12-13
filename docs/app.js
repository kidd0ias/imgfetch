const form = document.getElementById("firmware-form");
const urlInput = document.getElementById("firmware-url");
const feedback = document.getElementById("feedback-banner");
const demoFullBtn = document.getElementById("demo-full-btn");
const capacityModal = document.getElementById("capacity-modal");
const closeModalBtn = document.getElementById("close-modal-btn");
const chipList = document.querySelector(".chip-list");
const panelMeta = document.querySelector(".panel-meta");
const panelCopy = document.querySelector(".panel-copy");
const stepItems = document.querySelectorAll(".step-item");

let currentFirmwareUrl = "";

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

function setActiveStep(stepIndex) {
  stepItems.forEach((item, idx) => {
    item.classList.toggle("active", idx <= stepIndex);
  });
}

function showFeedback(message) {
  feedback.textContent = message;
  feedback.classList.remove("hidden");
}

function toggleCapacityModal(show) {
  capacityModal.classList.toggle("hidden", !show);
}

async function handlePartitionClick(partitionName, chipBtn) {
  if (!currentFirmwareUrl) return;
  chipBtn.disabled = true;
  const originalLabel = chipBtn.textContent;
  chipBtn.textContent = `Extracting ${partitionName}.img...`;
  setActiveStep(2);
  showFeedback(`Fetching ${partitionName}.img via HTTP Range requests...`);

  try {
    const response = await fetch("/api/extract", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: currentFirmwareUrl,
        partition: partitionName,
      }),
    });

    const data = await response.json();
    if (response.status === 503) {
      toggleCapacityModal(true);
      return;
    }
    if (!response.ok) {
      showFeedback(data.detail || "Extraction failed.");
      return;
    }

    setActiveStep(3);
    feedback.innerHTML = "";
    const text = document.createElement("span");
    text.textContent = `${data.filename} (${formatBytes(data.size_bytes)}) ready — auto-deletes in 2 hours: `;
    const link = document.createElement("a");
    link.href = data.download_url;
    link.textContent = `Download ${data.filename}`;
    link.style.color = "#ffffff";
    link.style.fontWeight = "700";
    link.style.textDecoration = "underline";
    feedback.appendChild(text);
    feedback.appendChild(link);
  } catch {
    showFeedback("Network error while extracting partition.");
  } finally {
    chipBtn.disabled = false;
    chipBtn.textContent = originalLabel;
  }
}

function renderPartitions(partitions) {
  chipList.innerHTML = "";
  partitions.forEach((part) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chip";
    btn.style.cursor = "pointer";
    btn.textContent = `${part.filename} (${formatBytes(part.size_bytes)})`;
    btn.addEventListener("click", () => handlePartitionClick(part.name, btn));
    chipList.appendChild(btn);
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const rawUrl = urlInput.value.trim();

  try {
    const parsed = new URL(rawUrl);
    if (!["http:", "https:"].includes(parsed.protocol)) {
      showFeedback("Please enter a valid HTTP or HTTPS firmware URL.");
      return;
    }
  } catch {
    showFeedback("Please enter a valid URL.");
    return;
  }

  setActiveStep(1);
  showFeedback("Inspecting remote firmware archive via HTTP Range...");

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
      showFeedback(data.detail || "Could not inspect firmware archive.");
      return;
    }

    currentFirmwareUrl = rawUrl;
    setActiveStep(2);
    panelMeta.textContent = `${data.partitions.length} partitions`;
    panelCopy.textContent = "Select a partition below to extract and download its .img file:";
    renderPartitions(data.partitions);
    showFeedback(
      `Archive scanned (${formatBytes(data.archive_size)}). Pick any partition to fetch.`
    );
  } catch {
    showFeedback("Failed to connect to the imgfetch server.");
  }
});

demoFullBtn.addEventListener("click", () => {
  toggleCapacityModal(true);
});

closeModalBtn.addEventListener("click", () => {
  toggleCapacityModal(false);
});

capacityModal.addEventListener("click", (event) => {
  if (event.target === capacityModal) {
    toggleCapacityModal(false);
  }
});
