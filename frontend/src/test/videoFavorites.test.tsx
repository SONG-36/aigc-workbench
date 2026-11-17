import { StrictMode } from 'react'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import { App } from '../App'
import type { DiscoveryVideo } from '../api/videoDiscovery'

const first: DiscoveryVideo = {
  video_id: '7708541981353348383', video_url: 'https://www.tiktok.com/@mariaswash/video/7708541981353348383',
  author_id: '7551941259188651039', author_handle: 'mariaswash', published_at_utc: '2026-11-16T00:30:00+00:00',
  play_count: 1612, like_count: 83, comment_count: 16, observed_at: '2026-11-17T08:00:00+00:00',
  title: null, cover_url: null, is_favorited: false, saved_at: null,
}
const second: DiscoveryVideo = { ...first, video_id: '7706477316364455181', author_handle: 'angels_wash',
  video_url: 'https://www.tiktok.com/@angels_wash/video/7706477316364455181', play_count: 1177, like_count: 43, comment_count: 6 }

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

class LibraryHttp {
  saved = new Map<string, string>()
  videos = [first, second]
  searches = 0
  writes: string[] = []

  collection() {
    return this.videos.filter(video => this.saved.has(video.video_id)).map(video => ({
      ...video, is_favorited: true, saved_at: this.saved.get(video.video_id)!,
    })).sort((a, b) => b.saved_at.localeCompare(a.saved_at))
  }

  searchResult(query: string) {
    return { query, items: this.videos.map(video => ({ ...video,
      is_favorited: this.saved.has(video.video_id), saved_at: this.saved.get(video.video_id) ?? null })),
      region: 'US', date_posted: 'this-week', observed_at: first.observed_at, skipped_count: 0, duplicate_count: 0 }
  }

  handle = async (path: string, options?: RequestInit): Promise<Response> => {
    if (path === '/api/video-discovery/search') {
      this.searches += 1
      return json(this.searchResult(JSON.parse(options!.body as string).query))
    }
    if (path === '/api/video-discovery/favorites') return json(this.collection())
    const identity = path.split('/').pop()!
    this.writes.push(options!.method!)
    if (options?.method === 'PUT') {
      if (!this.saved.has(identity)) this.saved.set(identity, `2026-11-17T08:00:0${this.saved.size}+00:00`)
      return json(this.collection().find(video => video.video_id === identity))
    }
    if (options?.method === 'DELETE') {
      this.saved.delete(identity)
      return new Response(null, { status: 204 })
    }
    throw new Error('Unexpected fixture route ' + path)
  }
}

function mount(path = '/video-discovery') {
  return render(<StrictMode><MemoryRouter initialEntries={[path]}><App /></MemoryRouter></StrictMode>)
}

async function search(query = 'foam cannon') {
  const user = userEvent.setup()
  const input = screen.getByLabelText('搜索关键词')
  await user.clear(input)
  await user.type(input, query)
  await user.click(screen.getByRole('button', { name: '搜索视频' }))
  await screen.findByRole('heading', { name: `“${query}”的搜索结果` })
  await waitFor(() => expect(screen.queryByText('正在读取收藏状态…')).not.toBeInTheDocument())
  return user
}

function saveButton(identity = first.video_id) {
  return screen.getByRole('button', { name: `收藏视频 ${identity}` })
}

function cancelButton(identity = first.video_id) {
  return screen.getByRole('button', { name: `取消收藏 ${identity}` })
}

