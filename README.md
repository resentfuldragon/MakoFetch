# MakoFetch

Save a public video to your computer as a single MP4. Paste a Rumble, YouTube, Reddit or X/Twitter link, choose a resolution and click **Download**. MakoFetch joins separate video and audio streams and checks the finished file for an audio track by default.

![MakoFetch local downloader with quality, audio and queue controls](docs/interface.png)

## Screenshots

| Download queue (sample entries) | Narrow screen |
| --- | --- |
| <img src="docs/queue.png" alt="Queue with saved, downloading and waiting videos" width="560"> | <img src="docs/mobile.png" alt="MakoFetch in a narrow window" width="240"> |

## Get started

Use a 64-bit computer with [Python 3.12](https://www.python.org/downloads/) installed. Extract the entire project before launching it. The first start requires internet access and can take a few minutes while Python installs the tools in a private `.venv` folder. No separate Node.js or FFmpeg setup is needed on supported platforms.

| Platform | Start |
| --- | --- |
| Windows 10 or 11 | Double-click **start.bat**. If Windows cannot find Python, rerun the Python installer with **Add Python to PATH** selected. |
| Linux or macOS | Open a terminal in the project folder and run `sh start.sh`. On Ubuntu, install `python3-venv` if the system reports that venv is unavailable. |

1. Keep the launcher window open. The interface opens in your browser. If needed, copy the local address printed in the terminal.
2. Paste one video link and select **Best available** or a maximum height from 360p to 1080p. Best available can select higher resolutions.
3. Leave **Require audio** on to reject files without audio tracks. Turn it off for intentionally silent videos. A track check cannot detect silence encoded into a valid audio stream.
4. Select **Download**. Add further links while the queue runs. Separate video and audio transfers each have their own progress, so a percentage can restart before conversion.
5. Select **Open folder** to see the files in `~/Downloads/MakoFetch`. On Windows this defaults to the Downloads folder under your user profile. Existing names receive a number. **Clear finished** only removes entries from the screen.

Press Ctrl+C in the terminal to quit. Closing the browser tab leaves the local service running. The queue and its history last for the current session. **Retry** keeps the original settings. To change settings, submit the URL again.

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

## Maintenance

Sites change. If a public post stops working, close the app and update its dependencies from a terminal in the project directory.

| Action | Windows PowerShell | Linux / macOS |
| --- | --- | --- |
| Update and start | `.\start.bat --update` | `sh start.sh --update` |
| Choose a destination | `.\start.bat --output "D:\Videos"` | `sh start.sh --output "$HOME/Videos"` |
| Skip browser launch | `.\start.bat --no-browser` | `sh start.sh --no-browser` |

If a site returns 403, 429 or a login prompt, check that the original post plays while signed out. Wait before retrying a rate-limited request. A resolution limit can exclude all available versions, so try **Best available**. Keep enough free space for the source tracks and a converted copy. After a forced shutdown, incomplete temporary folders beginning with `.mako-` may remain in the destination.

## Architecture

- The Python service binds exclusively to 127.0.0.1 on a randomly assigned port. It checks the host, origin and per-session token on API requests. Keep it local. Never expose it through a public proxy.
- The interface loads its styles, JavaScript and artwork from the project. Media requests go from your computer to the source services and their CDNs. There is no MakoFetch account, database or analytics service.
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) selects streams. Its default extras supply the YouTube challenge scripts and [nodejs-wheel-binaries](https://pypi.org/project/nodejs-wheel-binaries/) provides the JavaScript runtime.
- [FFmpeg](https://ffmpeg.org/) from [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) prepares the MP4. Compatible H.264 and AAC streams are copied. Other codecs are converted when needed. Each dependency has its own license.
- Use Python 3.10 or newer with available binary wheels. Python 3.12 is the recommended version.

## Development

After the first launch, run the offline tests from the project root.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

```sh
.venv/bin/python -m unittest discover -s tests -v
```

The GitHub Actions workflow runs the tests on Windows, Ubuntu and macOS. The tests cover link parsing, file names, queue controls, cancellation, local API checks, MP4 conversion and missing audio. The YouTube integration test uses local HTTP fixtures, forces a primary failure and exercises PyTubeFix transfers and FFmpeg decoding. The tests never contact a video site. Live services can change independently of these tests.

## License

MakoFetch is released under the [MIT License](LICENSE). The tools it installs, including yt-dlp, PyTubeFix and FFmpeg, keep their own licenses.
