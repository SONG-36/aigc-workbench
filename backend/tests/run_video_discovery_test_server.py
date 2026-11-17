"""Local TEST_ONLY production-UI harness with historical TT-17 data and no provider traffic."""

import argparse
import json
import os
from pathlib import Path
import time
from urllib.parse import parse_qs, urlsplit

import uvicorn

from aigc_workbench.app import create_app
from aigc_workbench.application import StorageUnavailable
from aigc_workbench.config import Settings
from aigc_workbench.persistence import SQLiteTaskStore
from aigc_workbench.video_discovery_provider import UrllibTT17Transport
from aigc_workbench.video_discovery import VideoDiscoveryService


class HistoricalTransport:
    def __init__(self, trace: Path):
        self.trace = trace
        self.body = (Path(__file__).parent / "fixtures/tt17_p01.sanitized.json").read_bytes()

    def get(self, url, *, headers, timeout):
        query = parse_qs(urlsplit(url).query)["query"][0]
        with self.trace.open("a") as stream:
            stream.write(json.dumps({"query": query, "source": "HISTORICAL_P01_TEST_ONLY"}) + "\n")
        if query == "slow":
            time.sleep(2)
        if query == "error":
            return 429, b'{"success":false}'
        payload = json.loads(self.body)
        if query == "empty":
            payload["search_item_list"] = []
        if query == "missing":
            payload["search_item_list"] = payload["search_item_list"][:1]
            payload["search_item_list"][0]["aweme_info"].update(
                author=None, create_time=None, statistics={"play_count": 0},
                video={"cover": {"url_list": ["https://example.invalid/missing-cover.jpg"]}})
        return 200, json.dumps(payload).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--frontend-dist", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8058)
    parser.add_argument("--resume", action="store_true", help="Reuse this harness's marked runtime for restart verification")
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
    app = create_app(settings, video_discovery_transport=HistoricalTransport(root / "requests.jsonl"))
    uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
