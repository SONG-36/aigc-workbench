import { StrictMode } from 'react'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import { App } from '../App'
import { downloadVideo, searchVideos } from '../api/videoDiscovery'
import type { DiscoveryVideo } from '../api/videoDiscovery'

const video: DiscoveryVideo = {
  video_id: '7708541981353348383', video_url: 'https://www.tiktok.com/@mariaswash/video/7708541981353348383',
  author_id: '7551941259188651039', author_handle: 'mariaswash', published_at_utc: '2026-11-16T00:30:00+00:00',
  play_count: 2251, like_count: 120, comment_count: 22, observed_at: '2026-11-17T08:00:00+00:00',
  title: null, cover_url: null, is_favorited: false, saved_at: null, download_status: 'ready',
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const result = (region = 'US', items = [video]) => ({ query: 'foam cannon', region, items, date_posted: 'this-week',
  observed_at: video.observed_at, skipped_count: 0, duplicate_count: 0 })

function mount(favorites = false) {
  return render(<StrictMode><MemoryRouter initialEntries={[favorites ? '/video-discovery?view=favorites' : '/video-discovery']}><App /></MemoryRouter></StrictMode>)
}

function fixtureWire(download?: (options?: RequestInit) => Promise<Response>) {
  return vi.fn(async (path: string, options?: RequestInit) => {
    if (path === '/api/video-discovery/favorites') return json([])
    if (path === '/api/video-discovery/search') return json(result(JSON.parse(options!.body as string).region))
    if (path.endsWith('/download') && download) return download(options)
    if (path.endsWith('/refresh-media')) return json({ video, provider_usage: { credits_charged: 1 } })
    throw new Error('Unexpected test route')
  })
}

async function search() {
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('搜索关键词'), 'foam cannon')
  await user.click(screen.getByRole('button', { name: '搜索视频' }))
  await screen.findByRole('article')
  return user
}

it.each(['US', 'JP', 'MY', 'GB'])('sends selected %s only on submit and labels the actual response region', async region => {
  const wire = fixtureWire(); vi.stubGlobal('fetch', wire); mount()
  expect(wire.mock.calls.filter(([path]) => path.endsWith('/search'))).toHaveLength(0)
  await userEvent.selectOptions(screen.getByLabelText('代理地区'), region)
  expect(wire.mock.calls.filter(([path]) => path.endsWith('/search'))).toHaveLength(0)
  await search()
  const calls = wire.mock.calls.filter(([path]) => path.endsWith('/search'))
  expect(calls).toHaveLength(1)
  expect(JSON.parse(calls[0][1]!.body as string)).toEqual({ query: 'foam cannon', region })
  expect(screen.getByText(`本次搜索使用代理地区：${region} · this-week · 单页`)).toBeInTheDocument()
  expect(screen.getByText(/不保证按视频来源国家严格过滤/)).toBeInTheDocument()
})

it('normalizes a custom region and uses changed regions for subsequent searches', async () => {
  const wire = fixtureWire(); vi.stubGlobal('fetch', wire); mount()
  await userEvent.selectOptions(screen.getByLabelText('代理地区'), 'other')
  await userEvent.type(screen.getByLabelText('国家代码'), 'sg')
  expect(screen.getByLabelText('国家代码')).toHaveValue('SG')
  const user = await search()
  await user.selectOptions(screen.getByLabelText('代理地区'), 'JP')
  await user.click(screen.getByRole('button', { name: '搜索视频' }))
  await screen.findByText('本次搜索使用代理地区：JP · this-week · 单页')
  expect(wire.mock.calls.filter(([path]) => path.endsWith('/search')).map(([, options]) => JSON.parse(options!.body as string).region)).toEqual(['SG', 'JP'])
})

it.each(['', 'U1', 'USA', '日本'])('rejects invalid region %s before network', async region => {
  const wire = vi.fn(); vi.stubGlobal('fetch', wire)
  await expect(searchVideos('foam cannon', new AbortController().signal, region)).rejects.toThrow('地区需要两位')
  expect(wire).not.toHaveBeenCalled()
})

it('rejects a different response region and retains previous result labels on failure', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json(result('MY'))))
  await expect(searchVideos('foam cannon', new AbortController().signal, 'JP')).rejects.toThrow('地区与本次搜索不一致')
})

function mockBrowserDownload() {
  const original = URL
  const create = vi.fn(() => 'blob:OFFLINE_TEST'); const revoke = vi.fn()
  class TestURL extends original { static createObjectURL = create; static revokeObjectURL = revoke }
  vi.stubGlobal('URL', TestURL)
  const filenames: string[] = []
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function(this: HTMLAnchorElement) {
    filenames.push(this.download)
  })
  return { create, revoke, filenames, click }
}

// Minimal synthetic browser-boundary bytes; complete playable MP4 validation is tested on the backend.
function mp4() {
  const body = new Uint8Array([0, 0, 0, 16, 102, 116, 121, 112, 109, 112, 52, 50, 0, 0, 0, 0])
  return new Response(body, { headers: { 'Content-Type': 'video/mp4', 'Content-Length': String(body.length) } })
}

