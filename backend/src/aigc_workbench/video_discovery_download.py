"""Permission-gated, bounded MP4 retrieval. Signed URLs never leave the server."""
from datetime import datetime
from hashlib import md5, sha256
import http.client
import ipaddress
import re
import socket
import ssl
import tempfile
from threading import BoundedSemaphore
import time
from urllib.parse import parse_qs, urljoin, urlsplit

from .video_discovery import VideoDiscoveryError, VideoMedia

MAX_VIDEO_BYTES = 100 * 1024 * 1024
MEDIA_TTL_SECONDS = 3600
TOTAL_TIMEOUT = 120
TRUSTED_DOMAINS = ('tiktokcdn.com', 'tiktokcdn-us.com', 'tiktokcdn-eu.com', 'tiktokv.com', 'tiktokv.us', 'tiktokv.eu')


def trusted_media_url(url):
    try:
        if not isinstance(url, str) or len(url) > 16384 or any(c.isspace() or ord(c) < 32 for c in url):
            return False
        p = urlsplit(url)
        return (p.scheme == 'https' and p.username is None and p.password is None and p.port in (None, 443)
                and not p.fragment and p.hostname is not None
                and any(p.hostname.endswith('.' + domain) for domain in TRUSTED_DOMAINS))
    except ValueError:
        return False


def media_from_video(video, observed_at):
    control = video.get('video_control')
    allowed = control.get('allow_download') if isinstance(control, dict) else None
    if allowed is False or video.get('prevent_download') is True or video.get('is_paid_content') is True:
        return VideoMedia('restricted', observed_at)
    status = video.get('status')
    if (video.get('is_close_friends_only') is True or video.get('is_preview') is True
            or (isinstance(status, dict) and (status.get('is_private') is True or status.get('is_delete') is True))):
        return VideoMedia('restricted', observed_at)
    if allowed is not True or video.get('prevent_download') is not False:
        return VideoMedia('unknown', observed_at)
    media = video.get('video')
    if not isinstance(media, dict) or media.get('drm_type') not in (None, 0) or media.get('is_drm') is True:
        return VideoMedia('unavailable', observed_at)
    # Prefer the creator-enabled download rendition (watermark retained); play renditions are only
    # eligible after the same explicit permission check, never as a way around a download denial.
    addresses = [media.get('download_addr'), media.get('play_addr')]
    rates = media.get('bit_rate')
    if isinstance(rates, list):
        addresses.extend(x.get('play_addr') for x in rates if isinstance(x, dict))
    for address in addresses:
        if not isinstance(address, dict) or not isinstance(address.get('url_list'), list):
            continue
        size = address.get('data_size')
        size = size if type(size) is int and size > 0 else None
        if size is not None and size > MAX_VIDEO_BYTES:
            continue
        for url in address['url_list']:
            if not trusted_media_url(url):
                continue
            expires = int(datetime.fromisoformat(observed_at).timestamp()) + MEDIA_TTL_SECONDS
            params = parse_qs(urlsplit(url).query)
            for key in ('expire', 'expires', 'x-expires'):
                candidate = params.get(key, [''])[0]
                if re.fullmatch(r'[0-9]{10}', candidate):
                    expires = min(expires, int(candidate))
            checksum = address.get('file_hash')
            checksum = checksum.lower() if isinstance(checksum, str) and re.fullmatch('[0-9a-fA-F]{32}', checksum) else None
            return VideoMedia('ready', observed_at, url, expires, size, checksum)
    return VideoMedia('unavailable', observed_at)


