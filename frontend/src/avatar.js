export async function readAvatar(file) {
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 2 * 1024 * 1024) {
    throw new Error('请选择 2 MB 以内的 JPG、PNG 或 WebP 图片')
  }
  let bytes
  try { bytes = new Uint8Array(await file.arrayBuffer()) }
  catch { throw new Error('读取图片失败，请重新选择') }
  let binary = ''
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192))
  }
  return 'data:' + file.type + ';base64,' + btoa(binary)
}
