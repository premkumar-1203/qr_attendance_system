// Gives every browser a random device ID (used for the student one-device rule)
function getDeviceId() {
  let id = null;
  try { id = localStorage.getItem("device_id"); } catch (e) {}
  if (!id) {
    id = "d-" + Date.now().toString(36) + "-" +
         Math.random().toString(36).slice(2, 12) +
         Math.random().toString(36).slice(2, 12);
    try { localStorage.setItem("device_id", id); } catch (e) {}
  }
  return id;
}
const deviceField = document.getElementById("device_id");
if (deviceField) deviceField.value = getDeviceId();
