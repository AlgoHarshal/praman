export async function api(method, url, body) {
  const token = document.querySelector('meta[name="csrf-token"]')?.content;
  const options = {
    method,
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": token,
    },
  };
  if (body !== undefined) {
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error || `Request failed (${response.status})`);
    error.response = response;
    error.data = data;
    throw error;
  }
  return data;
}
