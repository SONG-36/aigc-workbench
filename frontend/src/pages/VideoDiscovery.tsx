import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { searchVideos } from '../api/videoDiscovery'
import type { DiscoveryVideo, VideoCounter, VideoSearchResult } from '../api/videoDiscovery'
import { Icon } from '../components/Icon'
import { useVideoFavorites } from '../hooks/useVideoFavorites'
import '../styles/video-discovery.css'

function Cover({ url }: { url: string | null }) {
  const [failed, setFailed] = useState(false)
  return <div className="video-cover">
    {url && !failed
      ? <img src={url} alt="视频封面" loading="lazy" referrerPolicy="no-referrer" onError={() => setFailed(true)} />
      : <div className="video-cover-placeholder"><Icon name="image" /><span>暂无封面</span></div>}
  </div>
}

function dateLabel(value: string | null) {
  return value === null ? '未知' : new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
}

function countLabel(value: VideoCounter) {
  return value === null ? '未知' : BigInt(value).toLocaleString('zh-CN')
}

function VideoCard({ video, locked, writing, onFavorite }: {
  video: DiscoveryVideo; locked: boolean; writing: boolean;
  onFavorite: (id: string, saved: boolean) => Promise<void>
}) {
  const author = video.author_handle ? `@${video.author_handle}` : video.author_id || '作者未知'
  return <article className="video-card" aria-label={`视频 ${video.video_id}`}>
    <Cover key={video.cover_url} url={video.cover_url} />
    <div className="video-card-content">
      <div className="video-card-heading"><h2>{author}</h2>{video.is_favorited && <span className="pill pill--success">已进入团队参考库</span>}</div>
      {video.title && <p className="video-description">{video.title}</p>}
      <dl className="video-metadata">
        <div><dt>发布时间</dt><dd>{dateLabel(video.published_at_utc)}</dd></div>
        <div className="video-counts">
          <div><dt>播放量</dt><dd>{countLabel(video.play_count)}</dd></div>
          <div><dt>点赞量</dt><dd>{countLabel(video.like_count)}</dd></div>
          <div><dt>评论量</dt><dd>{countLabel(video.comment_count)}</dd></div>
        </div>
        <div><dt>采集时间</dt><dd>{dateLabel(video.observed_at)}</dd></div>
        {video.saved_at && <div><dt>收藏时间</dt><dd>{dateLabel(video.saved_at)}</dd></div>}
      </dl>
      <p className="video-identity">视频 ID {video.video_id}</p>
      <div className="video-card-actions">
        <a className="button-link" href={video.video_url} target="_blank" rel="noopener noreferrer">打开原视频<Icon name="arrow" /></a>
        <button type="button" disabled={locked} aria-pressed={video.is_favorited}
          aria-label={`${video.is_favorited ? '取消收藏' : '收藏视频'} ${video.video_id}`}
          onClick={() => { void onFavorite(video.video_id, !video.is_favorited) }}>
          {writing ? '正在保存…' : video.is_favorited ? '取消收藏' : '收藏视频'}
        </button>
      </div>
    </div>
  </article>
}

