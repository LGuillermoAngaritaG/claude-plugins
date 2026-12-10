# guille-plugins

My Claude Code plugins, in one marketplace.

## Install

```bash
claude plugin marketplace add LGuillermoAngaritaG/claude-plugins
claude plugin install status-bar@guille-plugins
claude plugin install python@guille-plugins
claude plugin install diagrams@guille-plugins
claude plugin install claudish-to-english@guille-plugins
claude plugin install colab-video-studio@guille-plugins
claude plugin install podcast-generation@guille-plugins
claude plugin install ai-detection@guille-plugins
claude plugin install video-generation@guille-plugins
claude plugin install youtube-upload@guille-plugins
claude plugin install orca-skills@guille-plugins
claude plugin install paseo-skills@guille-plugins
claude plugin install t3-skills@guille-plugins
claude plugin install paper-writing@guille-plugins
```

To get later changes:

```bash
claude plugin marketplace update guille-plugins
```

## Plugins

| Plugin | What it does | Needs |
| --- | --- | --- |
| `status-bar` | A two-row band above the prompt: model, folder, git branch and diff, cost, timer, context use, and the 5-hour and 7-day limits. It also writes `~/.claude/rate-limit-cache.json` so other tools can read your usage. It sends no notifications. | Claude Code 2.1.286 or newer. It uses the function-hooks plugin API, which is early access and may change. |
| `python` | Three skills: `python-scaffold` starts a project with a layered layout, `python-development` adds code to that layout, `python-light-development` keeps a small project flat. | `uv` |
| `diagrams` | `improved-drawio` builds draw.io architecture diagrams on a computed grid, renders them, and checks the image before you see it. | Python with `playwright` and Chromium |
| `claudish-to-english` | Shows a plain-English rewrite of Claude Code messages next to the original. By Mike Gvozdev, MIT licence, moved here from my fork. | The Claude Code CLI, logged in |
| `colab-video-studio` | `generate-video-clips` plans with you, waits for your approval, then makes video (LTX-2.5), speech (Chatterbox), sound effects (Stable Audio 3) and music (ACE-Step) on a Google Colab GPU through a key-protected server, downloads the results and shuts the GPU down. [Plugin documentation](plugins/colab-video-studio/README.md#known-limits) reports one test item per generator on a real L4 (October 2026), with quality untuned; this is project-reported testing and does not establish production validation. | Python 3, a Google account with Colab compute units. You run one notebook per session. |
| `podcast-generation` | `podcast` writes an episode in English or Spanish in one of six types (two hosts, student teaches expert, adversarial, expert panel, story, professor), reads it back, checks how each word will be pronounced, then lints it, renders it with local Kokoro voices and checks the length against the target. | macOS, Homebrew; its `scripts/install.sh` sets up the voice |
| `ai-detection` | `check-paper` runs eight AI-writing detector agents in parallel on a paper (Typst, LaTeX, Markdown, Word or PDF), each with a different public or local skill, and combines their verdicts, the passages several of them flag and the errors they notice. It never edits the paper. [Plugin documentation](plugins/ai-detection/README.md) | WebFetch for raw.githubusercontent.com; optional local humanize, humanizer, stop-slop-v3 and no-slop skills |
| `video-generation` | Skills for narrated videos made on your Mac and AI clips: `math-video` (3Blue1Brown-style explainers), `explainer-video`, `news-video`, `ad-video` (product ads inside the platform safe zones) and `ai-clips` (the Colab generator, also kept in `colab-video-studio`). It carries the Remotion engine, scripts, sounds and fonts, and copies them into a workspace folder of yours with `scripts/workspace.sh`. | macOS, Node.js, ffmpeg, uv, the Kokoro voice of `two-host-podcast`; `atelier` with Codex for pictures; Colab for AI clips |
| `shorts` | `short-video` makes YouTube Shorts from scratch, 45 to 60 seconds and upright, one idea each, in the explainer, `sketch-video` (hand-drawn) or `story-video` (painted story) look, for one of your channels or any topic: one approval of the idea list, then each Short is built, checked, described and uploaded as private. It runs on the `video-generation` engine. | The `video-generation` plugin and its workspace; a Speechify key for channel voices |
| `youtube-upload` | Connect existing YouTube channels with upload-only OAuth and upload supplied videos, metadata and long-form thumbnails. Dry-run/private defaults, resumable retries and duplicate protection. [Plugin documentation](plugins/youtube-upload/README.md) | Python 3.10+, macOS Keychain for execution, your own Google Desktop OAuth client; no automatic installs or uploads |
| `orca-skills` | `council` asks the same question to several models (default Claude Fable 5.2, GPT 6.2 Astra, Gemini 4 Neon) as Orca workers nested under your session, keeps their chats open for follow-ups and writes one synthesis. `director` never does the job itself: it hands it to a worker (default GPT 6.2 Sol) in a child worktree, has a reviewer from another model family (default Claude Opus 5.5) check it, applies only the needed fixes, commits and merges. Members and roles are set in `~/.claude/orca-skills/*.conf`. [Plugin documentation](plugins/orca-skills/README.md) | The Orca app and its `orca` CLI; the agents you name (Claude, Codex, Antigravity by default) |
| `paseo-skills` | The same `council` and `director`, run as Paseo subagents of your session instead of Orca workers. Members and roles are set in `~/.claude/paseo-skills/*.conf`. [Plugin documentation](plugins/paseo-skills/README.md) | A session inside Paseo; the providers you name (Claude, Codex, Antigravity by default) |
| `t3-skills` | The same `council` and `director`, run as T3 Code child tasks of your thread, plus `orchestrate`, which hands every job to one cheaper agent (Pi by default) to save tokens. Members and roles are set in `~/.claude/t3-skills/*.conf`. [Plugin documentation](plugins/t3-skills/README.md) | A Claude session inside T3 Code; the providers you name (Claude, Codex, Antigravity by default), enabled in T3 Code |
| `paper-writing` | Four skills, one per document of a research paper repo: `paper-plan` (working title, summary and the task list, each status checked against the files), `paper-report` (materials, methods, results, discussion and conclusions, every result linked to its output with its status and limits), `paper-draft` (the binding bullet outline, with numbered contributions the conclusions answer) and `paper-structure` (sets up the folders, or checks a repo and proposes a move list it applies only after approval). [Plugin documentation](plugins/paper-writing/README.md) | A git repo per paper; a Typst or LaTeX manuscript |

## Develop

```bash
claude plugin validate .
claude plugin test plugins/status-bar
```

`status-bar`, `python` and `diagrams` set no `version`, so every pushed commit is a new release for them. `claudish-to-english` and `colab-video-studio` set one, so their users get changes only when that number goes up.