class PinnedMediaTransport:
    """Connect directly to a validated public IP, with TLS for the original CDN hostname.

    No proxy re-resolution, cookies, API credentials, automatic redirects or connection retries.
    """
    def open(self, url, timeout):
        if not trusted_media_url(url):
            raise VideoDiscoveryError('VIDEO_MEDIA_SOURCE_INVALID', '媒体来源不受信任。')
        p = urlsplit(url)
        addresses = socket.getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(x[4][0]).is_global for x in addresses):
            raise VideoDiscoveryError('VIDEO_MEDIA_SOURCE_INVALID', '媒体来源网络地址不受信任。')
        # Select one IPv4 address when available; no retry/fallback if this connection fails.
        family, kind, proto, _, address = min(addresses, key=lambda item: item[0] != socket.AF_INET)
        raw = socket.socket(family, kind, proto)
        connection = http.client.HTTPSConnection(p.hostname, timeout=timeout)
        try:
            raw.settimeout(timeout)
            raw.connect(address)
            connection.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=p.hostname)
            path = p.path or '/'
            if p.query:
                path += '?' + p.query
            connection.request('GET', path, headers={'User-Agent': 'AIGC-Workbench/0.1',
                'Accept': 'video/mp4,application/octet-stream', 'Accept-Encoding': 'identity'})
            response = connection.getresponse()
            return MediaResponse(connection, response)
        except BaseException:
            connection.close(); raw.close()
            raise


class MediaResponse:
    def __init__(self, connection, response):
        self.connection, self.response = connection, response
        self.status = response.status
        self.headers = {k.lower(): v for k, v in response.getheaders()}

    def read(self, size):
        return self.response.read1(size)

    def close(self):
        self.response.close(); self.connection.close()


def validate_mp4(stream, size):
    """Check complete ISO-BMFF boundaries, a video track and no encrypted sample markers."""
    offset = 0; found = set()
    while offset < size:
        stream.seek(offset); head = stream.read(8)
        if len(head) != 8:
            raise ValueError('incomplete box')
        length, kind = int.from_bytes(head[:4], 'big'), head[4:]
        header = 8
        if length == 1:
            value = stream.read(8)
            if len(value) != 8: raise ValueError('incomplete extended box')
            length = int.from_bytes(value, 'big'); header = 16
        if length == 0: length = size - offset
        if length < header or offset + length > size: raise ValueError('invalid box boundary')
        if offset == 0 and kind != b'ftyp': raise ValueError('not MP4')
        if kind == b'ftyp':
            brands = stream.read(min(length - header, 256))
            if not any(b in brands for b in (b'isom', b'iso2', b'mp41', b'mp42', b'avc1')):
                raise ValueError('unsupported container')
        if kind == b'moov':
            if length > 8 * 1024 * 1024: raise ValueError('oversized metadata')
            metadata = stream.read(length - header)
            if b'vide' not in metadata or not any(c in metadata for c in (b'avc1', b'hvc1', b'hev1', b'vp09', b'av01')):
                raise ValueError('no video track')
            if any(c in metadata for c in (b'pssh', b'encv', b'enca', b'sinf')):
                raise ValueError('encrypted media')
        if kind == b'mdat' and length == header: raise ValueError('empty video')
        found.add(kind); offset += length
    if not {b'ftyp', b'moov', b'mdat'} <= found: raise ValueError('incomplete video')
    stream.seek(0)


class PreparedVideo:
    def __init__(self, stream, size, digest, release):
        self.stream, self.size, self.sha256, self.release = stream, size, digest, release
        self.closed = False

    def close(self):
        if not self.closed:
            self.closed = True; self.stream.close(); self.release()

    def __del__(self):
        self.close()

    def chunks(self):
        try:
            while chunk := self.stream.read(64 * 1024):
                yield chunk
        finally:
            self.close()