it('syncs collect, hidden results, shared library, cancel and restoration without a new search', async () => {
  const server = new LibraryHttp()
  vi.stubGlobal('fetch', vi.fn(server.handle))
  mount()
  const user = await search()
  expect(screen.getByRole('checkbox', { name: '隐藏已收藏' })).not.toBeChecked()
  await user.click(screen.getByRole('checkbox', { name: '隐藏已收藏' }))
  await user.click(saveButton())
  await waitFor(() => expect(screen.queryByRole('article', { name: `视频 ${first.video_id}` })).not.toBeInTheDocument())
  expect(screen.getAllByRole('article')).toHaveLength(1)
  await user.click(screen.getByRole('tab', { name: /收藏库/ }))
  const card = await screen.findByRole('article', { name: `视频 ${first.video_id}` })
  expect(within(card).getByText('已进入团队参考库')).toBeInTheDocument()
  expect(within(card).getByText('收藏时间')).toBeInTheDocument()
  expect(within(card).getByRole('link', { name: '打开原视频' })).toHaveAttribute('href', first.video_url)
  await waitFor(() => expect(cancelButton()).not.toBeDisabled())
  await user.click(cancelButton())
  expect(await screen.findByText('收藏库暂无视频')).toBeInTheDocument()
  await user.click(screen.getByRole('tab', { name: '发现视频' }))
  expect(await screen.findAllByRole('article')).toHaveLength(2)
  expect(server.searches).toBe(1)
  expect(server.writes).toEqual(['PUT', 'DELETE'])
})

it('retains exact favorite identity and first saved time across keywords', async () => {
  const server = new LibraryHttp()
  vi.stubGlobal('fetch', vi.fn(server.handle))
  mount()
  const user = await search()
  await user.click(saveButton())
  await waitFor(() => expect(cancelButton()).not.toBeDisabled())
  const savedAt = server.saved.get(first.video_id)
  await search('another keyword')
  expect(cancelButton()).toHaveAttribute('aria-pressed', 'true')
  await user.click(screen.getByRole('tab', { name: /收藏库/ }))
  expect(await screen.findAllByRole('article')).toHaveLength(1)
  expect(server.saved.get(first.video_id)).toBe(savedAt)
  expect(server.searches).toBe(2)
})

it('restores the favorite view after remount and uses server ordering without searching', async () => {
  const server = new LibraryHttp()
  server.saved.set(first.video_id, '2026-11-17T08:00:00+00:00')
  server.saved.set(second.video_id, '2026-11-17T08:01:00+00:00')
  vi.stubGlobal('fetch', vi.fn(server.handle))
  const page = mount('/video-discovery?view=favorites')
  expect((await screen.findAllByRole('article'))[0]).toHaveAttribute('aria-label', `视频 ${second.video_id}`)
  page.unmount()
  mount('/video-discovery?view=favorites')
  expect(await screen.findAllByRole('article')).toHaveLength(2)
  expect(screen.queryByLabelText('搜索关键词')).not.toBeInTheDocument()
  expect(server.searches).toBe(0)
})

it('locks repeated writes and waits for server confirmation before showing a saved state', async () => {
  const server = new LibraryHttp()
  let release!: (response: Response) => void
  let putCalls = 0
  vi.stubGlobal('fetch', vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === 'PUT') {
      putCalls += 1
      return new Promise<Response>(resolve => { release = resolve })
    }
    return server.handle(path, options)
  }))
  mount()
  const user = await search()
  await user.dblClick(saveButton())
  expect(putCalls).toBe(1)
  expect(screen.getByRole('button', { name: `收藏视频 ${first.video_id}` })).toBeDisabled()
  expect(screen.queryByText('已进入团队参考库')).not.toBeInTheDocument()
  server.saved.set(first.video_id, first.observed_at)
  release(json(server.collection()[0]))
  await waitFor(() => expect(cancelButton()).not.toBeDisabled())
  expect(screen.getByText('已进入团队参考库')).toBeInTheDocument()
})

it('reconciles a committed write after its response is lost, without replaying PUT', async () => {
  const server = new LibraryHttp()
  vi.stubGlobal('fetch', vi.fn(async (path: string, options?: RequestInit) => {
    const response = await server.handle(path, options)
    if (options?.method === 'PUT') throw new Error('TEST_ONLY lost response')
    return response
  }))
  mount()
  const user = await search()
  await user.click(saveButton())
  await waitFor(() => expect(cancelButton()).not.toBeDisabled())
  expect(screen.getByRole('alert')).toHaveTextContent('已请求重新读取收藏状态')
  expect(server.writes).toEqual(['PUT'])
  expect(server.searches).toBe(1)
})

