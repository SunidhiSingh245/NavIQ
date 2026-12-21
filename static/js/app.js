/* ═══════════════════════════════════════════════════════
   NavIQ — app.js
   Handles: Google Maps init, route search, result render
═══════════════════════════════════════════════════════ */

// ─── State ────────────────────────────────────────────
let map, directionsService, directionsRenderers = [];
let originMarker = null, destMarker = null;
let currentRoutes = [];
let demoMode = false;

// ─── Google Maps init (called by API callback) ─────────
function initMap() {
  map = new google.maps.Map(document.getElementById("map"), {
    center: { lat: 28.6139, lng: 77.2090 },   // New Delhi
    zoom: 12,
    mapTypeId: "roadmap",
    styles: getDarkMapStyles(),
    disableDefaultUI: false,
    zoomControl: true,
    streetViewControl: false,
    fullscreenControl: true,
    mapTypeControl: false,
  });

  directionsService = new google.maps.DirectionsService();

  // Autocomplete
  addAutocomplete("origin");
  addAutocomplete("destination");

  hideMapOverlay();
  showMapOverlay();   // re-show until search
}

// Demo mode when no API key
function initMapDemo() {
  demoMode = true;
  document.getElementById("demoNotice").style.display = "block";
  const canvas = document.createElement("canvas");
  canvas.id = "demoMapCanvas";
  canvas.style.cssText = "width:100%;height:100%;";
  document.getElementById("map").appendChild(canvas);
  drawDemoMap(canvas);
}

function drawDemoMap(canvas) {
  const ctx = canvas.getContext("2d");
  canvas.width = canvas.parentElement.offsetWidth;
  canvas.height = canvas.parentElement.offsetHeight;
  ctx.fillStyle = "#0d1117";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  // Grid lines
  ctx.strokeStyle = "#1a2035";
  ctx.lineWidth = 1;
  for (let x = 0; x < canvas.width; x += 60) {
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, canvas.height); ctx.stroke();
  }
  for (let y = 0; y < canvas.height; y += 60) {
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(canvas.width, y); ctx.stroke();
  }
  // Road-like lines
  ctx.strokeStyle = "#1e2740";
  ctx.lineWidth = 3;
  [[0.2, 0, 0.8, 1], [0, 0.4, 1, 0.6], [0.3, 0, 0.5, 1], [0.1, 0.7, 0.9, 0.3]].forEach(([x1,y1,x2,y2]) => {
    ctx.beginPath();
    ctx.moveTo(canvas.width*x1, canvas.height*y1);
    ctx.lineTo(canvas.width*x2, canvas.height*y2);
    ctx.stroke();
  });
  // Center label
  ctx.fillStyle = "#2a3355";
  ctx.font = "14px 'Space Mono', monospace";
  ctx.textAlign = "center";
  ctx.fillText("DEMO MAP — Add Google Maps API key for live maps", canvas.width/2, canvas.height/2);
}

function addAutocomplete(id) {
  if (typeof google === "undefined") return;
  const input = document.getElementById(id);
  const ac = new google.maps.places.Autocomplete(input, { types: ["geocode"] });
  ac.bindTo("bounds", map);
}

// ─── Overlay helpers ──────────────────────────────────
function showMapOverlay() {
  document.getElementById("mapOverlay").classList.remove("hidden");
}
function hideMapOverlay() {
  document.getElementById("mapOverlay").classList.add("hidden");
}

// ─── Geolocation ──────────────────────────────────────
function useMyLocation() {
  if (!navigator.geolocation) { alert("Geolocation not supported."); return; }
  navigator.geolocation.getCurrentPosition(pos => {
    const { latitude: lat, longitude: lng } = pos.coords;
    if (!demoMode && typeof google !== "undefined") {
      const geocoder = new google.maps.Geocoder();
      geocoder.geocode({ location: { lat, lng } }, (res, status) => {
        if (status === "OK" && res[0]) {
          document.getElementById("origin").value = res[0].formatted_address;
        } else {
          document.getElementById("origin").value = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
        }
      });
    } else {
      document.getElementById("origin").value = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
    }
  }, () => alert("Could not get location."));
}

// ─── Main search ──────────────────────────────────────
async function searchRoutes() {
  const origin = document.getElementById("origin").value.trim();
  const dest   = document.getElementById("destination").value.trim();

  if (!origin || !dest) {
    shake(document.getElementById("searchBtn"));
    return;
  }

  showLoading(true);
  hideMapOverlay();

  // Geocode both points
  let originCoords = {}, destCoords = {};
  try {
    const [og, dg] = await Promise.all([geocodeAddress(origin), geocodeAddress(dest)]);
    originCoords = og; destCoords = dg;
    if (!demoMode && map) {
      map.setCenter({ lat: (og.lat + dg.lat) / 2, lng: (og.lng + dg.lng) / 2 });
      map.setZoom(13);
      placeMarker(og, "origin");
      placeMarker(dg, "destination");
    }
  } catch(e) { console.warn("Geocode:", e); }

  // Call backend
  try {
    const resp = await fetch("/api/routes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ origin, destination: dest, origin_coords: originCoords, dest_coords: destCoords }),
    });
    const data = await resp.json();

    if (data.error) { alert(data.error); showLoading(false); return; }
    if (data.demo_mode) document.getElementById("demoNotice").style.display = "block";

    currentRoutes = data.routes;
    renderResults(data.routes);
    if (!demoMode && map && directionsService) drawRoutes(origin, dest, data.routes);

  } catch (e) {
    console.error(e);
    alert("Server error. Is Flask running?");
  }
  showLoading(false);
}

