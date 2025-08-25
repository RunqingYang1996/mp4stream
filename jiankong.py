import time
import subprocess
import os
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

WATCH_DIR = "aaa"   # 监控的文件夹
PLAYLIST = "playlist.txt"
FFMPEG_CMD = [
    "ffmpeg", "-re", "-f", "concat", "-safe", "0",
    "-i", PLAYLIST,
    "-c:v", "copy", "-c:a", "copy",
    "-fflags", "+genpts", "-avoid_negative_ts", "make_zero",
    "-f", "flv", "rtmp://localhost/live/stream"
]

class MP4Handler(FileSystemEventHandler):
    def on_created(self, event):
        if not event.is_directory and event.src_path.endswith(".mp4"):
            print(f"📥 检测到新文件: {event.src_path}")
            time.sleep(0.9)  # 等 0.4 秒
            print("▶️ 启动 ffmpeg 推流...")
            subprocess.Popen(FFMPEG_CMD)

if __name__ == "__main__":
    # 确保目录存在
    if not os.path.exists(WATCH_DIR):
        os.makedirs(WATCH_DIR)

    event_handler = MP4Handler()
    observer = Observer()
    observer.schedule(event_handler, WATCH_DIR, recursive=False)
    observer.start()

    print(f"👀 正在监控 {WATCH_DIR} ... 按 Ctrl+C 退出")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()
