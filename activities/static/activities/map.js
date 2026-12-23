const map = L.map("map").setView([48.37, 10.9], 12);
const markers = L.featureGroup().addTo(map);

L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-Mitwirkende',
  // OpenStreetMap refuses requests that do not say which site they come from
  referrerPolicy: "strict-origin-when-cross-origin",
}).addTo(map);

// Every location is a <template> with its coordinates and the popup content
function showLocations() {
  markers.clearLayers();
  for (const location of document.querySelectorAll("#results template")) {
    const { lat, lng, name } = location.dataset;
    const marker = L.marker([lat, lng], { title: name, alt: name }).addTo(markers);
    if (location.innerHTML) {
      // Keeps the popup clear of the zoom buttons in the top left corner
      const maxWidth = Math.min(300, map.getSize().x - 120);
      marker.bindPopup(location.innerHTML, { autoPanPaddingTopLeft: [55, 10], minWidth: 200, maxWidth });
    }
  }
  if (markers.getLayers().length) {
    // Without animation, because clicks on a marker get lost while the map is zooming
    map.fitBounds(markers.getBounds(), { padding: [40, 40], maxZoom: 15, animate: false });
  }
}

document.addEventListener("results-updated", showLocations);
showLocations();
