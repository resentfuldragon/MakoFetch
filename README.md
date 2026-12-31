# MakoFetch

Save a public video to your computer as a single MP4. Paste a Rumble, YouTube, Reddit or X/Twitter link, choose a resolution and click **Download**. MakoFetch joins separate video and audio streams and checks the finished file for an audio track by default.

![MakoFetch local downloader with quality, audio and queue controls](docs/interface.png)

## Screenshots

| Download queue (sample entries) | Narrow screen |
| --- | --- |
| <img src="docs/queue.png" alt="Queue with saved, downloading and waiting videos" width="560"> | <img src="docs/mobile.png" alt="MakoFetch in a narrow window" width="240"> |

## Download and install

Pick the file for your computer. Each link always fetches the newest release. Everything MakoFetch needs (Python, yt-dlp, PyTubeFix, FFmpeg and Node.js) is inside the installer, so there is nothing else to install.

| Computer | Download |
| --- | --- |
| Windows 10 or 11 (64-bit) | [MakoFetch-Setup-Windows-x64.exe](https://github.com/resentfuldragon/MakoFetch/releases/latest/download/MakoFetch-Setup-Windows-x64.exe) |
| Ubuntu, Debian, Linux Mint (64-bit) | [makofetch-linux-amd64.deb](https://github.com/resentfuldragon/MakoFetch/releases/latest/download/makofetch-linux-amd64.deb) |
| Any other 64-bit Linux, no admin rights needed | [MakoFetch-Linux-x86_64.AppImage](https://github.com/resentfuldragon/MakoFetch/releases/latest/download/MakoFetch-Linux-x86_64.AppImage) |
| Mac with Apple silicon (M1 or newer), macOS 11+ | [MakoFetch-macOS-arm64.dmg](https://github.com/resentfuldragon/MakoFetch/releases/latest/download/MakoFetch-macOS-arm64.dmg) |

[SHA256SUMS.txt](https://github.com/resentfuldragon/MakoFetch/releases/latest/download/SHA256SUMS.txt) lists the checksums of these files. Older versions are on the [Releases page](https://github.com/resentfuldragon/MakoFetch/releases).

### Windows

1. Download **MakoFetch-Setup-Windows-x64.exe** and double-click it.
2. The installer is not code-signed yet, so Windows SmartScreen may say "Windows protected your PC". Select **More info**, then **Run anyway**.
3. Choose **Install for me only** (no administrator password needed) and follow the steps. Leave **Create a desktop shortcut** ticked if you want one.
4. Start **MakoFetch** from the Start menu or the desktop. The interface opens in your web browser. No terminal window stays open.

To remove it, open **Settings → Apps → Installed apps**, find **MakoFetch** and select **Uninstall**. Your downloaded videos are kept.

### Ubuntu, Debian and Linux Mint

1. Download **makofetch-linux-amd64.deb**.
2. Double-click it and select **Install**, or run `sudo apt install ./makofetch-linux-amd64.deb` in the folder you saved it to.
3. Open **MakoFetch** from the applications menu, or run `makofetch`.

To remove it, run `sudo apt remove makofetch`.

### Other Linux (AppImage, no sudo)

1. Download **MakoFetch-Linux-x86_64.AppImage** and put it where you want to keep it, for example in `~/Applications`.
2. Right-click it, open **Properties → Permissions** and allow running it as a program, or run `chmod +x MakoFetch-Linux-x86_64.AppImage`.
3. Double-click it. The first start adds **MakoFetch** to your applications menu with its icon.

If the AppImage does not start because FUSE is missing, run it with `--appimage-extract-and-run`, or install your distribution's `fuse3` package. To remove it, run it once with `--remove-menu-entry`, then delete the file.

### macOS (Apple silicon)

1. Download **MakoFetch-macOS-arm64.dmg**, open it and drag **MakoFetch** to **Applications**.
2. The app is not notarised by Apple yet. The first time, macOS may refuse to open it. Open **System Settings → Privacy & Security**, scroll down and select **Open Anyway** next to the MakoFetch message, then confirm.
3. MakoFetch runs without a Dock icon; the interface opens in your browser.

Intel Macs can run MakoFetch from source (see below).

## Use MakoFetch

1. Start MakoFetch. The interface opens in your browser. Starting it again while it runs simply reopens the page.
2. Paste one video link and select **Best available** or a maximum height from 360p to 1080p. Best available can select higher resolutions.
3. Leave **Require audio** on to reject files without audio tracks. Turn it off for intentionally silent videos. A track check cannot detect silence encoded into a valid audio stream.
4. Select **Download**. Add further links while the queue runs. Separate video and audio transfers each have their own progress, so a percentage can restart before conversion.
5. Select **Open folder** to see the files in `~/Downloads/MakoFetch`. On Windows this defaults to the Downloads folder under your user profile. Existing names receive a number. **Clear finished** only removes entries from the screen.

The installed app has no window of its own. It stops by itself about five minutes after you close the MakoFetch browser tab, but never while a download is running. The queue and its history last for the current session. **Retry** keeps the original settings. To change settings, submit the URL again.

### Keep the download engine up to date

Video sites change often, and yt-dlp releases fixes every few weeks. MakoFetch handles this in two ways:

- **Each release ships the newest yt-dlp.** The installers are built with the newest yt-dlp and PyTubeFix available on the day of the release, so installing the latest release is always a full, tested update.
- **Engine update between releases.** Run **MakoFetch Engine Update** from the Start menu or applications menu (or `makofetch --update` on Linux, `/Applications/MakoFetch.app/Contents/MacOS/MakoFetch --update` on macOS). It downloads the newest yt-dlp and PyTubeFix from their official source, the Python Package Index (pypi.org), into your user folder, checks that they load before switching to them, and never modifies the installed program. Restart MakoFetch afterwards. If anything goes wrong, `--reset-engine` returns to the versions that came with the installer, and installing a newer MakoFetch release automatically takes precedence over an older engine update.

This design keeps the installed files intact and avoids an updater that could leave a broken install: a failed update changes nothing, and FFmpeg and Node.js stay at the tested, bundled versions.

**What connects to the internet:** the installers download nothing when they install or start, and MakoFetch never contacts this GitHub repository. While running, it only contacts the video sites you paste links from (and their media servers). The optional engine update contacts pypi.org and files.pythonhosted.org.

## Which links work?

| Source | Paste | Notes |
| --- | --- | --- |
| Rumble | A rumble.com video or embed page | Prefer the page. A link ending in .Faa.mp4 can be a silent preview. MakoFetch rejects that link and ignores timeline thumbnails. Some direct public CDN MP4s also work at their original resolution. |
| YouTube | Watch, youtu.be, Shorts or embed link | A watch link with a playlist parameter saves only its video. YouTube can restrict requests depending on the video, location or network. |
| Reddit | Full post, share URL, redd.it post link or v.redd.it video ID link | If a share link fails, open it and paste the full comments URL. A direct v.redd.it link may work for public native media. Some clips have no audio. |
| X / Twitter | A public x.com or twitter.com status URL | Use a post with native video. A numbered /video/2 link can select a specific clip where supported. External cards and login-only posts may fail. |

MakoFetch handles one video per submission. It does not include private login sessions, DRM decryption, playlist archiving or live recording. Only save material you own or have permission to download, and follow the service's terms.

## YouTube downloads

Paste a YouTube URL to reveal the engine picker. **Auto** starts with [yt-dlp](https://github.com/yt-dlp/yt-dlp) and tries [PyTubeFix](https://github.com/JuanBindez/pytubefix) once if the first engine cannot get a usable stream. It stops on explicit sign-in requirements, private videos, rate limits and local permissions errors. The queue shows which tool is working. To use only one engine, select its name before pressing **Download**.

PyTubeFix selects a combined video with sound when available at the chosen quality. It can also download separate video and audio streams, then join them with FFmpeg. The resolution limit and audio checks apply to both engines. The choice resets to Auto for a new link. Retry preserves the original choice.

On a network that blocks YouTube's media servers, the title may load even though neither tool can save the video. An HTTP 403 means a request was denied. An engine change cannot guarantee access. Try updating below if public links that previously worked stop working.

![YouTube engine picker with Auto, yt-dlp and PyTubeFix](docs/youtube.png)

## Troubleshooting

If a public post stops working, first run the engine update described above (from source: `--update`, see below). If a site returns 403, 429 or a login prompt, check that the original post plays while signed out. Wait before retrying a rate-limited request. A resolution limit can exclude all available versions, so try **Best available**. Keep enough free space for the source tracks and a converted copy. After a forced shutdown, incomplete temporary folders beginning with `.mako-` may remain in the destination.

The installed app keeps a small log in `%LOCALAPPDATA%\MakoFetch\makofetch.log` (Windows), `~/.local/share/makofetch/makofetch.log` (Linux) or `~/Library/Application Support/MakoFetch/makofetch.log` (macOS). Installed copies accept `--output <folder>` to choose a destination and `--no-browser` to run only the local service (headless) until Ctrl+C.

## Architecture

- The Python service binds exclusively to 127.0.0.1 on a randomly assigned port. It checks the host, origin and per-session token on API requests. Keep it local. Never expose it through a public proxy.
- The interface loads its styles, JavaScript and artwork from the project. Media requests go from your computer to the source services and their CDNs. There is no MakoFetch account, database or analytics service.
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) selects streams. Its default extras supply the YouTube challenge scripts and [nodejs-wheel-binaries](https://pypi.org/project/nodejs-wheel-binaries/) provides the JavaScript runtime.
- [FFmpeg](https://ffmpeg.org/) from [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) prepares the MP4. Compatible H.264 and AAC streams are copied. Other codecs are converted when needed. Each dependency has its own license.
- From source, use Python 3.10 or newer with available binary wheels. Python 3.12 is the recommended version and the one bundled in the installers.

## Run from source

Use this on systems without an installer (for example Intel Macs) or to work on the code. You need a 64-bit computer with [Python 3.12](https://www.python.org/downloads/) installed. Extract the entire project before launching it. The first start requires internet access and can take a few minutes while Python installs the tools in a private `.venv` folder.

| Platform | Start |
| --- | --- |
| Windows 10 or 11 | Double-click **start.bat**. If Windows cannot find Python, rerun the Python installer with **Add Python to PATH** selected. |
| Linux or macOS | Open a terminal in the project folder and run `sh start.sh`. On Ubuntu, install `python3-venv` if the system reports that venv is unavailable. |

Keep the launcher window open while you use MakoFetch and press Ctrl+C in it to quit. Closing the browser tab leaves the local service running.

| Action | Windows PowerShell | Linux / macOS |
| --- | --- | --- |
| Update and start | `.\start.bat --update` | `sh start.sh --update` |
| Choose a destination | `.\start.bat --output "D:\Videos"` | `sh start.sh --output "$HOME/Videos"` |
| Skip browser launch | `.\start.bat --no-browser` | `sh start.sh --no-browser` |

## Development

After the first launch, run the offline tests from the project root.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

```sh
.venv/bin/python -m unittest discover -s tests -v
```

The GitHub Actions workflow runs the tests on Windows, Ubuntu and macOS. The tests cover link parsing, file names, queue controls, cancellation, local API checks, MP4 conversion, missing audio and the installed-app launcher. The YouTube integration test uses local HTTP fixtures, forces a primary failure and exercises PyTubeFix transfers and FFmpeg decoding. The tests never contact a video site. Live services can change independently of these tests.

### Build the installers

The installers are built by `.github/workflows/release.yml` on GitHub's hosted runners:

1. Set the new version in the `VERSION` file (for example `1.2.3`) and commit it.
2. Push a matching tag: `git tag v1.2.3 && git push origin v1.2.3`.
3. The workflow runs the tests, builds a self-contained bundle on each system (`packaging/build_bundle.py`: a relocatable Python 3.12 from python-build-standalone, checked against its SHA-256 sums, plus the newest dependencies allowed by `requirements.txt`), runs the tests again on that bundle, packages it (`packaging/windows/makofetch.iss`, `packaging/linux/build_linux.sh`, `packaging/macos/build_macos.sh`), installs, starts and uninstalls each installer as a smoke test, and attaches the files and `SHA256SUMS.txt` to the GitHub Release.

To rebuild an existing release, for example to pick up a newer yt-dlp, run the workflow by hand from the Actions tab and enter the tag. Without a tag it only produces test builds as workflow artifacts. The places for future code signing are marked in the workflow, the Inno Setup script and the macOS script. You can also build one platform locally on that platform: `python packaging/build_bundle.py --target linux-x86_64 --out build/bundle` followed by `bash packaging/linux/build_linux.sh build/bundle dist 1.2.3`.

## License

MakoFetch is released under the [MIT License](LICENSE). The tools it bundles and installs, including yt-dlp, PyTubeFix, FFmpeg and Node.js, keep their own licenses; see [THIRD-PARTY-LICENSES.txt](THIRD-PARTY-LICENSES.txt).
