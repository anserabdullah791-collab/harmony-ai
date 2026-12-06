/*
 * Atlas — Harmony's live map.
 *
 * Everything here talks to /api/atlas, which does the fetching and caching on
 * the MacBook. The browser never contacts NASA, NOAA or a tile server itself:
 * that keeps the security policy tight, keeps Harmony's user agent polite, and
 * means the map still draws from disk when a source is slow.
 */

(function () {
  "use strict";

  const API = "/api/atlas";

  const COLORS = {
    earthquake: "#ff8b5e", wildfire: "#ff6b6b", storm: "#7fb8ff",
    volcano: "#ff9f43", flood: "#4fa8ff", drought: "#d9a05b",
    dust: "#c9a227", ice: "#a8e6ff", iceberg: "#a8e6ff",
    disaster: "#ff5e7e", news: "#9aa4bd", conflict: "#ff6b8b",
    protest: "#ffb86b", accident: "#ffd479", explosion: "#ff7a45",
    health: "#b98bff", heat: "#ff9d4d", evacuation: "#7fe0d0",
    landslide: "#b08968", tsunami: "#4dd0e1", manmade: "#b0b8cc",
    snow: "#cfe8ff", water: "#6fc8ff", event: "#9aa4bd",
  };

  const BASE_LAYERS = [
    { id: "carto-dark", name: "Dark" },
    { id: "esri-satellite", name: "Satellite" },
    { id: "osm", name: "Standard" },
    { id: "osm-humanitarian", name: "Humanitarian" },
    { id: "carto-light", name: "Light" },
    { id: "carto-voyager", name: "Voyager" },
    { id: "opentopomap", name: "Topographic" },
    { id: "esri-terrain", name: "Terrain" },
  ];

  const WEATHER_LAYERS = [
    { id: "radar-global", label: "Rain radar", color: "#4fa8ff" },
    { id: "radar-nexrad", label: "US radar", color: "#4fa8ff" },
    { id: "wind", label: "Wind field", color: "#7fe0d0" },
    { id: "weather-points", label: "Weather on click", color: "#b98bff", on: true },
  ];

  const LIVE_LAYERS = [
    { id: "incidents", label: "Live incidents", color: "#ff8b5e", on: true },
    { id: "flights", label: "Aircraft", color: "#ffd479" },
  ];

  const SAT_LAYERS = [
    { id: "iss", label: "Space station", color: "#ffffff", on: true },
    { id: "sat-stations", label: "All stations", color: "#9fe8ff" },
    { id: "sat-weather", label: "Weather satellites", color: "#7fd8ff" },
    { id: "sat-gps", label: "GPS constellation", color: "#a9bcff" },
    { id: "img-viirs", label: "True colour imagery", color: "#8fd18f" },
    { id: "img-marble", label: "Night lights", color: "#c9a227" },
    { id: "img-goes", label: "GOES weather satellite", color: "#6fc8ff" },
  ];

  const IMAGERY = {
    "img-viirs": "gibs-viirs",
    "img-marble": "gibs-black-marble",
    "img-goes": "gibs-goes",
  };

  const SAT_GROUPS = {
    "sat-stations": "stations",
    "sat-weather": "weather",
    "sat-gps": "gps-ops",
  };

  const state = {
    map: null,
    ready: false,
    active: false,
    baseLayer: null,
    baseId: "carto-dark",
    tiles: {},
    incidents: [],
    incidentMarkers: null,
    flightMarkers: null,
    satMarkers: {},
    issMarker: null,
    issTrack: null,
    peopleMarkers: null,
    wind: null,
    radar: null,
    radarFrames: [],
    me: null,
    feedFilter: "all",
    timers: [],
    toggles: {},
  };

  // ── helpers ────────────────────────────────────────────────────────────
  const $ = (id) => document.getElementById(id);

  async function api(path, options) {
    const res = await fetch(API + path, {
      headers: { "Content-Type": "application/json" },
      ...(options || {}),
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        detail = body.detail || body.error || detail;
      } catch (_) {}
      throw new Error(detail);
    }
    return res.json();
  }

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function ago(seconds) {
    if (seconds === null || seconds === undefined) return "—";
    if (seconds < 60) return "just now";
    if (seconds < 3600) return Math.floor(seconds / 60) + "m ago";
    if (seconds < 86400) return Math.floor(seconds / 3600) + "h ago";
    return Math.floor(seconds / 86400) + "d ago";
  }

  function clock(epochSeconds) {
    if (!epochSeconds) return "—";
    return new Date(epochSeconds * 1000).toLocaleTimeString([], {
      hour: "2-digit", minute: "2-digit",
    });
  }

  function dayName(iso) {
    try {
      return new Date(iso + "T12:00:00").toLocaleDateString([], { weekday: "short" });
    } catch (_) {
      return iso;
    }
  }

  function toast(message) {
    if (typeof window.harmonyToast === "function") {
      window.harmonyToast(message);
      return;
    }
    console.warn("Atlas:", message);
  }

  // ── boot ───────────────────────────────────────────────────────────────

  async function init() {
    if (!state.map) {
      if (typeof L === "undefined") {
        toast("The map library did not load.");
        return;
      }
      buildMap();
      buildControls();
      wireEvents();
      state.ready = true;
    }

    state.active = true;
    // The panel is display:none until the view opens, so Leaflet needs a nudge.
    setTimeout(() => state.map.invalidateSize(), 60);

    try {
      const catalog = await api("/catalog");
      applyCatalog(catalog);
    } catch (err) {
      toast("Atlas: " + err.message);
    }

    applyDeepLink();

    locateMe({ silent: true });
    refreshIncidents();
    refreshISS();
    refreshPeople();
    startTimers();
  }

  function deactivate() {
    state.active = false;
    stopTimers();
  }

  function startTimers() {
    stopTimers();
    state.timers.push(setInterval(() => state.active && refreshIncidents(), 300000));
    state.timers.push(setInterval(() => state.active && refreshISS(), 15000));
    state.timers.push(setInterval(() => state.active && refreshFlights(), 30000));
    state.timers.push(setInterval(() => state.active && refreshPeople(), 30000));
  }

  function stopTimers() {
    state.timers.forEach(clearInterval);
    state.timers = [];
  }

  function buildMap() {
    state.map = L.map("atlasMap", {
      center: [30.3753, 69.3451],
      zoom: 5,
      zoomControl: true,
      worldCopyJump: true,
      preferCanvas: true,
    });

    state.map.attributionControl.setPrefix("");
    state.map.attributionControl.addAttribution("Harmony Atlas");

    setBase(state.baseId);

    state.incidentMarkers = L.layerGroup().addTo(state.map);
    state.flightMarkers = L.layerGroup();
    state.peopleMarkers = L.layerGroup().addTo(state.map);
    state.satMarkers = {
      "sat-stations": L.layerGroup(),
      "sat-weather": L.layerGroup(),
      "sat-gps": L.layerGroup(),
    };

    state.map.on("mousemove", (event) => {
      $("atlasCoords").textContent =
        event.latlng.lat.toFixed(4) + ", " + event.latlng.lng.toFixed(4);
    });

    state.map.on("zoomend", () => {
      $("atlasZoom").textContent = "z" + state.map.getZoom();
      if (state.toggles["wind"]) drawWind();
    });

    state.map.on("moveend", () => {
      if (state.toggles["wind"]) drawWind();
      if (state.toggles["flights"]) refreshFlights();
    });

    state.map.on("click", (event) => {
      if (!state.toggles["weather-points"]) return;
      openPointCard(event.latlng.lat, event.latlng.lng);
    });

    $("atlasZoom").textContent = "z" + state.map.getZoom();
  }

  // ── base map ───────────────────────────────────────────────────────────

  function setBase(id) {
    if (state.baseLayer) state.map.removeLayer(state.baseLayer);
    state.baseId = id;

    state.baseLayer = L.tileLayer(`${API}/tiles/${id}/{z}/{x}/{y}`, {
      maxZoom: 18,
      minZoom: 2,
      tileSize: 256,
      crossOrigin: false,
    }).addTo(state.map);

    document.querySelectorAll("#atlasBaseLayers .chip").forEach((chip) => {
      chip.classList.toggle("on", chip.dataset.layer === id);
    });
  }

  // ── controls ───────────────────────────────────────────────────────────

  function buildControls() {
    const base = $("atlasBaseLayers");
    base.innerHTML = "";
    BASE_LAYERS.forEach((layer) => {
      const chip = el("button", "chip" + (layer.id === state.baseId ? " on" : ""), layer.name);
      chip.dataset.layer = layer.id;
      chip.addEventListener("click", () => setBase(layer.id));
      base.appendChild(chip);
    });

    renderSwitches("atlasWeatherLayers", WEATHER_LAYERS);
    renderSwitches("atlasLiveLayers", LIVE_LAYERS);
    renderSwitches("atlasSatLayers", SAT_LAYERS);

    WEATHER_LAYERS.forEach((layer) => {
      if (layer.on) state.toggles[layer.id] = true;
    });
    LIVE_LAYERS.forEach((layer) => {
      if (layer.on) state.toggles[layer.id] = true;
    });
    SAT_LAYERS.forEach((layer) => {
      if (layer.on) state.toggles[layer.id] = true;
    });
  }

  function renderSwitches(containerId, definitions) {
    const container = $(containerId);
    container.innerHTML = "";

    definitions.forEach((definition) => {
      const row = el("div", "switch-row" + (definition.on ? " on" : ""));
      row.dataset.layer = definition.id;

      const dot = el("span", "dot");
      dot.style.background = definition.color;
      row.appendChild(dot);
      row.appendChild(el("span", "label", definition.label));
      row.appendChild(el("span", "toggle"));

      row.addEventListener("click", () => toggleLayer(definition.id, row));
      container.appendChild(row);
    });
  }

  async function toggleLayer(id, row) {
    const on = !state.toggles[id];
    state.toggles[id] = on;
    if (row) row.classList.toggle("on", on);

    try {
      if (id === "incidents") {
        on ? state.incidentMarkers.addTo(state.map) : state.map.removeLayer(state.incidentMarkers);
      } else if (id === "flights") {
        if (on) {
          state.flightMarkers.addTo(state.map);
          await refreshFlights();
        } else {
          state.map.removeLayer(state.flightMarkers);
        }
      } else if (id === "radar-global") {
        on ? await startRadar() : stopRadar();
      } else if (id === "radar-nexrad") {
        on ? startNexrad() : stopNexrad();
      } else if (id === "wind") {
        on ? await drawWind() : clearWind();
      } else if (id === "iss") {
        on ? await refreshISS() : removeISS();
      } else if (id.startsWith("sat-")) {
        const group = state.satMarkers[id];
        if (on) {
          state.map.addLayer(group);
          await refreshSatellites(id);
        } else {
          state.map.removeLayer(group);
        }
      } else if (id.startsWith("img-")) {
        on ? addImagery(id) : removeImagery(id);
      }
    } catch (err) {
      toast(err.message);
      state.toggles[id] = false;
      if (row) row.classList.remove("on");
    }
  }

  // ── imagery ────────────────────────────────────────────────────────────

  function addImagery(id) {
    const layerId = IMAGERY[id];
    if (!layerId) return;
    if (state.tiles[id]) return;

    state.tiles[id] = L.tileLayer(`${API}/tiles/${layerId}/{z}/{x}/{y}`, {
      maxZoom: 9,
      minZoom: 1,
      opacity: 0.9,
      attribution: "NASA / NOAA",
    }).addTo(state.map);
  }

  function removeImagery(id) {
    if (state.tiles[id]) {
      state.map.removeLayer(state.tiles[id]);
      delete state.tiles[id];
    }
  }

  // ── incidents ──────────────────────────────────────────────────────────

  async function refreshIncidents() {
    if (!state.toggles["incidents"]) return;

    try {
      const data = await api("/incidents?hours=72");
      state.incidents = data.events || [];
      drawIncidents();
      renderFeed();
      $("atlasCount").textContent = state.incidents.length + " incidents";
    } catch (err) {
      $("atlasCount").textContent = "incident feed down";
    }
  }

  function drawIncidents() {
    state.incidentMarkers.clearLayers();

    state.incidents.forEach((event) => {
      const color = COLORS[event.category] || COLORS.news;

      let radius = 5;
      if (event.category === "earthquake") {
        radius = Math.max(4, Math.min(18, (event.severity || 1) * 2.6));
      } else if (event.category === "disaster") {
        radius = Math.max(6, Math.min(16, (event.severity || 1) * 4));
      }

      const marker = L.circleMarker([event.lat, event.lon], {
        radius: radius,
        color: color,
        weight: 1.6,
        opacity: 0.95,
        fillColor: color,
        fillOpacity: event.category === "news" ? 0.28 : 0.45,
      });

      marker.bindPopup(popupHtml(event), { maxWidth: 280 });
      marker.on("click", () => highlightFeedItem(event.id));
      state.incidentMarkers.addLayer(marker);
    });
  }

  function popupHtml(event) {
    const color = COLORS[event.category] || COLORS.news;
    const bits = [];
    if (event.severity_label) bits.push(escape(event.severity_label));
    bits.push(clock(event.time));
    bits.push(escape(event.source));

    return (
      `<div class="pop-title">${escape(event.title)}</div>` +
      `<div class="pop-meta" style="color:${color}">${escape(event.category)}</div>` +
      `<div class="pop-meta">${bits.join(" · ")}</div>` +
      (event.detail ? `<div class="pop-meta">${escape(event.detail.slice(0, 160))}</div>` : "") +
      (event.url
        ? `<a class="pop-link" href="${escape(event.url)}" target="_blank" rel="noopener">Open source</a>`
        : "")
    );
  }

  function escape(text) {
    return String(text === undefined || text === null ? "" : text).replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
    );
  }

  function renderFeed() {
    const list = $("atlasFeedList");
    const filters = $("atlasFeedFilters");

    const counts = {};
    state.incidents.forEach((event) => {
      counts[event.category] = (counts[event.category] || 0) + 1;
    });

    filters.innerHTML = "";
    const allPill = el("button", "feed-pill" + (state.feedFilter === "all" ? " on" : ""), "All");
    allPill.addEventListener("click", () => {
      state.feedFilter = "all";
      renderFeed();
    });
    filters.appendChild(allPill);

    Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 7)
      .forEach(([category, count]) => {
        const pill = el(
          "button",
          "feed-pill" + (state.feedFilter === category ? " on" : ""),
          category + " " + count
        );
        pill.addEventListener("click", () => {
          state.feedFilter = category;
          renderFeed();
        });
        filters.appendChild(pill);
      });

    const visible = state.incidents.filter(
      (event) => state.feedFilter === "all" || event.category === state.feedFilter
    );

    list.innerHTML = "";
    if (!visible.length) {
      list.appendChild(el("p", "muted", "Nothing here yet."));
      return;
    }

    visible.slice(0, 120).forEach((event) => {
      const item = el("button", "feed-item");
      item.dataset.id = event.id;

      const row1 = el("div", "row1");
      const badge = el("span", "badge", event.category.slice(0, 9));
      badge.style.background = COLORS[event.category] || COLORS.news;
      row1.appendChild(badge);
      row1.appendChild(el("span", "when", clock(event.time)));
      item.appendChild(row1);

      item.appendChild(el("div", "title", event.title));
      if (event.severity_label) {
        item.appendChild(el("div", "place", event.severity_label));
      }

      item.addEventListener("click", () => {
        state.map.setView([event.lat, event.lon], Math.max(6, state.map.getZoom()));
        const marker = L.circleMarker([event.lat, event.lon], {
          radius: 14, color: "#fff", weight: 2, fill: false, opacity: 0.9,
        }).addTo(state.map);
        setTimeout(() => state.map.removeLayer(marker), 1800);
      });

      list.appendChild(item);
    });
  }

  function highlightFeedItem(id) {
    document.querySelectorAll(".feed-item").forEach((item) => {
      item.style.background = item.dataset.id === id ? "rgba(111,140,255,0.16)" : "";
    });
  }

  // ── flights ────────────────────────────────────────────────────────────

  async function refreshFlights() {
    if (!state.toggles["flights"] || !state.active) return;

    const bounds = state.map.getBounds();
    const query =
      `?north=${bounds.getNorth().toFixed(3)}&south=${bounds.getSouth().toFixed(3)}` +
      `&east=${bounds.getEast().toFixed(3)}&west=${bounds.getWest().toFixed(3)}`;

    try {
      const data = await api("/flights" + query);
      state.flightMarkers.clearLayers();

      if (!data.ok) {
        $("atlasCount").textContent = "no aircraft feed";
        return;
      }

      data.aircraft.forEach((plane) => {
        const icon = L.divIcon({
          className: "",
          html: `<div class="mk-plane" style="transform:rotate(${plane.heading || 0}deg)">▲</div>`,
          iconSize: [16, 16],
          iconAnchor: [8, 8],
        });

        const marker = L.marker([plane.lat, plane.lon], { icon: icon });
        marker.bindPopup(
          `<div class="pop-title">${escape(plane.callsign)}</div>` +
            `<div class="pop-meta">${escape(plane.type || "Aircraft")} ${escape(plane.registration || "")}</div>` +
            `<div class="pop-meta">${plane.altitude_ft !== null ? plane.altitude_ft + " ft" : "altitude unknown"}` +
            `${plane.speed_knots ? " · " + Math.round(plane.speed_knots) + " kt" : ""}</div>`
        );
        state.flightMarkers.addLayer(marker);
      });

      $("atlasCount").textContent = data.count + " aircraft";
    } catch (err) {
      $("atlasCount").textContent = "aircraft unavailable";
    }
  }

  // ── satellites ─────────────────────────────────────────────────────────

  async function refreshISS() {
    if (!state.toggles["iss"] || !state.active) return;

    try {
      const data = await api("/iss");
      state.iss = data;

      const icon = L.divIcon({
        className: "",
        html: '<div class="mk-iss">✧</div>',
        iconSize: [20, 20],
        iconAnchor: [10, 10],
      });

      if (state.issMarker) {
        state.issMarker.setLatLng([data.lat, data.lon]);
      } else {
        state.issMarker = L.marker([data.lat, data.lon], { icon: icon, zIndexOffset: 500 })
          .bindPopup(
            `<div class="pop-title">International Space Station</div>` +
              `<div class="pop-meta">${Math.round(data.altitude_km)} km up · ${data.speed_km_s} km/s</div>` +
              `<div class="pop-meta">Position computed on your MacBook with SGP4</div>`
          )
          .addTo(state.map);
      }

      if (state.issTrack) state.map.removeLayer(state.issTrack);
      state.issTrack = L.polyline(data.track, {
        color: "#9fe8ff",
        weight: 1.4,
        opacity: 0.55,
        dashArray: "4 6",
      }).addTo(state.map);
    } catch (err) {
      toast("ISS: " + err.message);
    }
  }

  function removeISS() {
    if (state.issMarker) {
      state.map.removeLayer(state.issMarker);
      state.issMarker = null;
    }
    if (state.issTrack) {
      state.map.removeLayer(state.issTrack);
      state.issTrack = null;
    }
  }

  async function refreshSatellites(layerId) {
    const group = SAT_GROUPS[layerId];
    if (!group) return;

    try {
      const data = await api("/satellites?group=" + encodeURIComponent(group) + "&limit=80");
      const container = state.satMarkers[layerId];
      container.clearLayers();

      data.satellites.forEach((satellite) => {
        const icon = L.divIcon({
          className: "",
          html: '<div class="mk-sat"></div>',
          iconSize: [8, 8],
          iconAnchor: [4, 4],
        });

        container.addLayer(
          L.marker([satellite.lat, satellite.lon], { icon: icon }).bindPopup(
            `<div class="pop-title">${escape(satellite.name)}</div>` +
              `<div class="pop-meta">${Math.round(satellite.altitude_km)} km altitude</div>` +
              `<div class="pop-meta">NORAD ${satellite.norad}</div>`
          )
        );
      });

      $("atlasSatNote").textContent =
        data.count + " tracked from live orbital elements. Positions computed here.";
    } catch (err) {
      $("atlasSatNote").textContent = err.message;
    }
  }

  // ── radar ──────────────────────────────────────────────────────────────

  async function startRadar() {
    const data = await api("/radar/frames");
    state.radarFrames = data.frames || [];

    if (!state.radarFrames.length) throw new Error("No radar frames right now.");

    $("atlasRadarTime").classList.remove("hidden");
    const slider = $("atlasRadarSlider");
    slider.max = String(state.radarFrames.length - 1);
    slider.value = slider.max;

    showRadarFrame(Number(slider.value));
  }

  function showRadarFrame(index) {
    const frame = state.radarFrames[index];
    if (!frame) return;

    if (state.radar) state.map.removeLayer(state.radar);

    state.radar = L.tileLayer(
      `${API}/radar/tile/{z}/{x}/{y}?path=${encodeURIComponent(frame.path)}`,
      { maxZoom: 12, opacity: 0.72, tileSize: 256 }
    ).addTo(state.map);

    $("atlasRadarStamp").textContent = clock(frame.time);
    $("atlasRadarNow").textContent = frame.kind === "nowcast" ? "forecast" : "observed";
  }

  function stopRadar() {
    if (state.radar) {
      state.map.removeLayer(state.radar);
      state.radar = null;
    }
    $("atlasRadarTime").classList.add("hidden");
  }

  function startNexrad() {
    if (state.tiles["radar-nexrad"]) return;
    state.tiles["radar-nexrad"] = L.tileLayer(`${API}/tiles/radar-nexrad/{z}/{x}/{y}`, {
      maxZoom: 10,
      opacity: 0.7,
      attribution: "NOAA NEXRAD",
    }).addTo(state.map);
  }

  function stopNexrad() {
    if (state.tiles["radar-nexrad"]) {
      state.map.removeLayer(state.tiles["radar-nexrad"]);
      delete state.tiles["radar-nexrad"];
    }
  }

  // ── wind field ─────────────────────────────────────────────────────────

  async function drawWind() {
    const bounds = state.map.getBounds();
    const zoom = state.map.getZoom();

    if (zoom < 3) {
      toast("Zoom in to see the wind field.");
      state.toggles["wind"] = false;
      syncSwitch("wind", false);
      return;
    }

    const cols = Math.min(22, Math.max(8, Math.round(state.map.getSize().x / 60)));
    const rows = Math.min(16, Math.max(6, Math.round(state.map.getSize().y / 60)));

    const query =
      `?north=${bounds.getNorth().toFixed(3)}&south=${bounds.getSouth().toFixed(3)}` +
      `&east=${bounds.getEast().toFixed(3)}&west=${bounds.getWest().toFixed(3)}` +
      `&cols=${cols}&rows=${rows}`;

    try {
      const data = await api("/wind" + query);
      clearWind();
      state.wind = new WindLayer(data);
      state.wind.addTo(state.map);
    } catch (err) {
      toast("Wind: " + err.message);
      state.toggles["wind"] = false;
      syncSwitch("wind", false);
    }
  }

  function clearWind() {
    if (state.wind) {
      state.map.removeLayer(state.wind);
      state.wind = null;
    }
  }

  function syncSwitch(id, on) {
    document.querySelectorAll(".switch-row").forEach((row) => {
      if (row.dataset.layer === id) row.classList.toggle("on", on);
    });
  }

  /*
   * A particle animation over the map. Vectors arrive on a coarse grid; each
   * particle reads the four nearest vectors, interpolates, and drifts. Trails
   * fade by drawing a translucent black rectangle each frame rather than
   * clearing, which is what gives the streaking look.
   */
  function WindLayer(data) {
    this.data = data;
  }

  WindLayer.prototype = Object.create(L.Layer.prototype);
  WindLayer.prototype.constructor = WindLayer;

  WindLayer.prototype.onAdd = function (map) {
    this.map = map;
    this.canvas = L.DomUtil.create("canvas", "atlas-wind");
    Object.assign(this.canvas.style, {
      position: "absolute",
      pointerEvents: "none",
      zIndex: 400,
      opacity: "0.75",
    });

    map.getPanes().overlayPane.appendChild(this.canvas);
    this.context = this.canvas.getContext("2d");

    this.resize();
    map.on("moveend zoomend resize", this.resize, this);
    this.start();

    return this;
  };

  WindLayer.prototype.onRemove = function (map) {
    this.stop();
    map.off("moveend zoomend resize", this.resize, this);
    if (this.canvas && this.canvas.parentNode) {
      this.canvas.parentNode.removeChild(this.canvas);
    }
  };

  WindLayer.prototype.resize = function () {
    if (!this.map || !this.canvas) return;

    const size = this.map.getSize();
    const topLeft = this.map.containerPointToLayerPoint([0, 0]);

    L.DomUtil.setPosition(this.canvas, topLeft);
    this.canvas.width = size.x;
    this.canvas.height = size.y;
    this.context.clearRect(0, 0, size.x, size.y);

    this.seed();
  };

  WindLayer.prototype.seed = function () {
    const vectors = this.data.vectors || [];
    if (!vectors.length) {
      this.particles = [];
      return;
    }

    const count = Math.min(1600, Math.round((this.canvas.width * this.canvas.height) / 900));
    this.particles = [];

    for (let i = 0; i < count; i += 1) {
      this.particles.push({
        x: Math.random() * this.canvas.width,
        y: Math.random() * this.canvas.height,
        age: Math.random() * 90,
      });
    }
  };

  WindLayer.prototype.sample = function (x, y) {
    const data = this.data;
    const bounds = data.bounds;
    const grid = data.grid;

    const lat = bounds.north - (y / this.canvas.height) * (bounds.north - bounds.south);
    const lon = bounds.west + (x / this.canvas.width) * (bounds.east - bounds.west);

    const col = Math.min(grid.cols - 1, Math.max(0, Math.round(
      ((lon - bounds.west) / (bounds.east - bounds.west)) * (grid.cols - 1)
    )));
    const row = Math.min(grid.rows - 1, Math.max(0, Math.round(
      ((bounds.north - lat) / (bounds.north - bounds.south)) * (grid.rows - 1)
    )));

    const vector = data.vectors[row * grid.cols + col];
    if (!vector) return null;

    return { u: vector.u, v: vector.v, speed: vector.speed };
  };

  WindLayer.prototype.start = function () {
    if (this.animating) return;
    this.animating = true;

    const step = () => {
      if (!this.animating) return;
      this.frame();
      this.animation = requestAnimationFrame(step);
    };
    step();
  };

  WindLayer.prototype.stop = function () {
    this.animating = false;
    if (this.animation) cancelAnimationFrame(this.animation);
  };

  WindLayer.prototype.frame = function () {
    const ctx = this.context;
    if (!ctx || !this.particles) return;

    // Fade what is already there, which produces the trails.
    ctx.globalCompositeOperation = "destination-in";
    ctx.fillStyle = "rgba(0,0,0,0.93)";
    ctx.fillRect(0, 0, this.canvas.width, this.canvas.height);
    ctx.globalCompositeOperation = "source-over";

    ctx.lineWidth = 1;
    ctx.strokeStyle = "rgba(150,230,220,0.55)";

    this.particles.forEach((particle) => {
      const vector = this.sample(particle.x, particle.y);

      if (!vector || particle.age > 90 || particle.x < 0 || particle.y < 0 ||
          particle.x > this.canvas.width || particle.y > this.canvas.height) {
        particle.x = Math.random() * this.canvas.width;
        particle.y = Math.random() * this.canvas.height;
        particle.age = 0;
        return;
      }

      // Scale so a 10 m/s wind crosses a visible distance per frame.
      const scale = 2.2;
      const nx = particle.x + vector.u * scale;
      const ny = particle.y - vector.v * scale;

      ctx.beginPath();
      ctx.moveTo(particle.x, particle.y);
      ctx.lineTo(nx, ny);
      ctx.stroke();

      particle.x = nx;
      particle.y = ny;
      particle.age += 1;
    });
  };

  // ── people ─────────────────────────────────────────────────────────────

  async function refreshPeople() {
    if (!state.active) return;

    try {
      const data = await api("/track");
      state.peopleMarkers.clearLayers();
      renderTrackPanel(data);
      drawPeople(data.everyone || []);
    } catch (err) {
      // Tracking is optional; a failure here must not break the map.
    }
  }

  function drawPeople(people) {
    people.forEach((person) => {
      if (person.lat === null || person.lon === null) return;

      const isMe = person.source === "browser" || person.source === "phone";
      const icon = L.divIcon({
        className: "",
        html: `<div class="${isMe ? "mk-me" : "mk-person"}"></div>`,
        iconSize: [16, 16],
        iconAnchor: [8, 8],
      });

      state.peopleMarkers.addLayer(
        L.marker([person.lat, person.lon], { icon: icon, zIndexOffset: 400 }).bindPopup(
          `<div class="pop-title">${escape(person.name)}</div>` +
            `<div class="pop-meta">${person.status} · ${ago(person.age_seconds)}</div>` +
            (person.accuracy_m ? `<div class="pop-meta">±${Math.round(person.accuracy_m)} m</div>` : "")
        )
      );
    });
  }

  function renderTrackPanel(data) {
    const panel = $("atlasTrackPanel");
    panel.innerHTML = "";

    (data.everyone || []).forEach((person) => {
      const row = el("div", "track-row");
      row.appendChild(el("span", "who", person.name));

      const status = el("span", "state" + (person.live ? " live" : ""), person.status);
      row.appendChild(status);

      const remove = el("button", "atlas-mini", "×");
      remove.title = "Stop tracking";
      remove.addEventListener("click", async () => {
        try {
          const kind = person.token ? "people" : "device";
          await api(`/track/${kind}/${person.id}`, { method: "DELETE" });
          refreshPeople();
        } catch (err) {
          toast(err.message);
        }
      });
      row.appendChild(remove);

      panel.appendChild(row);
    });

    if (!(data.everyone || []).length) {
      panel.appendChild(el("p", "muted", "Nobody on the map yet."));
    }

    const add = el("div", "track-add");
    const input = el("input");
    input.placeholder = "Add a person";
    const button = el("button", "atlas-mini", "+");
    button.title = "Create a share link";

    button.addEventListener("click", async () => {
      const name = input.value.trim();
      if (!name) return;
      try {
        const created = await api("/track/people", {
          method: "POST",
          body: JSON.stringify({ name }),
        });
        input.value = "";
        const link = window.location.origin + created.share_path;
        const box = el("div", "track-link", link);
        panel.appendChild(box);
        refreshPeople();
      } catch (err) {
        toast(err.message);
      }
    });

    add.appendChild(input);
    add.appendChild(button);
    panel.appendChild(add);
  }

  async function locateMe(options) {
    if (!navigator.geolocation) {
      if (!options || !options.silent) toast("This browser cannot read your location.");
      return;
    }

    navigator.geolocation.getCurrentPosition(
      async (position) => {
        const lat = position.coords.latitude;
        const lon = position.coords.longitude;

        if (!options || !options.silent) {
          state.map.setView([lat, lon], Math.max(11, state.map.getZoom()));
        }

        try {
          await api("/track/device", {
            method: "POST",
            body: JSON.stringify({
              name: "My device",
              lat: lat,
              lon: lon,
              accuracy: position.coords.accuracy,
              source: "browser",
            }),
          });
          refreshPeople();
        } catch (err) {
          // Reporting is best-effort; the map still works without it.
        }
      },
      (error) => {
        if (!options || !options.silent) {
          toast(
            error.code === 1
              ? "Location permission declined."
              : "Could not get a location fix."
          );
        }
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 30000 }
    );
  }

  // ── point card ─────────────────────────────────────────────────────────

  async function openPointCard(lat, lon) {
    const card = $("atlasCard");
    const body = $("atlasCardBody");

    card.classList.remove("hidden");
    body.innerHTML = '<p class="muted">Reading this point…</p>';

    try {
      const [weather, air, sun, place] = await Promise.all([
        api(`/weather?lat=${lat}&lon=${lon}`).catch(() => null),
        api(`/air?lat=${lat}&lon=${lon}`).catch(() => null),
        api(`/sun?lat=${lat}&lon=${lon}`).catch(() => null),
        api(`/reverse?lat=${lat}&lon=${lon}`).catch(() => null),
      ]);

      body.innerHTML = renderPointCard(lat, lon, weather, air, sun, place);
    } catch (err) {
      body.innerHTML = `<p class="muted">${escape(err.message)}</p>`;
    }
  }

  function renderPointCard(lat, lon, weather, air, sun, place) {
    const parts = [];

    const title = (place && place.name) || `${lat.toFixed(3)}, ${lon.toFixed(3)}`;
    parts.push(`<h3>${escape(title.split(",").slice(0, 2).join(","))}</h3>`);

    if (weather) {
      const current = weather.current || {};
      const units = current.units || {};
      parts.push('<dl class="kv">');
      parts.push(`<dt>Conditions</dt><dd>${escape(current.summary)}</dd>`);
      parts.push(
        `<dt>Temperature</dt><dd>${current.temperature ?? "—"}${units.temperature || "°C"} ` +
          `(feels ${current.feels_like ?? "—"}${units.temperature || "°C"})</dd>`
      );
      parts.push(
        `<dt>Wind</dt><dd>${current.wind_speed ?? "—"} ${units.wind_speed || "km/h"} ` +
          `from ${current.wind_direction ?? "—"}°</dd>`
      );
      parts.push(`<dt>Humidity</dt><dd>${current.humidity ?? "—"}%</dd>`);
      parts.push(`<dt>Cloud</dt><dd>${current.cloud_cover ?? "—"}%</dd>`);
      if (air && air.current) {
        parts.push(
          `<dt>Air quality</dt><dd>${escape(air.band)} · PM2.5 ${air.current.pm2_5 ?? "—"} µg/m³</dd>`
        );
      }
      if (sun && sun.sunrise) {
        parts.push(
          `<dt>Sun</dt><dd>${new Date(sun.sunrise).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` +
            ` → ${new Date(sun.sunset).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</dd>`
        );
      }
      parts.push("</dl>");

      if (weather.daily && weather.daily.length) {
        parts.push('<div class="forecast">');
        weather.daily.slice(0, 7).forEach((day) => {
          parts.push(
            `<div class="day"><div class="d">${dayName(day.date)}</div>` +
              `<div class="t">${Math.round(day.high)}° / ${Math.round(day.low)}°</div>` +
              `<div class="c">${escape((day.summary || "").slice(0, 14))}</div></div>`
          );
        });
        parts.push("</div>");
      }
    } else {
      parts.push('<p class="muted">No weather for this point.</p>');
    }

    parts.push(
      `<p class="muted" style="font-size:11px;margin-top:10px">` +
        `${lat.toFixed(4)}, ${lon.toFixed(4)} · Open-Meteo</p>`
    );

    return parts.join("");
  }

  // ── search ─────────────────────────────────────────────────────────────

  let searchTimer = null;

  function wireEvents() {
    $("atlasSearch").addEventListener("input", (event) => {
      clearTimeout(searchTimer);
      const query = event.target.value.trim();
      if (query.length < 3) {
        $("atlasResults").classList.add("hidden");
        return;
      }
      searchTimer = setTimeout(() => runSearch(query), 420);
    });

    $("atlasSearch").addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        clearTimeout(searchTimer);
        runSearch(event.target.value.trim());
      }
    });

    $("atlasLocate").addEventListener("click", () => locateMe({}));

    $("atlasTogglePanel").addEventListener("click", () => {
      $("atlasPanel").classList.toggle("hidden");
      $("atlasTogglePanel").classList.toggle("on");
      setTimeout(() => state.map.invalidateSize(), 120);
    });

    $("atlasFeedToggle").addEventListener("click", () => {
      $("atlasFeed").classList.toggle("collapsed");
    });

    $("atlasCardClose").addEventListener("click", () => {
      $("atlasCard").classList.add("hidden");
    });

    $("atlasRadarSlider").addEventListener("input", (event) => {
      showRadarFrame(Number(event.target.value));
    });

    document.addEventListener("click", (event) => {
      if (!event.target.closest(".atlas-searchwrap")) {
        $("atlasResults").classList.add("hidden");
      }
    });
  }

  async function runSearch(query) {
    if (!query) return;

    const box = $("atlasResults");
    box.classList.remove("hidden");
    box.innerHTML = '<div class="atlas-result">Searching…</div>';

    try {
      const data = await api("/search?q=" + encodeURIComponent(query));
      box.innerHTML = "";

      if (!data.results.length) {
        box.innerHTML = '<div class="atlas-result">Nothing found.</div>';
        return;
      }

      data.results.forEach((result) => {
        const button = el("button", "atlas-result");
        button.innerHTML =
          `<div>${escape(result.short_name || result.name.split(",")[0])}</div>` +
          `<small>${escape(result.name)}</small>`;

        button.addEventListener("click", () => {
          box.classList.add("hidden");
          $("atlasSearch").value = result.short_name || "";
          state.map.setView([result.lat, result.lon], 13);
          L.circleMarker([result.lat, result.lon], {
            radius: 16, color: "#8fb0ff", weight: 2, fill: false,
          }).addTo(state.map);
        });

        box.appendChild(button);
      });
    } catch (err) {
      box.innerHTML = `<div class="atlas-result">${escape(err.message)}</div>`;
    }
  }

  /*
   * Deep links.
   *
   * "#atlas?base=esri-satellite&layers=wind,img-viirs&lat=31.55&lon=74.34&z=8"
   * reopens exactly the view you left. Handy for a bookmark, and it is how the
   * map is tested.
   */
  function applyDeepLink() {
    const hash = window.location.hash || "";
    const questionMark = hash.indexOf("?");
    if (questionMark === -1) return;

    const params = new URLSearchParams(hash.slice(questionMark + 1));

    const lat = parseFloat(params.get("lat"));
    const lon = parseFloat(params.get("lon"));
    const zoom = parseInt(params.get("z"), 10);

    if (!Number.isNaN(lat) && !Number.isNaN(lon)) {
      state.map.setView([lat, lon], Number.isNaN(zoom) ? 8 : zoom);
    }

    const base = params.get("base");
    if (base) setBase(base);

    const layers = (params.get("layers") || "").split(",").filter(Boolean);
    layers.forEach((id) => {
      if (!state.toggles[id]) {
        const row = document.querySelector(`.switch-row[data-layer="${id}"]`);
        toggleLayer(id, row);
      }
    });
  }

  // ── catalog ────────────────────────────────────────────────────────────

  function applyCatalog(catalog) {
    const capabilities = catalog.capabilities || {};
    const satellites = capabilities.satellites || {};

    if (satellites.explanation) {
      $("atlasSatNote").textContent = satellites.explanation;
    }
  }

  /*
   * Lite mode.
   *
   * On a weak link the expensive parts of the map are satellite imagery,
   * the wind animation and the aircraft refresh. They are switched off
   * automatically and can be turned back on by hand.
   */
  window.addEventListener("harmony:lite", (event) => {
    const lite = Boolean(event.detail && event.detail.lite);
    if (!state.map) return;

    if (lite) {
      ["img-viirs", "img-marble", "img-goes"].forEach((id) => {
        if (state.toggles[id]) {
          state.toggles[id] = false;
          syncSwitch(id, false);
          removeImagery(id);
        }
      });

      ["wind", "flights"].forEach((id) => {
        if (state.toggles[id]) {
          state.toggles[id] = false;
          syncSwitch(id, false);
        }
      });

      clearWind();
      if (state.flightMarkers) state.map.removeLayer(state.flightMarkers);
    }
  });

  window.Atlas = {
    init: init,
    deactivate: deactivate,
    focus: function (lat, lon, zoom) {
      if (state.map) state.map.setView([lat, lon], zoom || 10);
    },
  };
})();
