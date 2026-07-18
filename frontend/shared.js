function startClock(){
  const el = document.getElementById('clock');
  if(!el) return;
  function tick(){
    const d = new Date();
    el.textContent = String(d.getHours()).padStart(2,'0') + ':' + String(d.getMinutes()).padStart(2,'0');
  }
  tick(); setInterval(tick, 10000);
}

function fillTicker(items){
  const track = document.getElementById('tickerTrack');
  if(!track) return;
  [...items, ...items].forEach(t => {
    const s = document.createElement('span');
    s.className = 'ticker-item';
    s.innerHTML = '<i></i>' + t;
    track.appendChild(s);
  });
}

document.addEventListener('DOMContentLoaded', startClock);
