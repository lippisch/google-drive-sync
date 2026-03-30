# Bug: Slash in document name is not handled correctly

## Description
When trying to pull a document that ciontain slash in the name, the tool fails to pull the document.

## Logs
╭─/Users/marianorozanski/project-state/projects/MM-advisors ⬢ v22.22.1                                                                                                       main
╰─ 26-03-30 15:55 ❯ gdrive-sync --pull-file
? Search for a Google Drive file (Ctrl+C to exit): meeting notes
? Found files: 1. Meeting Notes 2026/03/30 (My Drive ... > Meeting Notes 2026/03/30)
╭───────────────────────────────────────────────────────────────────────── Traceback (most recent call last) ─────────────────────────────────────────────────────────────────────────╮
│ /Users/marianorozanski/.local/share/uv/tools/google-drive-sync/lib/python3.13/site-packages/gdrive_sync/cli.py:152 in entrypoint                                                    │
│                                                                                                                                                                                     │
│   149 │                                                                                        ╭──────────────────────────────────── locals ────────────────────────────────────╮   │
│   150 │   if pull_file:                                                                        │           ctx = <click.core.Context object at 0x103d80ec0>                     │   │
│   151 │   │   try:                                                                             │  drive_client = <gdrive_sync.drive_client.DriveClient object at 0x103d838c0>   │   │
│ ❱ 152 │   │   │   _run_pull_file(Path.cwd(), drive_client)                                     │ global_config = <gdrive_sync.global_config.GlobalConfig object at 0x103d81160> │   │
│   153 │   │   except (DriveClientError, SyncError, UploadError, MetadataError) as exc:         │          pull = False                                                          │   │
│   154 │   │   │   console.print(f"[red]{exc}[/red]")                                           │     pull_file = True                                                           │   │
│   155 │   │   │   raise typer.Exit(code=1)                                                     │          push = False                                                          │   │
│                                                                                                │          sync = False                                                          │   │
│                                                                                                ╰────────────────────────────────────────────────────────────────────────────────╯   │
│                                                                                                                                                                                     │
│ /Users/marianorozanski/.local/share/uv/tools/google-drive-sync/lib/python3.13/site-packages/gdrive_sync/cli.py:112 in _run_pull_file                                                │
│                                                                                                                                                                                     │
│   109 │   if drive_client.is_google_doc(mime):                                                                                                                                      │
│   110 │   │   content = drive_client.export_google_doc(file["id"])                                                                                                                  │
│   111 │   │   target = output_dir / f"{name}.md"                                                                                                                                    │
│ ❱ 112 │   │   _write_file_with_prompt(target, content)                                                                                                                              │
│   113 │   │   return                                                                                                                                                                │
│   114 │                                                                                                                                                                             │
│   115 │   if drive_client.is_google_sheet(mime):                                                                                                                                    │
│                                                                                                                                                                                     │
│ ╭───────────────────────────────────────────────────────── locals ─────────────────────────────────────────────────────────╮                                                        │
│ │      content = b'# \xf0\x9f\x93\x9d Las notas\n\n30 mar 2026\n\n## 30 Min Meeting between Mariano Rozanski and Ma'+48786 │                                                        │
│ │ drive_client = <gdrive_sync.drive_client.DriveClient object at 0x103d838c0>                                              │                                                        │
│ │         file = {                                                                                                         │                                                        │
│ │                │   'parents': ['179l0kXa0tlpjmdIGYAfuPFvzuAhO1T1J'],                                                     │                                                        │
│ │                │   'id': '1i4RcpewrjA3N33bm6gzu5GpPdw0--d1Eq_QYuoYtjWc',                                                 │                                                        │
│ │                │   'name': 'Meeting Notes 2026/03/30',                                                                   │                                                        │
│ │                │   'mimeType': 'application/vnd.google-apps.document',                                                   │                                                        │
│ │                │   'modifiedTime': '2026-03-30T21:54:48.030Z'                                                            │                                                        │
│ │                }                                                                                                         │                                                        │
│ │         mime = 'application/vnd.google-apps.document'                                                                    │                                                        │
│ │         name = 'Meeting Notes 2026/03/30'                                                                                │                                                        │
│ │   output_dir = PosixPath('/Users/marianorozanski/project-state/projects/MM-advisors')                                    │                                                        │
│ │       target = PosixPath('/Users/marianorozanski/project-state/projects/MM-advisors/Meeting Notes 2026/03/30.md')        │                                                        │
│ ╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯                                                        │
│                                                                                                                                                                                     │
│ /Users/marianorozanski/.local/share/uv/tools/google-drive-sync/lib/python3.13/site-packages/gdrive_sync/cli.py:99 in _write_file_with_prompt                                        │
│                                                                                                                                                                                     │
│    96 │   │   if action == "Keep both (append timestamp)":                                                                                                                          │
│    97 │   │   │   timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")                                                                                                            │
│    98 │   │   │   path = path.with_name(f"{path.stem}-{timestamp}{path.suffix}")                                                                                                    │
│ ❱  99 │   path.write_bytes(content)                                                                                                                                                 │
│   100 │   console.print(f"Saved {path}")                                                                                                                                            │
│   101 │   return True                                                                                                                                                               │
│   102                                                                                                                                                                               │
│                                                                                                                                                                                     │
│ ╭────────────────────────────────────────────────────── locals ───────────────────────────────────────────────────────╮                                                             │
│ │ content = b'# \xf0\x9f\x93\x9d Las notas\n\n30 mar 2026\n\n## 30 Min Meeting between Mariano Rozanski and Ma'+48786 │                                                             │
│ │    path = PosixPath('/Users/marianorozanski/project-state/projects/MM-advisors/Meeting Notes 2026/03/30.md')        │                                                             │
│ ╰─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯                                                             │
│                                                                                                                                                                                     │
│ /Users/marianorozanski/.local/share/uv/python/cpython-3.13.3-macos-aarch64-none/lib/python3.13/pathlib/_abc.py:641 in write_bytes                                                   │
│                                                                                                                                                                                     │
│   638 │   │   """                                                                                                                                                                   │
│   639 │   │   # type-check for the buffer interface before truncating the file                                                                                                      │
│   640 │   │   view = memoryview(data)                                                                                                                                               │
│ ❱ 641 │   │   with self.open(mode='wb') as f:                                                                                                                                       │
│   642 │   │   │   return f.write(view)                                                                                                                                              │
│   643 │                                                                                                                                                                             │
│   644 │   def write_text(self, data, encoding=None, errors=None, newline=None):                                                                                                     │
│                                                                                                                                                                                     │
│ ╭───────────────────────────────────────────────────── locals ─────────────────────────────────────────────────────╮                                                                │
│ │ data = b'# \xf0\x9f\x93\x9d Las notas\n\n30 mar 2026\n\n## 30 Min Meeting between Mariano Rozanski and Ma'+48786 │                                                                │
│ │ self = PosixPath('/Users/marianorozanski/project-state/projects/MM-advisors/Meeting Notes 2026/03/30.md')        │                                                                │
│ │ view = <memory at 0x103f02bc0>                                                                                   │                                                                │
│ ╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯                                                                │
│                                                                                                                                                                                     │
│ /Users/marianorozanski/.local/share/uv/python/cpython-3.13.3-macos-aarch64-none/lib/python3.13/pathlib/_local.py:537 in open                                                        │
│                                                                                                                                                                                     │
│   534 │   │   """                                                                                                                                                                   │
│   535 │   │   if "b" not in mode:                                                                                                                                                   │
│   536 │   │   │   encoding = io.text_encoding(encoding)                                                                                                                             │
│ ❱ 537 │   │   return io.open(self, mode, buffering, encoding, errors, newline)                                                                                                      │
│   538 │                                                                                                                                                                             │
│   539 │   def read_text(self, encoding=None, errors=None, newline=None):                                                                                                            │
│   540 │   │   """                                                                                                                                                                   │
│                                                                                                                                                                                     │
│ ╭──────────────────────────────────────────────────── locals ────────────────────────────────────────────────────╮                                                                  │
│ │ buffering = -1                                                                                                 │                                                                  │
│ │  encoding = None                                                                                               │                                                                  │
│ │    errors = None                                                                                               │                                                                  │
│ │      mode = 'wb'                                                                                               │                                                                  │
│ │   newline = None                                                                                               │                                                                  │
│ │      self = PosixPath('/Users/marianorozanski/project-state/projects/MM-advisors/Meeting Notes 2026/03/30.md') │   