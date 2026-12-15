#!/usr/bin/env python3.11

import click
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.text import Text

console = Console()

CONFIG_PATH = Path.home() / ".dlme.json"
DEFAULT_SAVE_PATH = Path.home() / "Desktop" / "videos"

# A cookies.txt placed next to dlme.py is used automatically.
DEFAULT_COOKIES_FILE = Path(__file__).resolve().parent / "cookies.txt"

# Order in which browsers are tried for cookies when cookies_browser is "auto"
BROWSER_ORDER = ["chrome", "brave", "firefox", "edge", "opera", "vivaldi", "safari"]

def load_config():
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH) as f:
                return json.load(f)
        except:
            pass
    return {}

def save_config(config):
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)

def get_save_path(config):
    path = Path(config.get("save_path", DEFAULT_SAVE_PATH))
    path.mkdir(parents=True, exist_ok=True)
    return path

# Always invoke yt-dlp through the same interpreter that runs dlme, so we use
# the pip-installed package and not some older yt-dlp.exe earlier in PATH.
YT_DLP = [sys.executable, "-m", "yt_dlp"]

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# TikTok slideshows ("photo mode") are not videos: yt-dlp has no extractor for
# /photo/ URLs and can only reach the post's audio track. The images, and the
# short clips behind "live" photos, are fetched separately.
TIKTOK_PHOTO_RE = re.compile(r"tiktok\.com/@[\w.-]+/photo/(\d+)")
TIKTOK_SHORT_RE = re.compile(r"(?:vm|vt)\.tiktok\.com/|tiktok\.com/t/")


