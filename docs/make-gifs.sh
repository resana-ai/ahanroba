#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob

videos="${VIDEOS_DIR:-apps/web/test-results/videos}"
media="${MEDIA_DIR:-docs/media}"
max_seconds="${MAX_SECONDS:-20}"
palette="fps=12,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle"

found=0
for video in "$videos"/demo-*.webm; do
  found=1
  name=$(basename "$video" .webm)
  duration=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$video")
  speed=$(awk -v d="$duration" -v m="$max_seconds" 'BEGIN { s = d / m; if (s < 1) s = 1; printf "%.4f", s }')
  ffmpeg -y -loglevel error -i "$video" \
    -vf "setpts=PTS/${speed},${palette}" \
    -loop 0 "$media/${name}.gif"
  ffmpeg -y -loglevel error -i "$video" \
    -vf "setpts=PTS/${speed},fps=24,scale=1280:-2:flags=lanczos" \
    -an -c:v libx264 -crf 28 -preset slow -pix_fmt yuv420p -movflags +faststart "$media/${name}.mp4"
  size=$(du -k "$media/${name}.gif" | cut -f1)
  printf '%s: %.1fs recorded, %sx speed, %s KB gif\n' "$name" "$duration" "$speed" "$size"
done

if [ "$found" -eq 0 ]; then
  echo "no demo videos in $videos" >&2
  exit 1
fi
