import {api} from './app.js';
const eventId = window.historyEventId;
const summary = document.getElementById('history-summary');
const message = document.getElementById('history-message');
const count = document.getElementById('summary-count');
function showError(error) { message.textContent = error.data?.error || Object.values(error.data?.errors || {})[0] || error.message; }
function updateCount() { count.textContent = `${summary.value.length} / 5000`; }
summary.addEventListener('input', updateCount);
updateCount();
document.getElementById('save-summary').addEventListener('click', async () => {
  try { await api('POST', `/history/${eventId}/summary`, {text: summary.value}); location.reload(); }
  catch (error) { showError(error); }
});
document.getElementById('attachment-form').addEventListener('submit', async event => {
  event.preventDefault();
  try { await api('POST', `/history/${eventId}/attachment`, new FormData(event.target)); location.reload(); }
  catch (error) { showError(error); }
});
document.querySelectorAll('.delete-attachment').forEach(button => button.addEventListener('click', async () => {
  try { await api('DELETE', `/api/history/attachment/${button.dataset.id}`); location.reload(); }
  catch (error) { showError(error); }
}));