// Geocode via our backend
async function geocodeAddress(address) {
  const r = await fetch(`/api/geocode?address=${encodeURIComponent(address)}`);
  return await r.json();
}

// ─── Draw routes on Google Maps ───────────────────────
function drawRoutes(origin, dest, routes) {
  directionsRenderers.forEach(r => r.setMap(null));
  directionsRenderers = [];

  const colors = ["#00e5a0", "#7b8cff", "#ffc947"];

  routes.forEach((route, idx) => {
    const renderer = new google.maps.DirectionsRenderer({
      map,
      suppressMarkers: idx > 0,
      polylineOptions: {
        strokeColor: colors[idx] || "#888",
        strokeWeight: idx === 0 ? 5 : 3,
        strokeOpacity: idx === 0 ? 1 : 0.55,
      },
    });
    directionsService.route({
      origin, destination: dest,
      travelMode: google.maps.TravelMode.DRIVING,
      provideRouteAlternatives: true,
    }, (result, status) => {
      if (status === "OK") {
        renderer.setDirections(result);
        renderer.setRouteIndex(idx < result.routes.length ? idx : 0);
      }
    });
    directionsRenderers.push(renderer);
  });
}

function placeMarker(coords, type) {
  if (!coords.lat) return;
  const color = type === "origin" ? "#00e5a0" : "#ff4d6d";
  const marker = new google.maps.Marker({
    position: { lat: coords.lat, lng: coords.lng },
    map,
    icon: {
      path: google.maps.SymbolPath.CIRCLE,
      fillColor: color, fillOpacity: 1,
      strokeColor: "#fff", strokeWeight: 2,
      scale: 8,
    },
  });
  if (type === "origin") { if (originMarker) originMarker.setMap(null); originMarker = marker; }
  else { if (destMarker) destMarker.setMap(null); destMarker = marker; }
}

// ─── Render result cards ──────────────────────────────
function renderResults(routes) {
  document.getElementById("resultsPlaceholder").style.display = "none";
  const container = document.getElementById("resultsContainer");
  container.style.display = "block";

  container.innerHTML = `
    <div class="best-badge">★ AI RANKED — ${routes.length} ROUTES ANALYSED</div>
    <div class="results-header">Click a route to view ML breakdown</div>
    ${routes.map((r, i) => buildRouteCard(r, i)).join("")}
  `;
}

function buildRouteCard(r, i) {
  const safetyTag = r.safety_label === "Safe" ? "tag-safe"
    : r.safety_label === "Moderate" ? "tag-moderate" : "tag-unsafe";
  const trafficTag = r.traffic_label === "Light" ? "tag-light"
    : r.traffic_label === "Moderate" ? "tag-moderate-traffic" : "tag-heavy";
  const roadTag = r.road_label === "Good" ? "tag-good"
    : r.road_label === "Fair" ? "tag-fair" : "tag-poor";

  return `
    <div class="route-card" onclick="showRouteDetail(${i})">
      <div class="route-header">
        <div class="rank-badge">${r.rank}</div>
        <div class="route-label">${r.label} Route</div>
        <div class="route-score">${r.overall_score}%</div>
      </div>
      <div class="route-meta">
        <div class="meta-item">
          <div class="meta-value">${r.distance_km} km</div>
          <div class="meta-label">Distance</div>
        </div>
        <div class="meta-item">
          <div class="meta-value">${r.duration_min} min</div>
          <div class="meta-label">Duration</div>
        </div>
        <div class="meta-item">
          <div class="meta-value">${r.graph_nodes}</div>
          <div class="meta-label">Graph Nodes</div>
        </div>
      </div>
      <div class="score-bars">
        <div class="score-row">
          <div class="score-name">Safety</div>
          <div class="score-track"><div class="score-fill safety" style="width:${r.safety_score}%"></div></div>
          <div class="score-pct">${r.safety_score}%</div>
        </div>
        <div class="score-row">
          <div class="score-name">Traffic</div>
          <div class="score-track"><div class="score-fill traffic" style="width:${r.traffic_score}%"></div></div>
          <div class="score-pct">${r.traffic_score}%</div>
        </div>
        <div class="score-row">
          <div class="score-name">Road</div>
          <div class="score-track"><div class="score-fill road" style="width:${r.road_score}%"></div></div>
          <div class="score-pct">${r.road_score}%</div>
        </div>
      </div>
      <div class="route-tags">
        <span class="tag ${safetyTag}">⬡ ${r.safety_label}</span>
        <span class="tag ${trafficTag}">↔ ${r.traffic_label}</span>
        <span class="tag ${roadTag}">◈ Road: ${r.road_label}</span>
      </div>
    </div>
  `;
}

