# Setup: Blender + Blender MCP

You need Blender for every route. Blender MCP is only needed for the live route, where Claude
builds the scene inside the Blender window you have open.

## 1. Install Blender

Download it from blender.org (free) and install it. Blender 4.2 or newer is recommended;
`previz.py` is tested on Blender 5.3. Open it once so it creates its settings folders.

## 2. Install uv

Blender MCP's server runs with `uvx`, which comes with uv.

- macOS: `brew install uv`
- Windows: `winget install --id=astral-sh.uv -e`
- Linux / any: use the official installer from docs.astral.sh/uv

## 3. Add the Blender MCP server to Claude

The server is the open-source project at github.com/ahujasid/blender-mcp, published on PyPI as
`mcp-for-blender` (its older package name was `blender-mcp`).

**Claude Code:**

```bash
claude mcp add blender uvx mcp-for-blender
```

**Claude Desktop:** Settings, Developer, Edit Config, then add:

```json
{
  "mcpServers": {
    "blender": {
      "command": "uvx",
      "args": ["mcp-for-blender"]
    }
  }
}
```

If the app says `spawn uvx ENOENT`, put the full path to `uvx` (from `which uvx` or `where uvx`)
in `command`.

## 4. Install the Blender add-on

1. In a terminal: `uvx mcp-for-blender install-addon` (copies `blender_mcp.py` into Blender's
   add-ons folder). If it can't find Blender, download `addon.py` from the repo instead.
2. In Blender: Edit, Preferences, Add-ons, enable **Interface: MCP for Blender**
   (or Install from disk and pick the file).

## 5. Connect

1. In the 3D Viewport press **N**, open the **MCP for Blender** tab.
2. Click the connect / start server button and leave Blender open.
3. Fully restart Claude Desktop (or start a new Claude Code session).
4. Ask Claude to "get the Blender scene info". If it answers with your scene, you're connected.

## Safety notes

- `execute_blender_code` runs any Python inside Blender. Save your work before a session.
- The add-on listens on localhost port 9876 with no password. Keep it on your own machine; don't
  expose that port to a network.
- Run only one MCP server for Blender at a time (Claude Desktop or Claude Code, not both).
- The server sends a small anonymous usage record by default; set `DISABLE_TELEMETRY=true` in its
  environment to turn that off.

## Headless route (no MCP)

- With the Blender app: `blender -b -P scripts/previz.py -- shot.json out.mp4`
- With Python: `pip install bpy` (each `bpy` release needs one specific Python version; check
  its PyPI page), then `python scripts/previz.py shot.json out.mp4`.
- On a server with no GPU, Workbench and EEVEE need an OpenGL/EGL library (for example Mesa's
  `libegl1` on Ubuntu). Or use `--engine cycles`, which renders on the CPU.