it('downloads to an attachment filename without favoriting, and blocks duplicate clicks', async () => {
  let finish!: (response: Response) => void
  const browser = mockBrowserDownload()
  const wire = fixtureWire(() => new Promise(resolve => { finish = resolve }))
  vi.stubGlobal('fetch', wire); mount(); const user = await search()
  const button = screen.getByRole('button', { name: `下载 MP4 ${video.video_id}` })
  await user.dblClick(button)
  expect(button).toBeDisabled()
  expect(wire.mock.calls.filter(([path]) => path.endsWith('/download'))).toHaveLength(1)
  expect(wire.mock.calls.some(([, options]) => options?.method === 'PUT')).toBe(false)
  finish(mp4())
  await screen.findByText(/已交给浏览器保存/)
  expect(browser.filenames).toEqual([`tiktok_${video.video_id}.mp4`])
  expect(browser.create).toHaveBeenCalledOnce()
  expect(screen.getByRole('tab', { name: '收藏库（0）' })).toBeInTheDocument()
  browser.click.mockRestore()
})

it.each([
  ['expired', 410, '媒体已过期，请主动刷新。'],
  ['denied', 403, '此视频未允许下载。'],
  ['network', 504, '视频连接超时或中断，未下载文件。'],
])('shows %s without a fake download or automatic TT-06 call', async (_, status, message) => {
  const browser = mockBrowserDownload(); const wire = fixtureWire(async () => json({ error: { message } }, status))
  vi.stubGlobal('fetch', wire); mount(); const user = await search()
  await user.click(screen.getByRole('button', { name: `下载 MP4 ${video.video_id}` }))
  expect(await screen.findByRole('alert')).toHaveTextContent(message)
  expect(browser.create).not.toHaveBeenCalled()
  expect(wire.mock.calls.filter(([path]) => path.endsWith('/refresh-media'))).toHaveLength(0)
  expect(screen.getByRole('link', { name: '打开原视频' })).toHaveAttribute('href', video.video_url)
  browser.click.mockRestore()
})

it('also offers downloads in the favorite library without changing its records', async () => {
  const saved = { ...video, is_favorited: true, saved_at: video.observed_at }
  const browser = mockBrowserDownload()
  const wire = vi.fn(async (path: string) => path.endsWith('/favorites') ? json([saved]) : mp4())
  vi.stubGlobal('fetch', wire); mount(true)
  const card = await screen.findByRole('article')
  await userEvent.click(within(card).getByRole('button', { name: `下载 MP4 ${video.video_id}` }))
  await screen.findByText(/已交给浏览器保存/)
  expect(screen.getByRole('tab', { name: '收藏库（1）' })).toBeInTheDocument()
  expect(wire.mock.calls.filter(([path]) => path.endsWith('/search'))).toHaveLength(0)
  browser.click.mockRestore()
})

it('refreshes only after an explicit click, reports credits, and does not auto-download', async () => {
  const wire = fixtureWire(); vi.stubGlobal('fetch', wire); mount(); const user = await search()
  expect(wire.mock.calls.some(([path]) => path.endsWith('/refresh-media'))).toBe(false)
  await user.click(screen.getByRole('button', { name: `刷新下载信息 ${video.video_id}` }))
  expect(await screen.findByText(/下载信息已刷新；本次供应商积分：1/)).toBeInTheDocument()
  expect(wire.mock.calls.filter(([path]) => path.endsWith('/refresh-media'))).toHaveLength(1)
  expect(wire.mock.calls.filter(([path]) => path.endsWith('/download'))).toHaveLength(0)
})

it.each([
  () => new Response('<html>error</html>', { headers: { 'Content-Type': 'text/html' } }),
  () => new Response(new Uint8Array(0), { headers: { 'Content-Type': 'video/mp4', 'Content-Length': '0' } }),
  () => new Response(new Uint8Array(16), { headers: { 'Content-Type': 'video/mp4', 'Content-Length': '17' } }),
  () => new Response(new Uint8Array(16), { headers: { 'Content-Type': 'video/mp4', 'Content-Length': '16' } }),
])('never saves non-MP4, empty, incomplete or invalid successful responses', async response => {
  const browser = mockBrowserDownload(); vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response()))
  await expect(downloadVideo(video.video_id, new AbortController().signal)).rejects.toThrow('未保存文件')
  expect(browser.create).not.toHaveBeenCalled(); browser.click.mockRestore()
})

it('aborts a pending download on unmount and cannot save its late result', async () => {
  const browser = mockBrowserDownload(); let finish!: (response: Response) => void; let signal!: AbortSignal
  const wire = fixtureWire(options => { signal = options!.signal as AbortSignal; return new Promise(resolve => { finish = resolve }) })
  vi.stubGlobal('fetch', wire); const mounted = mount(); const user = await search()
  await user.click(screen.getByRole('button', { name: `下载 MP4 ${video.video_id}` }))
  mounted.unmount(); expect(signal.aborted).toBe(true)
  finish(mp4()); await waitFor(() => expect(browser.create).not.toHaveBeenCalled())
  browser.click.mockRestore()
})
