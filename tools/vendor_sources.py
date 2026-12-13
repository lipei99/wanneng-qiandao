# SPDX-License-Identifier: AGPL-3.0-only
"""从已核对的本地 Git 检出复制固定文件，不拉取或运行上游代码。"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "dailycheckin": {"repository": "Sitoi/dailycheckin", "revision": "135cc236e59ac4f14bcddc44acb3cbb3ed6010b5", "license": "MIT", "use": "vendored-and-adapted"},
    "providers": {"repository": "ProvidersPlugin/Agent2Providers", "revision": "06f39dd8b81ffddc7bb4892c68c6e7eda00cdd4e", "license": "AGPL-3.0", "use": "python-adapters"},
    "webproviders": {"repository": "ProvidersPlugin/Agent2WebProviders", "revision": "1910ab2ead9d87c65ba666844a7ab508d26a8d74", "license": "AGPL-3.0", "use": "research-only"},
    "all-api-hub": {"repository": "qixing-jk/all-api-hub", "revision": "96d42ea9a682b5a45410aaacb780bc77c51f30f9", "license": "AGPL-3.0", "use": "new-api-contract-adapter"},
    "agent2api": {"repository": "aimod-cc/Agent2API", "revision": "185fb719d2431cd43a8eecf5cbf7f4f5ccb772ab", "license": "AGPL-3.0", "use": "research-only"},
}


def check_checkout(path, source):
    head = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
    if head != source["revision"]:
        raise SystemExit(f"上游版本不匹配：{source['repository']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dailycheckin", required=True, type=Path)
    parser.add_argument("--providers", required=True, type=Path)
    parser.add_argument("--all-api-hub", required=True, type=Path)
    args = parser.parse_args()
    for label, path in (("dailycheckin", args.dailycheckin), ("providers", args.providers), ("all-api-hub", args.all_api_hub)):
        check_checkout(path, SOURCES[label])
    files = {}
    paths = [Path("dailycheckin/__init__.py")]
    for service in ("tieba", "baiduwp", "enshan", "fnnasclub", "v2ex", "smzdm", "youdao"):
        paths.extend(Path("dailycheckin", service, name) for name in ("__init__.py", "main.py"))
    for relative in paths:
        origin, target = args.dailycheckin / relative, ROOT / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origin, target)
        files[relative.as_posix()] = {"source": "dailycheckin", "path": relative.as_posix(), "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
    for origin, target in ((args.dailycheckin / "LICENSE", ROOT / "dailycheckin/LICENSE"), (args.providers / "LICENSE", ROOT / "LICENSE"), (args.providers / "LICENSE", ROOT / "licenses/Agent2Providers-AGPL-3.0.txt"), (args.all_api_hub / "LICENSE", ROOT / "licenses/all-api-hub-AGPL-3.0.txt")):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origin, target)
    lock = {"schemaVersion": 1, "reviewedAt": "2026-12-13", "sources": SOURCES, "vendoredFiles": files, "adapterEvidence": {
        "ai_platforms": "crates/providers/src/providers/{modelscope,workbuddy/billing,loomy,astudio,lobsterai}/{checkin.rs,client.rs,endpoints.rs,transactions.rs}",
        "raccoon": "crates/providers/src/providers/raccoon/{balance.rs,headers.rs}",
        "newapi": "src/services/checkin/autoCheckin/providers/newApiProtocol.ts; src/services/apiService/newApiFamily/checkInDto.ts; https://github.com/QuantumNous/new-api/blob/2d8e50bf36e94200b809dfb39e73624ec48b1e23/controller/checkin.go",
    }}
    (ROOT / "sources.lock.json").write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"已复制并记录 {len(files)} 个固定版本上游源码文件")


if __name__ == "__main__":
    main()
