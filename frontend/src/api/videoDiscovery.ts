import { ApiError, request } from './tasks'

export type VideoCounter = number | string | null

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
}

export interface VideoSearchResult {
  items: DiscoveryVideo[]
  query: string
  region: 'US'
  date_posted: 'this-week'
  observed_at: string
  skipped_count: number
  duplicate_count: number
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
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
    identities.add(item.video_id)
  }
  return value as DiscoveryVideo[]
}

function decodeResult(value: unknown): VideoSearchResult {
  if (!record(value) || typeof value.query !== 'string' || value.region !== 'US' || value.date_posted !== 'this-week'
    || !timestamp(value.observed_at) || !Number.isSafeInteger(value.skipped_count) || (value.skipped_count as number) < 0
    || !Number.isSafeInteger(value.duplicate_count) || (value.duplicate_count as number) < 0) {
    throw new Error('服务器返回的视频搜索格式无效。')
  }
  return { ...value, items: decodeVideos(value.items) } as VideoSearchResult
}

export async function searchVideos(query: string, signal: AbortSignal): Promise<VideoSearchResult> {
  let value: unknown
  try {
    value = await request('/video-discovery/search', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query }), signal,
    })
  } catch (cause) {
    if (cause instanceof ApiError && cause.status === undefined) {
      throw new Error('搜索连接中断，结果与消耗未确认。')
    }
    throw cause
  }
  const result = decodeResult(value)
  if (result.query !== query.trim()) throw new Error('服务器返回的关键词与本次搜索不一致。')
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
