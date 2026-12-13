#!/usr/bin/env python3
"""抖音分享链接 -> 无水印 MP4（走抖音官方嵌入播放器通道，无需登录）。

用法：douyin_dl.py <分享链接或含链接的文本> [下载目录]
只打印标题、保存路径和大小；代理账号从 pin 文件读取，不打印。
"""
import json
import os
import re
import subprocess
import sys

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)
REFERER = "https://www.douyin.com/"


def run(cmd, timeout=30):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def load_pin(path):
    pin = {}
    with open(path) as f:
        for line in f:
            if "=" in line:
                k, v = line.strip().split("=", 1)
                pin[k] = v
    return "http://{0}@{1}:{2}".format(pin["token"], pin["host"], pin["port"])


def curl_json(url, referer, proxy=None, timeout=20):
    cmd = ["curl", "-s", "--max-time", str(timeout), "-H", "User-Agent: " + UA,
           "-H", "Referer: " + referer, "-H", "Origin: https://open.douyin.com"]
    if proxy:
        cmd += ["--proxy", proxy]
    cmd += [url]
    r = run(cmd, timeout=timeout + 10)
    return json.loads(r.stdout)


def resolve_aweme_id(text):
    m = re.search(r"https?://\S+", text)
    if not m:
        raise SystemExit("链接里没找到网址")
    url = m.group(0).rstrip("。")
    if "v.douyin.com" in url or "douyin.com/discover" in url:
        # 跟随短链跳转，取最终地址里的 video id
        r = run(["curl", "-s", "-o", "/dev/null", "-w", "%{url_effective}",
                 "--max-time", "15", "-L", url], timeout=25)
        url = r.stdout.strip()
    m = re.search(r"/video/(\d+)", url) or re.search(r"modal_id=(\d+)", url)
    if not m:
        raise SystemExit("解析不到视频 id：%s" % url[:80])
    return m.group(1)


def main():
    if len(sys.argv) < 2:
        print("用法：douyin_dl.py <抖音分享链接> [下载目录]")
        return 1
    outdir = sys.argv[2] if len(sys.argv) > 2 else "/home/ubuntu/f2-downloads"
    os.makedirs(outdir, exist_ok=True)
    aweme_id = resolve_aweme_id(sys.argv[1])

    api = ("https://www.douyin.com/aweme/v1/web/aweme/detail/"
           "?device_platform=webapp&aid=6383&channel=channel_pc_web&aweme_id=" + aweme_id)
    referer = "https://open.douyin.com/player/video?vid=" + aweme_id
    data = None
    last_err = ""
    for proxy in [None, load_pin("/home/ubuntu/.urnetwork_pinned"),
                  load_pin("/home/ubuntu/.urnetwork_pinned_us")]:
        try:
            data = curl_json(api, referer, proxy)
            if data.get("status_code") == 0 and data.get("aweme_detail"):
                break
        except Exception as e:
            last_err = str(e)[:100]
    if not data or data.get("status_code") != 0 or not data.get("aweme_detail"):
        print("解析失败：", data.get("status_msg") if data else last_err)
        return 1

    aweme = data["aweme_detail"]
    title = re.sub(r"[^\w\u4e00-\u9fff\- ]", "", aweme.get("desc") or "douyin")[:30] or "douyin"
    video = aweme.get("video") or {}
    urls = (video.get("play_addr") or {}).get("url_list") or []
    if not urls:
        print("解析成功但没有播放地址")
        return 1
    # 优先选非 douyinvod 的镜像（那家要 Referer 校验）
    pick = next((u for u in urls if "douyinvod.com" not in u), urls[0])
    fname = "{0}_{1}.mp4".format(aweme_id, title)
    path = os.path.join(outdir, fname)
    cmd = ["curl", "-s", "--max-time", "120", "-H", "User-Agent: " + UA,
           "-H", "Referer: " + REFERER, "-o", path, pick]
    r = run(cmd, timeout=150)
    if r.returncode != 0 or not os.path.exists(path) or os.path.getsize(path) < 10000:
        print("下载失败")
        return 1
    print("标题：{0}".format(aweme.get("desc", "")[:60]))
    print("时长：{0} 秒".format((video.get("duration") or 0) // 1000))
    print("保存：{0}".format(path))
    print("大小：{0:.1f} MB".format(os.path.getsize(path) / 1024 / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
