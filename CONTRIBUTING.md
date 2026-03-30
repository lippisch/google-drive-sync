# Contributing to google-drive-sync

## Development Setup

```bash
# Clone and install for development
git clone <repo-url>
cd google-drive-sync

# Install with uv
uv tool install .

# Or use a virtual environment
uv venv
source .venv/bin/activate
uv pip install -e .
```

## Version Management

**For AI Assistants:** When making code changes, bump the version number in `pyproject.toml` according to these rules:

### When to Bump Version

- **Bump the version** for:
  - New features
  - Bug fixes
  - Code refactoring that affects functionality
  - Dependency updates

- **Don't bump the version** for:
  - Documentation-only changes
  - Comment updates
  - README edits
  - `.gitignore` or other config files

### Semantic Versioning Rules

Follow [Semantic Versioning](https://semver.org/) (MAJOR.MINOR.PATCH):

- **MAJOR** (e.g., 1.0.0 → 2.0.0): Breaking changes that affect existing users
  - Removing CLI commands or flags
  - Changing metadata schema without migration
  - Incompatible API changes
  - *Ask user for confirmation before bumping MAJOR*

- **MINOR** (e.g., 1.0.0 → 1.1.0): New features, backward-compatible additions
  - Adding new CLI commands or options
  - New file type support
  - Enhanced functionality
  - *Can be done automatically by AI assistants*

- **PATCH** (e.g., 1.0.0 → 1.0.1): Bug fixes, small improvements
  - Fixing crashes or errors
  - Performance improvements
  - Refactoring without user-facing changes
  - *Can be done automatically by AI assistants*

### Examples

```
Bug fix for slash handling → 1.0.0 → 1.0.1 (PATCH)
Add --pull-file command → 1.0.1 → 1.1.0 (MINOR)
Change metadata schema → 1.1.0 → 2.0.0 (MAJOR, ask first)
Update README only → no version bump
```

## Code Style

Follow standard Python conventions:

- **PEP 8** style guidelines
- **Type hints** for function signatures (using `from __future__ import annotations`)
- **Docstrings** for public functions and classes
- **Minimal inline comments** - only for complex/non-obvious logic

## Testing

This project uses **manual testing** rather than formal unit tests:

- Test changes manually with real Google Drive files
- Verify both `--pull-file` and regular sync operations
- Check edge cases (special characters, multi-sheet files, etc.)

## Dependencies

When adding dependencies:

- **Standard libraries** (like `pathlib`, `json`, `re`) - add freely
- **Minor utility libraries** - use judgment, prefer built-in solutions
- **Significant new libraries** - ask the user first before adding
- Always specify minimum version in `pyproject.toml`

## Updating Installed Tool

After making changes, reinstall with:

```bash
uv tool install --force .
```

This updates `~/.local/bin/gdrive-sync` with your latest changes.

## Commit Messages

Use descriptive, casual style:

- ✅ "Added filename sanitization for special characters"
- ✅ "Fixed crash when file name contains slashes"
- ✅ "Updated README with new --pull-file flag"
- ❌ "feat: add sanitization" (too formal)
- ❌ "Fix bug" (too vague)

## Project Structure

```
src/gdrive_sync/
├── cli.py              # Main CLI entrypoint and commands
├── auth.py             # Google OAuth authentication
├── drive_client.py     # Google Drive API wrapper
├── sync_manager.py     # Sync logic for pull operations
├── uploader.py         # Push logic for uploading .md files
├── metadata.py         # Metadata tracking (v3.0 schema)
├── folder_picker.py    # Interactive folder selection
├── interactive.py      # Questionary prompts
├── status.py           # Status reporting
├── local_config.py     # Local .gdrive-sync detection
├── global_config.py    # Global ~/.config/gdrive-sync/ management
└── utils.py            # Utility functions
```

## Common Development Tasks

### Adding a new CLI command
1. Add command function in `cli.py` with `@app.command()` decorator
2. Update README with usage example
3. Bump MINOR version

### Fixing a bug
1. Identify the issue and root cause
2. Implement fix in appropriate module
3. Test manually with affected scenarios
4. Bump PATCH version

### Modifying metadata schema
1. Update `DEFAULT_VERSION` in `metadata.py`
2. Add migration logic in `_upgrade_if_needed()`
3. Test migration with existing metadata files
4. Bump MAJOR version (breaking change)
5. Document migration in release notes