def http_get(url, timeout=30, data=None):
    req = urllib.request.Request(
        url, data=data,
        headers={"User-Agent": BROWSER_UA, "Referer": "https://www.tiktok.com/"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(), resp.url


def resolve_tiktok_url(url):
    """Follow a vt./vm. short link to the real post URL."""
    if not TIKTOK_SHORT_RE.search(url):
        return url
    try:
        return http_get(url, timeout=20)[1]
    except Exception:
        return url


def download_tiktok_photos(url, save_path):
    """Download a TikTok slideshow: every image, every live-photo clip, the audio.

    Returns True when at least one file was saved.
    """
    post_id = TIKTOK_PHOTO_RE.search(url).group(1)
    out_dir = save_path / f"tiktok_{post_id}"
    out_dir.mkdir(parents=True, exist_ok=True)

    console.print("[bold cyan]🖼 TikTok photo post[/bold cyan]: fetching images…")

    try:
        body = urllib.parse.urlencode({"url": url, "hd": "1"}).encode()
        raw, _ = http_get("https://www.tikwm.com/api/", data=body)
        data = json.loads(raw).get("data") or {}
    except Exception as e:
        console.print(f"[bold red]✗ Could not read the post:[/bold red] {e}")
        return False

    images = data.get("images") or []
    lives = data.get("live_images") or []
    if not images:
        console.print("[bold red]✗ No images found in this post.[/bold red]")
        return False

    saved = 0
    for i, img_url in enumerate(images, 1):
        for name, src in (
            (f"photo_{i}.jpeg", img_url),
            (f"photo_{i}_live.mp4", lives[i - 1] if i <= len(lives) else None),
        ):
            if not src:
                continue
            try:
                blob, _ = http_get(src, timeout=60)
            except Exception as e:
                console.print(f"[yellow]⚠ {name} failed: {e}[/yellow]")
                continue
            (out_dir / name).write_bytes(blob)
            kind = "live photo" if name.endswith(".mp4") else "photo"
            console.print(f"[green]✓[/green] {name} [dim]({len(blob) // 1024} KB, {kind})[/dim]")
            saved += 1

    music = data.get("music") or (data.get("music_info") or {}).get("play")
    if music:
        try:
            blob, _ = http_get(music, timeout=60)
            (out_dir / "audio.mp3").write_bytes(blob)
            console.print(f"[green]✓[/green] audio.mp3 [dim]({len(blob) // 1024} KB, soundtrack)[/dim]")
            saved += 1
        except Exception as e:
            console.print(f"[yellow]⚠ audio.mp3 failed: {e}[/yellow]")

    if saved:
        console.print(f"\n[bold green]✓ Done![/bold green] {saved} files in [dim]{out_dir}[/dim]")
        return True
    return False

def check_yt_dlp():
    try:
        subprocess.run(YT_DLP + ["--version"], capture_output=True, check=True)
        return True
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False


@click.group(invoke_without_command=True)
@click.argument("url", required=False)
@click.option("-q", "--quality", default=None, help="Video quality (e.g. 720, 1080, best, worst)")
@click.option("-a", "--audio-only", is_flag=True, help="Download audio only (mp3)")
@click.option("-p", "--path", default=None, help="Custom save path")
@click.option("--playlist", is_flag=True, help="Download entire playlist")
@click.option("-c", "--cookies", "cookies_file", default=None, type=click.Path(exists=True, dir_okay=False), help="Path to a cookies.txt file (overrides browser cookies)")
@click.pass_context
def cli(ctx, url, quality, audio_only, path, playlist, cookies_file):
    """
    \b
    dlme — download any video, simply.

    \b
    Examples:
      dlme https://youtube.com/watch?v=...
      dlme https://tiktok.com/...
      dlme -q 1080 https://youtube.com/watch?v=...
      dlme --audio-only https://youtube.com/watch?v=...
      dlme --playlist https://youtube.com/playlist?list=...
    """
    if ctx.invoked_subcommand is not None:
        return

    if not url:
        click.echo(ctx.get_help())
        return

    # The group has an optional URL argument, which otherwise swallows a
    # subcommand name (e.g. `dlme update` → url="update"). Dispatch it.
    if url in cli.commands:
        ctx.invoke(cli.commands[url])
        return

    if not check_yt_dlp():
        console.print(Panel(
            "[red]yt-dlp is not installed.[/red]\n\nRun: [bold]pip install yt-dlp[/bold]",
            title="Missing dependency",
            border_style="red"
        ))
        sys.exit(1)

    config = load_config()
    save_path = Path(path) if path else get_save_path(config)
    save_path.mkdir(parents=True, exist_ok=True)

    # A vt./vm. link hides what it points at, so resolve it before deciding.
    if TIKTOK_SHORT_RE.search(url):
        url = resolve_tiktok_url(url)

    # TikTok photo posts have no video to hand to yt-dlp.
    if TIKTOK_PHOTO_RE.search(url) and not audio_only:
        console.print(Panel(
            f"[bold]{url}[/bold]\n[dim]Saving to \u2192 {save_path}[/dim]",
            title="[bold green]\u2b07 Downloading[/bold green]",
            border_style="green"
        ))
        if download_tiktok_photos(url, save_path):
            return
        console.print("\n[bold red]\u2717 Download failed.[/bold red] The post may be private or deleted.")
        sys.exit(1)

    # Build yt-dlp command
    cmd = list(YT_DLP)

    if audio_only:
        cmd += ["-x", "--audio-format", "mp3"]
        console.print(f"[bold cyan]🎵 Audio only mode[/bold cyan] → mp3")
    else:
        if quality:
            if quality in ("best", "worst"):
                cmd += ["-f", quality]
            else:
                cmd += ["-f", f"bestvideo[height<={quality}]+bestaudio[ext=m4a]/bestvideo[height<={quality}]+bestaudio/best[height<={quality}]"]
            console.print(f"[bold cyan]📺 Quality:[/bold cyan] {quality}p")
        else:
            cmd += ["-f", "bestvideo+bestaudio[ext=m4a]/bestvideo+bestaudio/best"]

        # Re-encode audio to AAC for universal compatibility
        cmd += ["--audio-multistreams", "--postprocessor-args", "ffmpeg:-c:a aac"]

    if not playlist:
        cmd += ["--no-playlist"]

    # Network resilience: avoid hanging forever and auto-retry flaky connections
    cmd += [
        "--socket-timeout", "30",
        "--retries", "5",
        "--extractor-retries", "5",
    ]

    cmd += [
        "--merge-output-format", "mp4",
        "-o", str(save_path / "%(title)s.%(ext)s"),
        "--progress",
        "--newline",
    ]

    # Decide where cookies come from. An explicit cookies.txt file wins;
    # otherwise pull from browsers. "auto" (default) walks the list until
    # one works, "none" skips cookies, a name uses just that browser.
    if cookies_file:
        cookie_sources = [("file", cookies_file)]
    else:
        cookie_sources = []
        # A cookies.txt sitting next to dlme.py is tried first.
        if DEFAULT_COOKIES_FILE.exists():
            cookie_sources.append(("file", str(DEFAULT_COOKIES_FILE)))

        browser_cfg = config.get("cookies_browser", "auto")
        if browser_cfg and browser_cfg.lower() == "none":
            pass
        elif browser_cfg and browser_cfg.lower() != "auto":
            cookie_sources.append(("browser", browser_cfg))
        else:
            cookie_sources += [("browser", b) for b in BROWSER_ORDER]

        if not cookie_sources:
            cookie_sources = [(None, None)]

    console.print(Panel(
        f"[bold]{url}[/bold]\n[dim]Saving to → {save_path}[/dim]",
        title="[bold green]⬇ Downloading[/bold green]",
        border_style="green"
    ))

    try:
        for kind, value in cookie_sources:
            if kind == "file":
                cookie_args = ["--cookies", value]
                console.print(f"[dim]🍪 Using cookies file [bold]{value}[/bold]…[/dim]")
            elif kind == "browser":
                cookie_args = ["--cookies-from-browser", value]
                console.print(f"[dim]🍪 Trying cookies from [bold]{value}[/bold]…[/dim]")
            else:
                cookie_args = []

            # Primary: android player client (more reliable past geo/login walls)
            primary_cmd = cmd + cookie_args + ["--extractor-args", "youtube:player_client=android", url]
            if subprocess.run(primary_cmd).returncode == 0:
                console.print(f"\n[bold green]✓ Done![/bold green] Saved to [dim]{save_path}[/dim]")
                return

            # Fallback: default player client
            console.print("\n[yellow]⚠ Retrying with default player client…[/yellow]")
            fallback_cmd = cmd + cookie_args + [url]
            if subprocess.run(fallback_cmd).returncode == 0:
                console.print(f"\n[bold green]✓ Done![/bold green] Saved to [dim]{save_path}[/dim]")
                return

        console.print("\n[bold red]✗ Download failed.[/bold red] The URL may be private, geo-blocked, or invalid.")
        sys.exit(1)
    except KeyboardInterrupt:
        console.print("\n[yellow]Cancelled.[/yellow]")
        sys.exit(0)


@cli.command()
def update():
    """Update yt-dlp to the latest version."""
    console.print("[bold cyan]Updating yt-dlp…[/bold cyan]")
    result = subprocess.run([sys.executable, "-m", "pip", "install", "-U", "yt-dlp"], capture_output=False)
    if result.returncode == 0:
        console.print("[bold green]✓ yt-dlp is up to date![/bold green]")
    else:
        console.print("[bold red]✗ Update failed. Try: pip install -U yt-dlp[/bold red]")


@cli.command()
@click.option("--path", default=None, help="Set default save path")
@click.option("--quality", default=None, help="Set default quality (e.g. 720, 1080, best)")
@click.option("--cookies-browser", default=None, help="Browser to read cookies from: 'auto' (try all), a name (chrome, brave, firefox, edge, opera, vivaldi, safari), or 'none'")
@click.option("--show", is_flag=True, help="Show current config")
def config(path, quality, cookies_browser, show):
    """View or change your default settings."""
    cfg = load_config()

    if show or (not path and not quality and not cookies_browser):
        save = cfg.get("save_path", str(DEFAULT_SAVE_PATH))
        q = cfg.get("quality", "best")
        cb = cfg.get("cookies_browser", "auto")
        console.print(Panel(
            f"[bold]Save path:[/bold] {save}\n[bold]Default quality:[/bold] {q}\n[bold]Cookies browser:[/bold] {cb}\n[bold]Config file:[/bold] {CONFIG_PATH}",
            title="dlme config",
            border_style="cyan"
        ))
        return

    if path:
        cfg["save_path"] = str(Path(path).expanduser())
        console.print(f"[green]✓[/green] Save path set to [bold]{cfg['save_path']}[/bold]")

    if quality:
        cfg["quality"] = quality
        console.print(f"[green]✓[/green] Default quality set to [bold]{quality}[/bold]")

    if cookies_browser:
        cfg["cookies_browser"] = cookies_browser
        console.print(f"[green]✓[/green] Cookies browser set to [bold]{cookies_browser}[/bold]")

    save_config(cfg)


if __name__ == "__main__":
    cli()
