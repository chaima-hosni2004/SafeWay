/* Shared HTTP API and WebSocket helpers. */
const API = {
  async post(path, body) {
    const r = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {})});
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || data.error || `HTTP ${r.status}`);
    return data;
  },
  event: (topic, payload = {}) => API.post('/api/event', {topic, payload}),
  async get(path) {
    const r = await fetch(path);
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || data.error || `HTTP ${r.status}`);
    return data;
  },
};

function connect(onState, onStatus) {
  let ws, retry = 500;
  const open = () => {
    ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
    ws.onopen = () => { retry = 500; onStatus && onStatus(true); };
    ws.onmessage = (m) => onState(JSON.parse(m.data));
    ws.onclose = () => { onStatus && onStatus(false); setTimeout(open, retry); retry = Math.min(retry * 2, 5000); };
  };
  open();
}
