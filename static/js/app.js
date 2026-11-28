export async function api(method, url, body) {
  const token = document.querySelector('meta[name="csrf-token"]')?.content;
  const options = {
    method,
    headers: {"X-CSRF-Token": token},
  };
  if (body !== undefined) {
    if (body instanceof FormData) options.body = body;
    else {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
  }
  const response = await fetch(url, options);
  if (response.headers.get("content-type")?.includes("application/pdf")) {
    if (!response.ok) throw new Error(`Request failed (${response.status})`);
    return response.blob();
  }
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error || `Request failed (${response.status})`);
    error.response = response;
    error.data = data;
    throw error;
  }
  return data;
}
