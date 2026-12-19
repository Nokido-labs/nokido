# Accessibility

Nokido is alpha software maintained by one person. This page says plainly what is accessible today, what is not,
and how to tell us about a barrier. No formal accessibility audit has been carried out yet.

## How people use Nokido

| Surface | What it is | Accessibility today |
|---|---|---|
| MCP tools | The main surface: memory, guardrails and tools served to your coding agent (Claude Code, Codex CLI, Cline...) | Inherits the accessibility of the agent you already use. Tool results are plain text or JSON. |
| `nokido` command line | Install, start, diagnose | Plain-text output, usable with a screen reader in any terminal. |
| Terminal UI (Textual) | Optional dashboard | Uses colour and Rich markup to convey state; not tested with screen readers. |
| Windows tray | Owner approvals and alerts | Windows only; relies on desktop notifications; not tested with screen readers. |

## Our commitment

- Every piece of information shown in the terminal UI or the tray must also be available as plain text through the
  command line or an MCP tool, so no task requires the visual interfaces.
- State is never conveyed by colour alone in new interface work.
- Accessibility reports are treated as bugs, not feature requests.

## Known limitations

- The terminal UI and the tray have not been tested with assistive technologies.
- Colour is still used as the main status signal in parts of the terminal UI.
- The tray exists on Windows only; Linux and macOS users rely on the command line and MCP tools.
- Documentation is in English, with some internal notes in French.

## Report a barrier

Open an issue with the **Bug report** form and start the title with `[accessibility]`. Say which surface you used,
your operating system, and the assistive technology involved (screen reader, magnifier, keyboard-only use...).
If you prefer not to post publicly, start a Discussion.
