const reuse = document.querySelector("#id_existing_content");
const format = document.querySelector("#id_content-format");
const artist = document.querySelector("#id_content-recording_artist");
const statusField = document.querySelector("#id_status");

const instant = document.querySelector("[data-instant] #id_published_at");
let autoTime = Boolean(instant);
instant?.addEventListener("input", () => { autoTime = false; });

function updateFields() {
  if (autoTime) {
    instant.value = ["published", "verified"].includes(statusField.value) ? instant.defaultValue : "";
  }
  const shared = Boolean(reuse?.value);
  for (const section of document.querySelectorAll("#piece, #credits")) {
    section.hidden = shared;
  }
  if (artist) artist.parentElement.hidden = format.value !== "recording";
  for (const row of document.querySelectorAll("[data-when]")) {
    const relevant = row.dataset.when.split(" ").includes(statusField.value);
    const input = row.querySelector("input");
    row.hidden = !relevant && !input.value && !row.querySelector(".errorlist");
  }
}
for (const field of [reuse, format, statusField]) field?.addEventListener("change", updateFields);
updateFields();
