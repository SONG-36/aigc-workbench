import { useEffect, useRef, useState } from 'react'
import { searchVideos } from '../api/videoDiscovery'
import type { DiscoveryVideo, VideoCounter, VideoSearchResult } from '../api/videoDiscovery'
import { Icon } from '../components/Icon'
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

function VideoCard({ video }: { video: DiscoveryVideo }) {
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
      </dl>
      <p className="video-identity">视频 ID {video.video_id}</p>
      <a className="button-link" href={video.video_url} target="_blank" rel="noopener noreferrer">打开原视频<Icon name="arrow" /></a>
    </div>
  </article>
}

export function VideoDiscovery() {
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
      if (active.current === controller && !controller.signal.aborted) setResult(next)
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

  return <div className="video-discovery">
    <div className="heading"><div><h1>视频素材</h1><p className="muted">按关键词查找 TikTok 视频，打开原视频查看。</p></div></div>
    <form className="video-search" onSubmit={event => { event.preventDefault(); void search() }}>
      <label htmlFor="video-query">搜索关键词</label>
      <div className="video-search-controls"><input id="video-query" value={query} maxLength={200} required disabled={busy}
        placeholder="例如 foam cannon" onChange={event => setQuery(event.target.value)} />
        <button className="primary" type="submit" disabled={busy || !query.trim()}>{busy ? '正在搜索…' : '搜索视频'}</button></div>
      <p className="muted">US 代理 · this-week · 单页返回。时间以北京时间显示。</p>
    </form>
    {busy && <p role="status" className="loading-line"><Icon name="refresh" className="is-spinning" />正在搜索视频…</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {result && <section aria-label="搜索结果" aria-busy={busy}>
      <div className="video-results-heading"><h2>“{result.query}”的搜索结果</h2><p className="muted">{result.items.length} 条视频</p></div>
      {(result.skipped_count > 0 || result.duplicate_count > 0) && <p className="notice">已跳过 {result.skipped_count} 条无效记录，合并 {result.duplicate_count} 条重复记录。</p>}
      {result.items.length === 0
        ? <div className="empty"><h3>未找到视频</h3><p>可以调整关键词后再次搜索。</p></div>
        : <div className="video-grid">{result.items.map(video => <VideoCard key={video.video_id} video={video} />)}</div>}
    </section>}
  </div>
}
