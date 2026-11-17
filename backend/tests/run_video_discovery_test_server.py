"""Local TEST_ONLY production-UI harness with historical TT-17 data and no provider traffic."""

import argparse
import json
import os
from pathlib import Path
import time
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import uvicorn

from aigc_workbench.app import create_app
from aigc_workbench.application import StorageUnavailable
from aigc_workbench.config import Settings
from aigc_workbench.persistence import SQLiteTaskStore
from aigc_workbench.video_discovery_provider import UrllibTT17Transport
from aigc_workbench.video_discovery import VideoDiscoveryService
from aigc_workbench.video_discovery_download import PinnedMediaTransport


class HistoricalTransport:
    def __init__(self, trace: Path, media_fixture=False):
        self.trace = trace
        self.body = (Path(__file__).parent / "fixtures/tt17_p01.sanitized.json").read_bytes()
        self.media_fixture = media_fixture

    def get(self, url, *, headers, timeout):
        params = parse_qs(urlsplit(url).query)
        detail = urlsplit(url).path == '/v2/tiktok/video'
        query = 'manual-detail' if detail else params['query'][0]
        with self.trace.open("a") as stream:
            stream.write(json.dumps({"query": query, 'region': params.get('region'), "source": "HISTORICAL_P01_TEST_ONLY"}) + "\n")
        if query == "slow":
            time.sleep(2)
        if query == "error":
            return 429, b'{"success":false}'
        payload = json.loads(self.body)
        if self.media_fixture:
            payload['search_item_list'] = payload['search_item_list'][:1]
            video = payload['search_item_list'][0]['aweme_info']
            video.update(prevent_download=False, video_control={'allow_download': query != 'restricted'})
            video['video'] = {'download_addr': {'url_list': [
                'https://v16m.tiktokcdn-us.com/TEST_ONLY_' + query + '.mp4' + ('?expire=1000000000' if query == 'expired' else '')]}}
            video['desc'] = 'TEST_ONLY: CC0 flower MP4 via offline injected transport; not a TikTok download.'
            if detail:
                assert params['download_media'] == ['false']
                return 200, json.dumps({'success': True, 'aweme_detail': video, 'credits_charged': 0}).encode()
        if query == "empty":
            payload["search_item_list"] = []
        if query == "missing":
            payload["search_item_list"] = payload["search_item_list"][:1]
            payload["search_item_list"][0]["aweme_info"].update(
                author=None, create_time=None, statistics={"play_count": 0},
                video={"cover": {"url_list": ["https://example.invalid/missing-cover.jpg"]}})
        return 200, json.dumps(payload).encode()


class OfflineMediaTransport:
    def open(self, url, timeout):
        if 'media-error' in url: raise TimeoutError('TEST_ONLY network interruption')
        body = (Path(__file__).parent / 'fixtures/cc0_flower_1s.mp4').read_bytes()
        class Reply:
            status = 200
            headers = {'content-type': 'video/mp4', 'content-length': str(len(body))}
            stream = BytesIO(body)
            def read(self, size): return self.stream.read(size)
            def close(self): self.stream.close()
        return Reply()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--frontend-dist", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8058)
    parser.add_argument("--resume", action="store_true", help="Reuse this harness's marked runtime for restart verification")
    parser.add_argument('--m5-media-fixture', action='store_true', help='Explicit TEST_ONLY CC0 transport; no real TikTok media')
    parser.add_argument("--fail-next-write", choices=("before", "after"), help="One TEST_ONLY favorite response failure")
    args = parser.parse_args()
    root = args.runtime_root.resolve()
    if args.resume:
        if not (root / "TEST_ONLY").is_file() or not (root / "f01/workbench.sqlite3").is_file():
            parser.error("Resume requires this harness's existing marked database.")
    else:
        if root.exists():
            parser.error("Choose a new isolated runtime directory.")
        root.mkdir(mode=0o700, parents=True)
        (root / "TEST_ONLY").write_text("HISTORICAL P01 / NO REAL PROVIDER REQUESTS\n")
    def forbidden(*args, **kwargs):
        raise AssertionError("TEST_ONLY_REAL_PROVIDER_FORBIDDEN")
    UrllibTT17Transport.get = forbidden
    PinnedMediaTransport.open = forbidden
    if args.fail_next_write:
        original = VideoDiscoveryService.favorite
        armed = True
        def fail_once(service, identity):
            nonlocal armed
            if not armed:
                return original(service, identity)
            armed = False
            if args.fail_next_write == "after":
                original(service, identity)
            raise StorageUnavailable("TEST_ONLY favorite response failure")
        VideoDiscoveryService.favorite = fail_once
    os.environ["SCRAPECREATORS_API_KEY"] = "TEST_ONLY_NOT_A_REAL_KEY"
    settings = Settings(root / "f01", environment="pilot", runtime_root=root,
                        frontend_dist=args.frontend_dist.resolve(), enable_video_search=True,
                        pilot_hosts=("127.0.0.1",), pilot_networks=("127.0.0.1/32",))
    SQLiteTaskStore(settings.database_path).initialize()
    app = create_app(settings, video_discovery_transport=HistoricalTransport(root / "requests.jsonl", args.m5_media_fixture),
                     video_media_transport=OfflineMediaTransport() if args.m5_media_fixture else None)
    uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
