import { StrictMode } from 'react'
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import { App } from '../App'
import type { DiscoveryVideo, VideoSearchResult } from '../api/videoDiscovery'
import { searchVideos } from '../api/videoDiscovery'

// The first genuine P01 record. Fault cases below are explicit engineering variants.
const video: DiscoveryVideo = {
  video_id: '7708541981353348383', video_url: 'https://www.tiktok.com/@mariaswash/video/7708541981353348383',
  author_id: '7551941259188651039', author_handle: 'mariaswash', published_at_utc: '2026-11-16T00:30:00+00:00',
  play_count: 1612, like_count: 83, comment_count: 16, observed_at: '2026-11-17T08:00:00.000000+00:00',
  title: null, cover_url: null, is_favorited: false, saved_at: null,
}

function result(query = 'foam cannon', items: DiscoveryVideo[] = [video]): VideoSearchResult {
  return { query, items, region: 'US', date_posted: 'this-week', observed_at: video.observed_at, skipped_count: 0, duplicate_count: 0 }
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function stubFetch(wire: (path: string, options?: RequestInit) => Promise<Response>, favorites: DiscoveryVideo[] = []) {
  vi.stubGlobal('fetch', (path: string, options?: RequestInit) => path === '/api/video-discovery/favorites'
    ? Promise.resolve(json(favorites)) : wire(path, options))
}

function mount() {
  return render(<StrictMode><MemoryRouter initialEntries={['/video-discovery']}><App /></MemoryRouter></StrictMode>)
}

async function submit(query = 'foam cannon') {
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('搜索关键词'), query)
  await user.click(screen.getByRole('button', { name: '搜索视频' }))
  return user
}

it('waits for an explicit search under StrictMode and renders historical fields and a clickable original link', async () => {
  const wire = vi.fn().mockResolvedValue(json(result()))
  stubFetch(wire)
  mount()
  expect(wire).not.toHaveBeenCalled()
  expect(screen.getByRole('link', { name: '视频素材' })).toHaveAttribute('aria-current', 'page')
  await submit()
  const card = await screen.findByRole('article', { name: `视频 ${video.video_id}` })
  expect(within(card).getByText('@mariaswash')).toBeInTheDocument()
  expect(within(card).getByText('1,612')).toBeInTheDocument()
  expect(within(card).getByText('83')).toBeInTheDocument()
  expect(within(card).getByText('16')).toBeInTheDocument()
  expect(within(card).getByText('2026/11/16 08:30:00')).toBeInTheDocument()
  expect(within(card).getByText('2026/11/17 16:00:00')).toBeInTheDocument()
  const link = within(card).getByRole('link', { name: '打开原视频' })
  expect(link).toHaveAttribute('href', video.video_url)
  expect(link).toHaveAttribute('target', '_blank')
  expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  expect(wire).toHaveBeenCalledTimes(1)
  expect(wire.mock.calls[0][0]).toBe('/api/video-discovery/search')
  expect(JSON.parse(wire.mock.calls[0][1].body)).toEqual({ query: 'foam cannon', region: 'US' })
  expect(screen.getByRole('button', { name: `收藏视频 ${video.video_id}` })).toBeInTheDocument()
})

it('blocks whitespace input and duplicate clicks while pending, with visible loading feedback', async () => {
  let finish!: (value: Response) => void
  const wire = vi.fn(() => new Promise<Response>(resolve => { finish = resolve }))
  stubFetch(wire)
  mount()
  const input = screen.getByLabelText('搜索关键词')
  fireEvent.change(input, { target: { value: '  ' } })
  expect(screen.getByRole('button', { name: '搜索视频' })).toBeDisabled()
  fireEvent.submit(input.closest('form')!)
  expect(wire).not.toHaveBeenCalled()
  fireEvent.change(input, { target: { value: 'foam cannon' } })
  await userEvent.dblClick(screen.getByRole('button', { name: '搜索视频' }))
  fireEvent.submit(input.closest('form')!)
  expect(wire).toHaveBeenCalledTimes(1)
  expect(screen.getByRole('status')).toHaveTextContent('正在搜索视频')
  expect(input).toBeDisabled()
  finish(json(result()))
  await screen.findByRole('article')
  expect(input).not.toBeDisabled()
})

