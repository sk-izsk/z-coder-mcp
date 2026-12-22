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

let expiryTimer;
document.getElementById('generate-code').addEventListener('click',async()=>{
  const status=document.getElementById('status');
  try {
    const response=await fetch('/api/pairing/invite',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:'{}'});
    if(!response.ok) throw new Error('Reconnect the setup page first.');
    const invite=await response.json();
    const target=document.getElementById('pair-qr');target.replaceChildren();
    if(invite.qrSvg) {const blob=new Blob([invite.qrSvg],{type:'image/svg+xml'});const url=URL.createObjectURL(blob);const image=new Image();image.alt='Single-use pairing QR';image.width=260;image.height=260;image.onload=()=>URL.revokeObjectURL(url);image.src=url;target.append(image);}
    document.getElementById('pair-code').textContent=invite.code;
    document.getElementById('pair-address').textContent='Computer address: '+invite.address;
    clearInterval(expiryTimer);
    const update=()=>{const left=Math.ceil(invite.expiresAt-Date.now()/1000);document.getElementById('pair-expiry').textContent=left>0?'Pairing code expires in '+Math.floor(left/60)+':'+String(left%60).padStart(2,'0'):'Pairing code expired. Generate a new one. Your computer may still be online.';if(left<=0){target.style.opacity='.2';clearInterval(expiryTimer);}else target.style.opacity='1';};update();expiryTimer=setInterval(update,1000);
  } catch(error) {status.textContent=error.message;}
});

async function computerHealth(){
  const label=document.getElementById('computer-status');
  try {const response=await fetch('/api/health',{headers:{Authorization:'Bearer '+token}});label.textContent=response.ok?'● Computer online':response.status===401?'Device trust required · reopen the private setup link':'Computer unavailable';}
  catch {label.textContent='Computer offline · reconnect the companion. This is separate from code expiry.';}
}
computerHealth();setInterval(computerHealth,15000);
if(token) document.getElementById('generate-code').click();
