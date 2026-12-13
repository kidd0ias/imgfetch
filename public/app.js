const form = document.getElementById("firmware-form");
const urlInput = document.getElementById("firmware-url");
const feedback = document.getElementById("feedback-banner");
const demoFullBtn = document.getElementById("demo-full-btn");
const capacityModal = document.getElementById("capacity-modal");
const closeModalBtn = document.getElementById("close-modal-btn");

function showFeedback(message) {
  feedback.textContent = message;
  feedback.classList.remove("hidden");
}

function toggleCapacityModal(show) {
  capacityModal.classList.toggle("hidden", !show);
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const rawUrl = urlInput.value.trim();

  try {
    const parsed = new URL(rawUrl);
    if (!["http:", "https:"].includes(parsed.protocol)) {
      showFeedback("please enter a valid http or https firmware link.");
      return;
    }
    showFeedback(
      `url accepted (${parsed.hostname}). backend range-request inspection is not connected yet.`
    );
  } catch {
    showFeedback("that does not look like a valid url.");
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
