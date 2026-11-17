import { ApiError, request } from './tasks'

export type VideoCounter = number | string | null
export type VideoDownloadStatus = 'ready' | 'restricted' | 'unknown' | 'unavailable' | 'expired' | 'needs_refresh'

export interface DiscoveryVideo {
  video_id: string
  video_url: string
  author_id: string | null
  author_handle: string | null
  published_at_utc: string | null
  play_count: VideoCounter
  like_count: VideoCounter
  comment_count: VideoCounter
  observed_at: string
  is_favorited: boolean
  saved_at: string | null
  cover_url: string | null
  title: string | null
  download_status?: VideoDownloadStatus
}

export interface VideoSearchResult {
  items: DiscoveryVideo[]
  query: string
  region: string
  date_posted: 'this-week'
  observed_at: string
  skipped_count: number
  duplicate_count: number
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function normalizeRegion(region: string): string {
  if (!/^[a-zA-Z]{2}$/.test(region.trim())) throw new Error('地区需要两位英文字母国家代码。')
  return region.trim().toUpperCase()
}

function nullableText(value: unknown): value is string | null {
  return value === null || typeof value === 'string'
}

function timestamp(value: unknown): value is string {
  return typeof value === 'string' && Number.isFinite(Date.parse(value))
}

function counter(value: unknown): value is VideoCounter {
  return value === null || (typeof value === 'number' && Number.isSafeInteger(value) && value >= 0)
    || (typeof value === 'string' && /^[0-9]{1,19}$/.test(value) && BigInt(value) <= 9223372036854775807n)
}

function safeUrl(value: unknown, videoId?: string): value is string {
  if (typeof value !== 'string' || /\s/.test(value)) return false
  try {
    const url = new URL(value)
    if (url.protocol !== 'https:' || url.username || url.password || url.port) return false
    return videoId === undefined || ((url.hostname === 'tiktok.com' || url.hostname.endsWith('.tiktok.com'))
      && new RegExp(`^/@[^/]+/video/${videoId}/?$`).test(url.pathname) && !url.search && !url.hash)
  } catch { return false }
}

function decodeVideos(value: unknown): DiscoveryVideo[] {
  if (!Array.isArray(value)) throw new Error('服务器返回的视频列表格式无效。')
  const identities = new Set<string>()
  for (const item of value) {
    if (!record(item) || typeof item.video_id !== 'string' || !/^[0-9]{1,64}$/.test(item.video_id)
      || identities.has(item.video_id) || !safeUrl(item.video_url, item.video_id)
      || !nullableText(item.author_id) || !nullableText(item.author_handle) || !nullableText(item.title)
      || !(item.published_at_utc === null || timestamp(item.published_at_utc)) || !timestamp(item.observed_at)
      || !counter(item.play_count) || !counter(item.like_count) || !counter(item.comment_count)
      || typeof item.is_favorited !== 'boolean' || !(item.cover_url === null || safeUrl(item.cover_url))
      || !(item.saved_at === null || timestamp(item.saved_at)) || item.is_favorited !== (item.saved_at !== null)) {
      throw new Error('服务器返回的视频字段无效，未展示该批结果。')
    }
    if (item.download_status !== undefined && !['ready', 'restricted', 'unknown', 'unavailable', 'expired', 'needs_refresh'].includes(item.download_status as string)) {
      throw new Error('服务器返回的下载状态无效。')
    }
    identities.add(item.video_id)
  }
  return value as DiscoveryVideo[]
}

function decodeResult(value: unknown): VideoSearchResult {
  if (!record(value) || typeof value.query !== 'string' || typeof value.region !== 'string' || !/^[A-Z]{2}$/.test(value.region) || value.date_posted !== 'this-week'
    || !timestamp(value.observed_at) || !Number.isSafeInteger(value.skipped_count) || (value.skipped_count as number) < 0
    || !Number.isSafeInteger(value.duplicate_count) || (value.duplicate_count as number) < 0) {
    throw new Error('服务器返回的视频搜索格式无效。')
  }
  return { ...value, items: decodeVideos(value.items) } as VideoSearchResult
}

export async function searchVideos(query: string, signal: AbortSignal, region = 'US'): Promise<VideoSearchResult> {
  region = normalizeRegion(region)
  let value: unknown
  try {
    value = await request('/video-discovery/search', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, region }), signal,
    })
  } catch (cause) {
    if (cause instanceof ApiError && cause.status === undefined) {
      throw new Error('搜索连接中断，结果与消耗未确认。')
    }
    throw cause
  }
  const result = decodeResult(value)
  if (result.query !== query.trim()) throw new Error('服务器返回的关键词与本次搜索不一致。')
  if (result.region !== region) throw new Error('服务器返回的地区与本次搜索不一致。')
  return result
}

