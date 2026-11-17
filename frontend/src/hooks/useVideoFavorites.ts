import { useCallback, useEffect, useRef, useState } from 'react'
import { addVideoFavorite, listVideoFavorites, removeVideoFavorite } from '../api/videoDiscovery'
import type { DiscoveryVideo } from '../api/videoDiscovery'

/** The server list is authoritative. Every write is followed by a fresh read, including uncertain writes. */
export function useVideoFavorites(view: string) {
  const [items, setItems] = useState<DiscoveryVideo[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [readError, setReadError] = useState('')
  const [writeError, setWriteError] = useState('')
  const [writingId, setWritingId] = useState<string | null>(null)
  const mounted = useRef(false)
  const read = useRef<AbortController | null>(null)
  const write = useRef<AbortController | null>(null)

  const reload = useCallback(async () => {
    if (!mounted.current) return
    read.current?.abort()
    const controller = new AbortController()
    read.current = controller
    setLoading(true)
    setReadError('')
    try {
      const next = await listVideoFavorites(controller.signal)
      if (read.current === controller && !controller.signal.aborted) setItems(next)
    } catch (cause) {
      if (read.current === controller && !controller.signal.aborted) {
        setReadError(cause instanceof Error ? cause.message : '收藏状态读取失败。')
      }
    } finally {
      if (read.current === controller) {
        read.current = null
        setLoading(false)
      }
    }
  }, [])

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      read.current?.abort()
      write.current?.abort()
      read.current = null
      write.current = null
    }
  }, [])

  useEffect(() => { void reload() }, [view, reload])

  async function setFavorite(videoId: string, saved: boolean) {
    if (!mounted.current || write.current || read.current || items === null || readError) return
    const controller = new AbortController()
    write.current = controller
    setWritingId(videoId)
    setWriteError('')
    try {
      try {
        if (saved) await addVideoFavorite(videoId, controller.signal)
        else await removeVideoFavorite(videoId, controller.signal)
      } catch (cause) {
        if (write.current === controller && !controller.signal.aborted) {
          setWriteError((cause instanceof Error ? cause.message : '收藏操作结果未确认。') + ' 已请求重新读取收藏状态，请核对。')
        }
      }
      if (write.current === controller && !controller.signal.aborted) await reload()
    } finally {
      if (write.current === controller) {
        write.current = null
        setWritingId(null)
      }
    }
  }

  return { items, loading, readError, writeError, writingId, reload, setFavorite,
    ready: items !== null && !loading && !readError && writingId === null }
}
