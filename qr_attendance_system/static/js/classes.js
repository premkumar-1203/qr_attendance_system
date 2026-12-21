// "Use my current location" buttons on the My Classes page
document.querySelectorAll(".use-location").forEach(btn => {
  btn.addEventListener("click", () => {
    const form = btn.closest("form");
    const status = form.querySelector(".loc-status");
    if (!navigator.geolocation) {
      status.textContent = "This browser cannot read your location. Type the coordinates instead.";
      return;
    }
    status.textContent = "Getting your location...";
    navigator.geolocation.getCurrentPosition(pos => {
      form.querySelector(".lat").value = pos.coords.latitude.toFixed(7);
      form.querySelector(".lng").value = pos.coords.longitude.toFixed(7);
      status.textContent = "Location filled in (accuracy about " +
                           Math.round(pos.coords.accuracy) + " m).";
    }, () => {
      status.textContent = "Could not get your location. Allow location access (needs localhost or HTTPS), " +
                           "or type the coordinates from Google Maps.";
    }, { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
  });
});