it('keeps an unsuccessful write unsaved after re-reading the server', async () => {
  const server = new LibraryHttp()
  let failedWrites = 0
  vi.stubGlobal('fetch', vi.fn((path: string, options?: RequestInit) => {
    if (options?.method === 'PUT') {
      failedWrites += 1
      return Promise.resolve(json({ error: { message: '收藏写入失败。' } }, 503))
    }
    return server.handle(path, options)
  }))
  mount()
  const user = await search()
  await user.click(saveButton())
  await waitFor(() => expect(saveButton()).not.toBeDisabled())
  expect(screen.getByRole('alert')).toHaveTextContent('收藏写入失败')
  expect(screen.queryByText('已进入团队参考库')).not.toBeInTheDocument()
  expect(server.saved.size).toBe(0)
  expect(failedWrites).toBe(1)
})

it('locks uncertain state when reconciliation fails and retries only the read', async () => {
  const server = new LibraryHttp()
  let failReads = false
  vi.stubGlobal('fetch', vi.fn(async (path: string, options?: RequestInit) => {
    if (path === '/api/video-discovery/favorites' && failReads) return json({ error: { message: '读取失败。' } }, 503)
    const response = await server.handle(path, options)
    if (options?.method === 'PUT') {
      failReads = true
      throw new Error('TEST_ONLY lost response')
    }
    return response
  }))
  mount()
  const user = await search()
  await user.click(saveButton())
  expect(await screen.findByRole('button', { name: '重新读取收藏状态' })).toBeInTheDocument()
  expect(saveButton()).toBeDisabled()
  expect(screen.queryByText('已进入团队参考库')).not.toBeInTheDocument()
  failReads = false
  await user.click(screen.getByRole('button', { name: '重新读取收藏状态' }))
  await waitFor(() => expect(cancelButton()).not.toBeDisabled())
  expect(server.writes).toEqual(['PUT'])
})

it('ignores a stale list response after a newer view read', async () => {
  const server = new LibraryHttp()
  let held = false
  let release!: (response: Response) => void
  vi.stubGlobal('fetch', vi.fn((path: string, options?: RequestInit) => {
    if (path === '/api/video-discovery/favorites' && held) {
      held = false
      return new Promise<Response>(resolve => { release = resolve })
    }
    return server.handle(path, options)
  }))
  mount()
  const user = await search()
  await user.click(saveButton())
  await waitFor(() => expect(cancelButton()).not.toBeDisabled())
  const stale = server.collection()
  held = true
  await user.click(screen.getByRole('tab', { name: /收藏库/ }))
  server.saved.clear()
  await user.click(screen.getByRole('tab', { name: '发现视频' }))
  await waitFor(() => expect(saveButton()).not.toBeDisabled())
  await act(async () => { release(json(stale)); await Promise.resolve() })
  expect(screen.queryByText('已进入团队参考库')).not.toBeInTheDocument()
})

it('keeps a concurrent favorite authoritative when an older search result arrives', async () => {
  const server = new LibraryHttp()
  let release!: (response: Response) => void
  vi.stubGlobal('fetch', vi.fn((path: string, options?: RequestInit) => {
    if (path === '/api/video-discovery/search' && server.searches === 1) {
      server.searches += 1
      return new Promise<Response>(resolve => { release = resolve })
    }
    return server.handle(path, options)
  }))
  mount()
  const user = await search()
  await user.clear(screen.getByLabelText('搜索关键词'))
  await user.type(screen.getByLabelText('搜索关键词'), 'other keyword')
  await user.click(screen.getByRole('button', { name: '搜索视频' }))
  const stale = server.searchResult('other keyword')
  await user.click(saveButton())
  await waitFor(() => expect(cancelButton()).not.toBeDisabled())
  await act(async () => { release(json(stale)); await Promise.resolve() })
  await screen.findByRole('heading', { name: '“other keyword”的搜索结果' })
  await waitFor(() => expect(cancelButton()).not.toBeDisabled())
  expect(screen.getByText('已进入团队参考库')).toBeInTheDocument()
  expect(server.writes).toEqual(['PUT'])
})
