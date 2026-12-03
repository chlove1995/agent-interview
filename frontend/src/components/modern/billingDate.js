export const formatDate = value => {
  const timestamp = /^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?$/.test(value) ? value.replace(' ', 'T') + 'Z' : value
  return new Date(timestamp).toLocaleString('zh-CN')
}
