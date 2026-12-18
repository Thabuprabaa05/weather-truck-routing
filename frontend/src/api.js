const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

export async function analyze(payload) {
  let res;
  try {
    res = await fetch(`${API}/api/analyze/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new Error(`Can't reach the API at ${API}. Is the Django server running?`);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Server error (${res.status}). Check the Django terminal.`);
  return data;
}