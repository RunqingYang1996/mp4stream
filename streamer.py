import os
import math
import time
import shutil
import subprocess
from pathlib import Path

INPUT = "videoplayback.mp4"
OUTDIR = Path("aaa")
STAGING = Path("aaa_tmp")  # 先写到临时目录，准备好后再“投放”到 aaa/
SEG_DUR = 2.1
FPS = 30                   # 固定输出帧率（便于后续 x264 编码）
GOP = int(FPS * SEG_DUR)   # 2 秒一个关键帧：30*2=60

def run(cmd):
    # 小工具：执行命令并抛错
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"Command failed:\n{' '.join(cmd)}\n\nSTDERR:\n{p.stderr}")
    return p.stdout

def ffprobe_duration(path):
    # 用 ffprobe 获取总时长（秒）
    out = run([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        path
    ])
    return float(out.strip())

def ensure_dirs():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    STAGING.mkdir(parents=True, exist_ok=True)

def make_segment(start_sec: float, idx: int, total_dur: float):
    """
    生成第 idx 段（2 秒），写入临时目录。
    - 对非最后段：正常截取并重新编码，保证精确 2s。
    - 对最后不足 2s 段：视频 tpad（冻结最后一帧补齐）、音频 apad（静音补齐），强制 -t 2 输出。
    """
    rem = total_dur - start_sec
    is_last = (start_sec + SEG_DUR > total_dur - 1e-6)  # 最后一段（可能不足 2s）
    dst_tmp = STAGING / f"{idx:05d}.mp4"

    common = [
        "ffmpeg", "-y",
        "-ss", f"{start_sec:.3f}", "-i", INPUT,   # 先 seek 再输入，提速
        "-t", f"{SEG_DUR:.3f}",
        "-r", f"{FPS}",
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",    # 保证偶数尺寸
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-tune", "zerolatency",
        "-g", f"{GOP}",
        "-keyint_min", f"{GOP}",
        "-sc_threshold", "0",
        "-force_key_frames", f"expr:gte(t,n_forced*{SEG_DUR})",
        "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
    ]

    if not is_last or rem >= SEG_DUR - 1e-6:
        # 正常 2 秒段
        cmd = common + [str(dst_tmp)]
    else:
        # 最后一段，不足 2 秒：视频冻结补齐 + 音频静音补齐，再强制裁成 2 秒
        # tpad 在视频尾部克隆最后一帧，apad 静音补齐到 2 秒
        # 这里 -t 2 保证最终封装文件就是 2.000s
        vf = f"tpad=stop_mode=clone:stop_duration={SEG_DUR}"
        af = f"apad=pad_dur={SEG_DUR}"
        cmd = [
            "ffmpeg", "-y",
            "-ss", f"{start_sec:.3f}", "-i", INPUT,
            "-t", f"{SEG_DUR:.3f}",
            "-r", f"{FPS}",
            "-vf", f"{vf},scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-af", af,
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-tune", "zerolatency",
            "-g", f"{GOP}",
            "-keyint_min", f"{GOP}",
            "-sc_threshold", "0",
            "-force_key_frames", f"expr:gte(t,n_forced*{SEG_DUR})",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
            str(dst_tmp)
        ]

    run(cmd)
    return dst_tmp

def main():
    if not Path(INPUT).exists():
        raise FileNotFoundError(f"找不到输入文件：{INPUT}")
    ensure_dirs()

    total = ffprobe_duration(INPUT)
    num_segments = math.ceil(total / SEG_DUR)

    print(f"总时长：{total:.3f}s，分段：{num_segments} 个，每段 {SEG_DUR:.1f}s")

    start_clock = time.monotonic()
    for i in range(num_segments):
        start_sec = i * SEG_DUR
        tmp_path = make_segment(start_sec, i, total)

        # “投放”到 aaa/，文件名 %05d.mp4
        final_path = OUTDIR / tmp_path.name
        shutil.move(str(tmp_path), str(final_path))
        print(f"[{time.strftime('%H:%M:%S')}] 生成并投放：{final_path}")

        # 控制“投放节奏”为每 2 秒一次（和段长对齐）
        # 这样你的 multifilesrc 可以稳定读取递增文件
        next_deadline = start_clock + (i + 1) * SEG_DUR
        sleep_sec = next_deadline - time.monotonic()
        if sleep_sec > 0:
            time.sleep(sleep_sec)

    print("✅ 全部分段已投放到 aaa/")

if __name__ == "__main__":
    main()