it('shows empty results after a successful empty response', async () => {
  stubFetch(vi.fn().mockResolvedValue(json(result('foam cannon', []))))
  mount()
  await submit()
  expect(await screen.findByText('未找到视频')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('shows provider failure without automatic retry and retains the submitted keyword', async () => {
  const wire = vi.fn().mockResolvedValue(json({ error: { code: 'VIDEO_PROVIDER_HTTP_ERROR', message: '视频供应商返回 HTTP 429。' } }, 502))
  stubFetch(wire)
  mount()
  await submit()
  expect(await screen.findByRole('alert')).toHaveTextContent('视频供应商返回 HTTP 429。')
  expect(screen.getByLabelText('搜索关键词')).toHaveValue('foam cannon')
  expect(wire).toHaveBeenCalledTimes(1)
  expect(screen.queryByRole('article')).not.toBeInTheDocument()
})

it('shows zero and unknown fields distinctly, preserves the shared-library marker, and formats large counters exactly', async () => {
  const saved = { ...video, saved_at: video.observed_at, is_favorited: true }
  stubFetch(vi.fn().mockResolvedValue(json(result('foam cannon', [{
    ...saved, author_id: null, author_handle: null, published_at_utc: null,
    play_count: 0, like_count: '9223372036854775807', comment_count: null,
  }]))), [saved])
  mount()
  await submit()
  expect(await screen.findByText('作者未知')).toBeInTheDocument()
  expect(screen.getByText('0')).toBeInTheDocument()
  expect(screen.getAllByText('未知')).toHaveLength(2)
  expect(screen.getByText('9,223,372,036,854,775,807')).toBeInTheDocument()
  expect(screen.getByText('已进入团队参考库')).toBeInTheDocument()
})

it('renders an available cover and falls back after an image loading failure', async () => {
  stubFetch(vi.fn().mockResolvedValue(json(result('foam cannon', [{ ...video, cover_url: 'https://example.invalid/cover.jpg' }]))))
  mount()
  await submit()
  const cover = await screen.findByRole('img', { name: '视频封面' })
  expect(cover).toHaveAttribute('src', 'https://example.invalid/cover.jpg')
  fireEvent.error(cover)
  expect(screen.getByText('暂无封面')).toBeInTheDocument()
  expect(screen.queryByRole('img')).not.toBeInTheDocument()
})

it('ignores a late response after leaving and reopening the page, even when transport ignores abort', async () => {
  let first!: (value: Response) => void
  let second!: (value: Response) => void
  const wire = vi.fn().mockImplementationOnce(() => new Promise<Response>(resolve => { first = resolve }))
    .mockImplementationOnce(() => Promise.resolve(json([])))
    .mockImplementationOnce(() => Promise.resolve(json([])))
    .mockImplementationOnce(() => new Promise<Response>(resolve => { second = resolve }))
  stubFetch(wire)
  mount()
  const user = await submit()
  const firstSignal = wire.mock.calls[0][1].signal as AbortSignal
  await user.click(screen.getByRole('link', { name: '任务中心' }))
  expect(firstSignal.aborted).toBe(true)
  await user.click(screen.getByRole('link', { name: '视频素材' }))
  await submit('new keyword')
  await act(async () => { first(json(result())); await Promise.resolve() })
  expect(screen.queryByRole('article')).not.toBeInTheDocument()
  second(json(result('new keyword')))
  expect(await screen.findByRole('heading', { name: '“new keyword”的搜索结果' })).toBeInTheDocument()
  expect(wire.mock.calls.filter(([path]) => path === '/api/video-discovery/search')).toHaveLength(2)
})

it.each([
  { ...video, video_url: 'javascript:alert(1)' },
  { ...video, video_id: 7708541981353348383 },
  { ...video, play_count: -1 },
  { ...video, observed_at: 'invalid time' },
])('rejects malformed video fields before displaying links', async item => {
  stubFetch(vi.fn().mockResolvedValue(json(result('foam cannon', [item as DiscoveryVideo]))))
  await expect(searchVideos('foam cannon', new AbortController().signal)).rejects.toThrow('视频字段无效')
})

it('keeps prior results labeled when the next search fails', async () => {
  const wire = vi.fn().mockResolvedValueOnce(json(result())).mockRejectedValueOnce(new Error('network failed'))
  stubFetch(wire)
  mount()
  const user = await submit()
  await screen.findByRole('article')
  await user.clear(screen.getByLabelText('搜索关键词'))
  await user.type(screen.getByLabelText('搜索关键词'), 'new keyword')
  await user.click(screen.getByRole('button', { name: '搜索视频' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('搜索连接中断，结果与消耗未确认。')
  expect(screen.getByRole('heading', { name: '“foam cannon”的搜索结果' })).toBeInTheDocument()
})
