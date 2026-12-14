#!/usr/bin/env bash
# Nano Banana (Gemini web, via tools/gemini_img.py in Orca) — renders, then line drawings from each render.
cd "$(dirname "$0")"
for s in trung hieu hai duong; do
  [ -s raw/$s.png ] || python /c/Users/mth97/Enki/tools/gemini_img.py gen prompts/$s.txt raw/$s.png && echo "render $s ok" || echo "render $s FAIL"
done
for s in trung hieu hai duong; do
  [ -s raw/$s.png ] && { [ -s raw/$s-line.png ] || python /c/Users/mth97/Enki/tools/gemini_img.py gen prompts/line.txt raw/$s-line.png --attach raw/$s.png && echo "line $s ok" || echo "line $s FAIL"; }
done
