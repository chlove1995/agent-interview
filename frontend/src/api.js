export async function api(path, options = {}, read = response => response.json()) {
  const response = await fetch(`/api${path}`, {
    ...options,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'InterviewBank', ...options.headers },
  })
  if (!response.ok) {
    const result = await response.json().catch(() => null)
    const error = new Error(typeof result?.detail === 'string' ? result.detail : '输入格式有误，请检查后重试')
    error.status = response.status
    if (response.status === 401) window.dispatchEvent(new Event('session-expired'))
    throw error
  }
  return response.status === 204 ? null : read(response)
}