class VideoDownloader:
    def __init__(self, transport=None):
        self.transport = transport or PinnedMediaTransport()
        self.slots = BoundedSemaphore(2)

    def prepare(self, media):
        if media is None:
            raise VideoDiscoveryError('VIDEO_MEDIA_MISSING', '没有下载信息，请主动刷新下载信息后再试。')
        messages = {'restricted': '此视频未允许下载；仍可打开原视频。',
                    'unknown': '无法确认创作者的下载许可；仍可打开原视频。',
                    'unavailable': '未获得可用 MP4 媒体；可主动刷新下载信息。'}
        if media.status != 'ready':
            raise VideoDiscoveryError('VIDEO_DOWNLOAD_DENIED' if media.status == 'restricted' else 'VIDEO_MEDIA_UNAVAILABLE',
                                      messages.get(media.status, messages['unavailable']))
        if (media.expires_at or 0) <= time.time():
            raise VideoDiscoveryError('VIDEO_MEDIA_EXPIRED', '下载信息已过期，请主动刷新下载信息后再试。')
        if not self.slots.acquire(blocking=False):
            raise VideoDiscoveryError('VIDEO_DOWNLOAD_BUSY', '当前下载任务较多，请稍后手动再试。')
        stream = None; response = None
        try:
            stream = tempfile.TemporaryFile(mode='w+b')  # Unlinked temporary spool, never a permanent asset.
            deadline = time.monotonic() + TOTAL_TIMEOUT
            url = media.source_url
            for hop in range(3):
                if not trusted_media_url(url):
                    raise VideoDiscoveryError('VIDEO_MEDIA_SOURCE_INVALID', '媒体来源或跳转不受信任。')
                if time.monotonic() >= deadline: raise TimeoutError()
                response = self.transport.open(url, min(10, deadline - time.monotonic()))
                if response.status not in (301, 302, 303, 307, 308): break
                next_url = urljoin(url, response.headers.get('location', ''))
                response.close(); response = None
                if hop == 2 or next_url == url:
                    raise VideoDiscoveryError('VIDEO_MEDIA_REDIRECT', '媒体跳转异常，未下载文件。')
                url = next_url
            if response.status in (401, 403, 404, 410):
                raise VideoDiscoveryError('VIDEO_MEDIA_EXPIRED', '媒体已失效或来源拒绝下载，请主动刷新下载信息或打开原视频。')
            if response.status != 200 or response.headers.get('content-encoding', 'identity') != 'identity':
                raise VideoDiscoveryError('VIDEO_MEDIA_HTTP_ERROR', '媒体来源未返回完整视频，未下载文件。')
            content_type = response.headers.get('content-type', '').split(';')[0].strip().lower()
            if content_type not in ('video/mp4', 'application/octet-stream'):
                raise VideoDiscoveryError('VIDEO_MEDIA_INVALID', '来源返回的不是 MP4 视频，未下载文件。')
            declared = response.headers.get('content-length')
            declared = int(declared) if declared is not None else None
            if declared is not None and not 0 < declared <= MAX_VIDEO_BYTES:
                raise VideoDiscoveryError('VIDEO_MEDIA_SIZE', '视频为空或超过 100 MiB 限制，未下载文件。')
            total = 0; digest = sha256(); checksum = md5(usedforsecurity=False)
            while True:
                if time.monotonic() >= deadline: raise TimeoutError()
                chunk = response.read(64 * 1024)
                if not chunk: break
                total += len(chunk)
                if total > MAX_VIDEO_BYTES:
                    raise VideoDiscoveryError('VIDEO_MEDIA_SIZE', '视频超过 100 MiB 限制，未下载文件。')
                stream.write(chunk); digest.update(chunk); checksum.update(chunk)
            if not total or (declared is not None and total != declared) or (media.expected_size is not None and total != media.expected_size):
                raise VideoDiscoveryError('VIDEO_MEDIA_INCOMPLETE', '视频接收不完整，未下载文件。')
            if media.expected_md5 is not None and checksum.hexdigest() != media.expected_md5:
                raise VideoDiscoveryError('VIDEO_MEDIA_INVALID', '视频内容校验不一致，未下载文件。')
            validate_mp4(stream, total)
            return PreparedVideo(stream, total, digest.hexdigest(), self.slots.release)
        except BaseException as exc:
            if stream is not None: stream.close()
            self.slots.release()
            if isinstance(exc, VideoDiscoveryError): raise
            if isinstance(exc, (OSError, http.client.HTTPException)):
                raise VideoDiscoveryError('VIDEO_MEDIA_NETWORK', '视频连接超时或中断，未下载文件。') from None
            if isinstance(exc, ValueError):
                raise VideoDiscoveryError('VIDEO_MEDIA_INVALID', '视频格式无效或不支持，未下载文件。') from None
            raise
        finally:
            if response is not None:
                try: response.close()
                except OSError: pass
