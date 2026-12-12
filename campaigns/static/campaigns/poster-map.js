"use strict";

const svg = document.querySelector("#map-svg");
const surface = document.querySelector("#poster-map");
const points = JSON.parse(document.querySelector("#poster-points").textContent);
const bounds = {west: 4.70, east: 5.10, south: 52.290, north: 52.457};
const full = {x: 0, y: 0, width: 1200, height: 800};
const view = {...full};
const ns = "http://www.w3.org/2000/svg";
const markers = [];
const positions = [];
const background = document.createElementNS(ns, "image");
background.setAttribute("href", surface.dataset.basemap);
background.setAttribute("width", full.width);
background.setAttribute("height", full.height);
svg.appendChild(background);

function project(point) {
  return {
    x: full.width * (point.lng - bounds.west) / (bounds.east - bounds.west),
    y: full.height * (bounds.north - point.lat) / (bounds.north - bounds.south)
  };
}

function select(point, marker) {
  for (const candidate of markers) candidate.setAttribute("aria-pressed", String(candidate === marker));
  document.querySelector("#map-name").textContent = point.name;
  document.querySelector("#map-description").textContent = point.address + " · " + point.label;
  document.querySelector("#map-link").href = document.getElementById("location-" + point.id).href;
  document.querySelector("#map-selection").hidden = false;
}

for (const point of points) {
  const {x, y} = project(point);
  if (x < 0 || x > full.width || y < 0 || y > full.height) continue;
  const marker = document.createElementNS(ns, "circle");
  marker.setAttribute("class", "marker " + point.status);
  marker.setAttribute("cx", x);
  marker.setAttribute("cy", y);
  marker.setAttribute("r", "7");
  marker.setAttribute("tabindex", "0");
  marker.setAttribute("role", "button");
  marker.setAttribute("aria-label", point.name + ", " + point.label);
  marker.setAttribute("aria-pressed", "false");
  marker.addEventListener("click", () => select(point, marker));
  marker.addEventListener("keydown", event => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      select(point, marker);
    }
  });
  svg.appendChild(marker);
  markers.push(marker);
  positions.push({x, y});
}

function update() {
  view.x = Math.min(Math.max(0, view.x), full.width - view.width);
  view.y = Math.min(Math.max(0, view.y), full.height - view.height);
  svg.setAttribute("viewBox", [view.x, view.y, view.width, view.height].join(" "));
  const scale = svg.getScreenCTM()?.a;
  if (scale) {
    for (const marker of markers) marker.setAttribute("r", 6.5 / scale);
  }
}

function centerOn(x, y, width, height) {
  const ratio = svg.clientWidth / svg.clientHeight;
  const fittedWidth = Math.max(width, height * ratio, 130);
  const maxWidth = Math.max(full.width, full.height * ratio);
  const frameWidth = Math.min(fittedWidth, maxWidth);
  view.width = Math.min(frameWidth, full.width);
  view.height = Math.min(frameWidth / ratio, full.height);
  view.x = x - view.width / 2;
  view.y = y - view.height / 2;
  update();
}

function fitLocations() {
  if (!positions.length) {
    Object.assign(view, full);
    update();
    return;
  }
  const xs = positions.map(point => point.x);
  const ys = positions.map(point => point.y);
  const west = Math.min(...xs), east = Math.max(...xs);
  const north = Math.min(...ys), south = Math.max(...ys);
  centerOn((west + east) / 2, (north + south) / 2,
    Math.max(300, (east - west) * 1.24), Math.max(200, (south - north) * 1.24));
}

function zoom(factor) {
  centerOn(view.x + view.width / 2, view.y + view.height / 2, view.width * factor, view.height * factor);
}

new ResizeObserver(fitLocations).observe(svg);

document.querySelector("#map-in").addEventListener("click", () => zoom(0.72));
document.querySelector("#map-out").addEventListener("click", () => zoom(1.39));
document.querySelector("#map-reset").addEventListener("click", () => {
  Object.assign(view, full);
  update();
});

let drag = null;
svg.addEventListener("pointerdown", event => {
  if (event.button !== 0 || event.target.classList.contains("marker") || (view.width === full.width && view.height === full.height)) return;
  const scale = svg.getScreenCTM().a;
  drag = {x: event.clientX, y: event.clientY, panX: view.x, panY: view.y, scale};
  svg.setPointerCapture(event.pointerId);
  svg.classList.add("drag");
});
svg.addEventListener("pointermove", event => {
  if (!drag) return;
  view.x = drag.panX - (event.clientX - drag.x) / drag.scale;
  view.y = drag.panY - (event.clientY - drag.y) / drag.scale;
  update();
});
svg.addEventListener("lostpointercapture", () => {
  drag = null;
  svg.classList.remove("drag");
});
