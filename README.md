# video-downloader (dlme)

A small, friendly `yt-dlp` command-line wrapper — download any video or audio with one command.

## Requirements
- Python 3.11+
- [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) on your PATH
- `pip install click rich`

## Usage
```bash
python dlme.py https://youtube.com/watch?v=...
python dlme.py -a https://youtube.com/watch?v=...     # audio only (mp3)
python dlme.py -q 1080 <url>                          # pick quality
python dlme.py --playlist <url>                       # whole playlist
```
Downloads are saved to `~/Desktop/videos` by default; the path is remembered in `~/.dlme.json`.

## TikTok photo posts
A TikTok slideshow (`/photo/` link, short `vt.tiktok.com` links included) is not a video,
so `yt-dlp` cannot download it. dlme detects those links and saves the post into its own
folder instead:

```
tiktok_<post id>/
  photo_1.jpeg
  photo_2.jpeg
  photo_2_live.mp4   # only for images posted as a "live" photo
  audio.mp3          # the post's soundtrack
```

## License
MIT
