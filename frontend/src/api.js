// Small wrapper around fetch: adds the JWT and turns API errors into readable messages.

const TOKEN_KEY = "surplusroute.token";

export function loadToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function saveToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable: the token stays in memory only */
  }
}

// Reads the role and organisation from the token (the server still checks the signature).
export function decodeToken(token) {
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    if (payload.exp * 1000 < Date.now()) return null;
    return { userId: payload.sub, role: payload.role, organisationId: payload.org };
  } catch {
    return null;
  }
}

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const UNAVAILABLE = "This part of SurplusRoute is temporarily unavailable. Please try again in a moment.";

export async function api(path, { token, method = "GET", body } = {}) {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Cannot reach SurplusRoute. Check your internet connection and try again.");
  }
  const data = await response.json().catch(() => null);
  if ([502, 503, 504].includes(response.status)) throw new ApiError(response.status, UNAVAILABLE);
  if (response.status === 401 && token) {
    try { localStorage.removeItem("surplusroute.token"); } catch { /* ignore */ }
    throw new ApiError(401, "Your session has expired. Please sign in again.");
  }
  if (!response.ok) {
    const detail = Array.isArray(data?.detail) ? data.detail.map((d) => d.msg).join(", ") : data?.detail;
    throw new ApiError(response.status, detail || `Request failed (${response.status})`);
  }
  return data;
}
