"use strict";
const token = new URLSearchParams(location.hash.slice(1)).get("key") || sessionStorage.getItem("mobileKey") || "";
if (token) sessionStorage.setItem("mobileKey", token);
history.replaceState(null, "", location.pathname);
const input = document.querySelector("#connection");
input.value = token ? `${location.origin}/#key=${token}` : "";
const status = document.querySelector("#status");
if (!token) status.textContent = "Open the private mobile setup link from your Mac to download and connect.";
document.querySelector("#open").onclick = () => { if (token) location.href = `zcoder://connect?link=${encodeURIComponent(input.value)}`; };
document.querySelector("#copy").onclick = async () => {
  if (!token) return;
  try { await navigator.clipboard.writeText(input.value); status.textContent = "Connection link copied."; }
  catch { input.type = "text"; input.select(); status.textContent = document.execCommand("copy") ? "Connection link copied." : "Select and copy the connection link above."; }
};
for (const [platform, filename] of [["android", "z-coder-debug.apk"], ["ipad", "z-coder-unsigned.ipa"]]) {
  document.querySelector(`#${platform}`).onclick = async () => {
    if (!token) return;
    status.textContent = "Preparing download…";
    try {
      const response = await fetch(`/api/downloads/${platform}`, {headers:{Authorization:`Bearer ${token}`}});
      if (!response.ok) throw new Error("Download unavailable. Check the connection link and build on your Mac.");
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a"); link.href = url; link.download = filename; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      status.textContent = "Download ready. Open the file on your device to install or import it.";
    } catch (error) { status.textContent = error.message; }
  };
}
