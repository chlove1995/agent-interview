export async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    ...options,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'InterviewBank', ...options.headers },
  })
  const result = response.status === 204 ? null : await response.json()
  if (!response.ok) {
    const error = new Error(typeof result?.detail === 'string' ? result.detail : '输入格式有误，请检查后重试')
    error.status = response.status
    if (response.status === 401) window.dispatchEvent(new Event('session-expired'))
    throw error
  }
  return result
}
