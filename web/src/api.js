const BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

async function parseJson(response) {
  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    throw new Error(detail || `Request failed with status ${response.status}`);
  }
  return response.json();
}

export async function getMeta() {
  const response = await fetch(`${BASE_URL}/meta`);
  return parseJson(response);
}

export async function understand(files, transcript) {
  const form = new FormData();
  for (const file of files) {
    form.append("images", file);
  }
  form.append("transcript", transcript);
  const response = await fetch(`${BASE_URL}/understand`, {
    method: "POST",
    body: form,
  });
  const data = await parseJson(response);
  const source = response.headers.get("X-Hisaab-Source") || "";
  return { ...data, source };
}

export async function claimUi(previewRequest) {
  const response = await fetch(`${BASE_URL}/claim/ui`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(previewRequest),
  });
  return parseJson(response);
}

export async function confirmClaim(payload) {
  const response = await fetch(`${BASE_URL}/claim/confirm`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseJson(response);
}
