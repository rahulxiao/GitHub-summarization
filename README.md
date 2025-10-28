## GitHub-summarization

Generate a concise, professional JavaScript-style portfolio object from any public GitHub repository. The tool fetches repo metadata (README, languages, file tree), asks you optional questions, and can use an AI model to polish your description.

### Features
- Extracts title, description, images, category, and technologies
- Optional AI refinement of your custom description
- Supports live URL inclusion (`link`) and repository URL (`github`)
- Windows-friendly: includes a `.bat` runner

### Output example
```js
{
  id: "6",
  title: "Arcade3in1",
  description: "A 3-in-1 arcade game collection featuring Pac-Man, Breakout, and Xiao Agent built using C++ and OpenGL.",
  image: "/arcade3in1-cover.jpg",
  images: ["/arcade3in1-cover.jpg", "/arcade3in1-pacman.jpg", "/arcade3in1-breakout.jpg"],
  category: "Game Development",
  technologies: ["C++", "OpenGL", "GLUT"],
  github: "https://github.com/owner/repo",
  link: "https://example.com/live"
}
```

## Quick start

### Prerequisites
- Python 3.8+
- Optional: OpenRouter API key for AI refinement

### Windows (recommended)
Use the provided batch file and follow prompts:
```bat
run_repo_to_portfolio_object.bat owner/repo
```
Or run and type the repo when asked:
```bat
run_repo_to_portfolio_object.bat
```

### Cross-platform (Python directly)
```bash
python repo_to_portfolio_object.py owner/repo
# or
python repo_to_portfolio_object.py
```

## Interactive flow
After fetching repo data, the script asks:
- “Do you want to provide a custom description? (y/N)”
  - If yes, your text is sent to the AI to be rewritten into a concise, professional summary.
- “Is this project live? (y/N)”
  - If yes, enter your live URL. It’s included as `link` and appended to the local `description` as “— Live: <url>”.

## AI refinement
Set your API key to enable polishing. The `.bat` sets defaults if not provided.
- Env vars:
  - `OPENROUTER_API_KEY`: OpenRouter key
  - `OPENROUTER_MODEL`: comma-separated models to try (first wins)

Defaults used by the runner:
- `OPENROUTER_API_KEY`: your provided key
- `OPENROUTER_MODEL`: `nvidia/nemotron-nano-9b-v2:free,openai/gpt-oss-20b:free`

You can override before running:
```bat
set OPENROUTER_API_KEY=sk-or-...
set OPENROUTER_MODEL=nvidia/nemotron-nano-9b-v2:free,openai/gpt-oss-20b:free
run_repo_to_portfolio_object.bat owner/repo
```

## Environment variables (optional)
- `GITHUB_TOKEN`: increases GitHub API rate limits
- `OPENROUTER_API_KEY`: enables AI polishing
- `OPENROUTER_MODEL`: models to try in order

## Notes
- Works with inputs like `https://github.com/owner/repo` or `owner/repo`.
- If AI is unavailable, the script falls back to a locally generated object using your exact description.