export async function listVideoFavorites(signal: AbortSignal): Promise<DiscoveryVideo[]> {
  const items = decodeVideos(await request('/video-discovery/favorites', { signal }))
  if (items.some(item => !item.is_favorited)) throw new Error('服务器返回的收藏状态无效。')
  return items
}

export async function addVideoFavorite(videoId: string, signal: AbortSignal): Promise<void> {
  const [saved] = decodeVideos([await request(`/video-discovery/favorites/${encodeURIComponent(videoId)}`, { method: 'PUT', signal })])
  if (saved.video_id !== videoId || !saved.is_favorited) throw new Error('服务器未确认本次收藏，请核对状态。')
}

export async function removeVideoFavorite(videoId: string, signal: AbortSignal): Promise<void> {
  await request(`/video-discovery/favorites/${encodeURIComponent(videoId)}`, { method: 'DELETE', signal })
}

export async function refreshVideoMedia(videoId: string, signal: AbortSignal): Promise<{ video: DiscoveryVideo; credits: number | null }> {
  const value = await request(`/video-discovery/videos/${encodeURIComponent(videoId)}/refresh-media`, { method: 'POST', signal })
  if (!record(value)) throw new Error('服务器返回的下载信息无效。')
  const [video] = decodeVideos([value.video])
  if (video.video_id !== videoId) throw new Error('服务器返回的视频身份不一致。')
  const usage = record(value.provider_usage) ? value.provider_usage : {}
  const credits = typeof usage.credits_charged === 'number' && Number.isSafeInteger(usage.credits_charged) && usage.credits_charged >= 0 ? usage.credits_charged : null
  return { video, credits }
}

export async function downloadVideo(videoId: string, signal: AbortSignal): Promise<void> {
  if (!/^[0-9]{1,64}$/.test(videoId)) throw new Error('视频 ID 格式无效。')
  let response: Response
  try {
    response = await fetch(`/api/video-discovery/videos/${encodeURIComponent(videoId)}/download`, { method: 'POST', signal })
  } catch { throw new Error('视频下载连接中断，未保存文件。') }
  if (!response.ok) {
    let message = '视频下载失败，未保存文件。'
    try { message = (await response.json()).error?.message || message } catch { /* Fixed fallback; never download an error body. */ }
    throw new Error(message)
  }
  if (response.headers.get('content-type')?.split(';')[0] !== 'video/mp4') throw new Error('服务器未返回 MP4，未保存文件。')
  const declared = Number(response.headers.get('content-length'))
  if (!Number.isSafeInteger(declared) || declared <= 0 || declared > 100 * 1024 * 1024) throw new Error('视频大小无效，未保存文件。')
  let blob: Blob
  try { blob = await response.blob() } catch { throw new Error('视频下载中断，未保存不完整文件。') }
  if (signal.aborted) throw new Error('下载已取消。')
  if (blob.size !== declared || blob.size < 12) throw new Error('视频接收不完整，未保存文件。')
  const head = new Uint8Array(await blob.slice(0, 12).arrayBuffer())
  if (signal.aborted) throw new Error('下载已取消。')
  if (String.fromCharCode(...head.slice(4, 8)) !== 'ftyp') throw new Error('视频格式无效，未保存文件。')
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url; anchor.download = `tiktok_${videoId}.mp4`
  document.body.appendChild(anchor)
  try { anchor.click() } finally {
    anchor.remove()
    // Give the browser time to take ownership of the Blob before releasing its URL.
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
  }
}