// ─── Route Detail Modal ───────────────────────────────
function showRouteDetail(idx) {
  const r = currentRoutes[idx];
  if (!r) return;

  const avgTraffic = (r.segments.reduce((a,s)=>a+s.traffic_weight,0)/r.segments.length).toFixed(1);

  document.getElementById("modalContent").innerHTML = `
    <div class="modal-title">Route ${r.rank} — ${r.label} Route Analysis</div>
    <div class="modal-grid">
      <div class="modal-stat">
        <div class="modal-stat-value" style="color:var(--accent)">${r.overall_score}%</div>
        <div class="modal-stat-label">AI Overall Score</div>
      </div>
      <div class="modal-stat">
        <div class="modal-stat-value">${r.distance_km} km</div>
        <div class="modal-stat-label">Distance</div>
      </div>
      <div class="modal-stat">
        <div class="modal-stat-value" style="color:var(--yellow)">${r.duration_min} min</div>
        <div class="modal-stat-label">Est. Duration</div>
      </div>
      <div class="modal-stat">
        <div class="modal-stat-value" style="color:var(--purple)">${r.graph_nodes}</div>
        <div class="modal-stat-label">Graph Path Nodes</div>
      </div>
    </div>
    <div class="modal-section-title">AI/ML Concepts Applied</div>
    <table class="concept-table">
      <thead><tr><th>Concept</th><th>Model</th><th>Result</th></tr></thead>
      <tbody>
        <tr>
          <td><span class="concept-pill">Classification</span></td>
          <td>Random Forest</td>
          <td>${r.safety_label} (${r.safety_score}%)</td>
        </tr>
        <tr>
          <td><span class="concept-pill">Regression</span></td>
          <td>Gradient Boosting</td>
          <td>Congestion ${avgTraffic}/10</td>
        </tr>
        <tr>
          <td><span class="concept-pill">Classification</span></td>
          <td>Random Forest</td>
          <td>Road: ${r.road_label} (${r.road_score}%)</td>
        </tr>
        <tr>
          <td><span class="concept-pill">Graph Theory</span></td>
          <td>Dijkstra (NetworkX)</td>
          <td>${r.graph_nodes}-node DiGraph</td>
        </tr>
      </tbody>
    </table>
    <div class="modal-section-title">Score Breakdown</div>
    <div class="score-bars" style="gap:10px">
      <div class="score-row">
        <div class="score-name">Safety</div>
        <div class="score-track" style="height:8px"><div class="score-fill safety" style="width:${r.safety_score}%"></div></div>
        <div class="score-pct">${r.safety_score}%</div>
      </div>
      <div class="score-row">
        <div class="score-name">Traffic</div>
        <div class="score-track" style="height:8px"><div class="score-fill traffic" style="width:${r.traffic_score}%"></div></div>
        <div class="score-pct">${r.traffic_score}%</div>
      </div>
      <div class="score-row">
        <div class="score-name">Road</div>
        <div class="score-track" style="height:8px"><div class="score-fill road" style="width:${r.road_score}%"></div></div>
        <div class="score-pct">${r.road_score}%</div>
      </div>
    </div>
  `;
  document.getElementById("routeModal").style.display = "flex";
}

function closeModal(e) {
  if (!e || e.target === document.getElementById("routeModal")) {
    document.getElementById("routeModal").style.display = "none";
  }
}

// ─── Helpers ──────────────────────────────────────────
function showLoading(show) {
  document.getElementById("loadingOverlay").style.display = show ? "flex" : "none";
  document.getElementById("searchBtn").disabled = show;
}

function shake(el) {
  el.style.animation = "none";
  el.offsetHeight;
  el.style.animation = "shake .4s ease";
  setTimeout(() => el.style.animation = "", 400);
}

// ─── Enter key support ────────────────────────────────
document.addEventListener("keydown", e => {
  if (e.key === "Enter") {
    const active = document.activeElement;
    if (active && (active.id === "origin" || active.id === "destination")) {
      searchRoutes();
    }
  }
  if (e.key === "Escape") closeModal();
});

// ─── Dark map styles ──────────────────────────────────
function getDarkMapStyles() {
  return [
    { elementType: "geometry",         stylers: [{ color: "#0d1117" }] },
    { elementType: "labels.text.fill", stylers: [{ color: "#8993b0" }] },
    { elementType: "labels.text.stroke",stylers:[{ color: "#0b0e13" }] },
    { featureType: "road",              elementType: "geometry",       stylers: [{ color: "#181e2d" }] },
    { featureType: "road.highway",      elementType: "geometry",       stylers: [{ color: "#1e2740" }] },
    { featureType: "road.highway",      elementType: "geometry.stroke",stylers: [{ color: "#0b0e13" }] },
    { featureType: "water",             elementType: "geometry",       stylers: [{ color: "#0a1628" }] },
    { featureType: "poi",               stylers: [{ visibility: "off"}] },
    { featureType: "transit",           stylers: [{ visibility: "off"}] },
    { featureType: "administrative.locality", elementType: "labels.text.fill", stylers: [{ color: "#4a5580" }] },
  ];
}