export function VideoDiscovery() {
  const [params, setParams] = useSearchParams()
  const view = params.get('view') === 'favorites' ? 'favorites' : 'discover'
  const library = useVideoFavorites(view)
  const [hideSaved, setHideSaved] = useState(false)
  const [query, setQuery] = useState('')
  const [result, setResult] = useState<VideoSearchResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const active = useRef<AbortController | null>(null)

  useEffect(() => () => {
    active.current?.abort()
    active.current = null
  }, [])

  async function search() {
    if (active.current || !query.trim()) return
    const controller = new AbortController()
    active.current = controller
    setBusy(true)
    setError('')
    try {
      const next = await searchVideos(query.trim(), controller.signal)
      if (active.current === controller && !controller.signal.aborted) {
        setResult(next)
        void library.reload()
      }
    } catch (cause) {
      if (active.current === controller && !controller.signal.aborted) {
        setError(cause instanceof Error ? cause.message : '视频搜索失败。')
      }
    } finally {
      if (active.current === controller) {
        active.current = null
        setBusy(false)
      }
    }
  }

  const saved = new Map((library.items || []).map(item => [item.video_id, item]))
  const searchItems = (result?.items || []).map(video => {
    if (library.items === null) return video
    return { ...video, is_favorited: saved.has(video.video_id), saved_at: saved.get(video.video_id)?.saved_at ?? null }
  })
  const visible = searchItems.filter(video => !hideSaved || !video.is_favorited)

  return <div className="video-discovery">
    <div className="heading"><div><h1>视频素材</h1><p className="muted">按关键词查找 TikTok 视频，打开原视频查看。</p></div></div>
    <div className="video-views" role="tablist" aria-label="视频素材视图">
      <button id="video-discover-tab" type="button" role="tab" aria-selected={view === 'discover'} aria-controls="video-view"
        onClick={() => setParams({})}>发现视频</button>
      <button id="video-favorites-tab" type="button" role="tab" aria-selected={view === 'favorites'} aria-controls="video-view"
        onClick={() => setParams({ view: 'favorites' })}>收藏库{library.items !== null && `（${library.items.length}）`}</button>
    </div>
    {library.loading && <p role="status" className="loading-line">正在读取收藏状态…</p>}
    {library.readError && <div className="error"><p role="alert">收藏状态未确认。{library.readError}</p>
      <button type="button" disabled={library.loading || library.writingId !== null} onClick={() => { void library.reload() }}>重新读取收藏状态</button></div>}
    {library.writeError && <p role="alert" className="error">{library.writeError}</p>}
    <div id="video-view" role="tabpanel" aria-labelledby={view === 'discover' ? 'video-discover-tab' : 'video-favorites-tab'}>
    {view === 'discover' ? <><form className="video-search" onSubmit={event => { event.preventDefault(); void search() }}>
      <label htmlFor="video-query">搜索关键词</label>
      <div className="video-search-controls"><input id="video-query" value={query} maxLength={200} required disabled={busy}
        placeholder="例如 foam cannon" onChange={event => setQuery(event.target.value)} />
        <button className="primary" type="submit" disabled={busy || !query.trim()}>{busy ? '正在搜索…' : '搜索视频'}</button></div>
      <p className="muted">US 代理 · this-week · 单页返回。时间以北京时间显示。</p>
    </form>
    {busy && <p role="status" className="loading-line"><Icon name="refresh" className="is-spinning" />正在搜索视频…</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {result && <section aria-label="搜索结果" aria-busy={busy}>
      <div className="video-results-heading"><h2>“{result.query}”的搜索结果</h2><p className="muted">显示 {visible.length} / {result.items.length} 条视频</p>
        <label className="video-hide-saved"><input type="checkbox" checked={hideSaved} onChange={event => setHideSaved(event.target.checked)} />隐藏已收藏</label></div>
      {(result.skipped_count > 0 || result.duplicate_count > 0) && <p className="notice">已跳过 {result.skipped_count} 条无效记录，合并 {result.duplicate_count} 条重复记录。</p>}
      {visible.length === 0
        ? <div className="empty"><h3>{result.items.length === 0 ? '未找到视频' : '当前结果均已收藏'}</h3>
          <p>{result.items.length === 0 ? '可以调整关键词后再次搜索。' : '关闭隐藏开关可查看全部结果。'}</p></div>
        : <div className="video-grid">{visible.map(video => <VideoCard key={video.video_id} video={video}
          locked={!library.ready} writing={library.writingId === video.video_id} onFavorite={library.setFavorite} />)}</div>}
    </section>}</> : <section aria-label="团队收藏库">
      <div className="video-results-heading"><div><h2>团队收藏库</h2><p className="muted">已进入团队参考库的视频，按收藏时间倒序。</p></div>
        <button type="button" disabled={library.loading || library.writingId !== null} onClick={() => { void library.reload() }}>刷新收藏库</button></div>
      {library.items?.length === 0 && !library.loading && !library.readError && <div className="empty"><h3>收藏库暂无视频</h3><p>在发现视频中收藏，即可加入团队参考库。</p></div>}
      <div className="video-grid">{(library.items || []).map(video => <VideoCard key={video.video_id} video={video}
        locked={!library.ready} writing={library.writingId === video.video_id} onFavorite={library.setFavorite} />)}</div>
    </section>}
    </div>
  </div>
}
