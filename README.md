Advanced Pipeline Archive.org PDF Renamer v2.5

A production-ready, intelligent bulk renaming tool that transforms cryptic PDF filenames into beautiful, readable titles using live metadata from Archive.org. Built with smart pattern detection, multi-layer sanitization, and a gorgeous CLI interface.

📦 Installation
  
     Prerequisites
        Python 3.8 or higher
        pip (Python package manager) requests beautifulsoup4 rich

        Step 1: Install Dependencies
        pip install requests beautifulsoup4 rich

        Step 2: Save the Script
        Save the code below as archive_renamer.py:
          # Copy the full code from the code block or save it
          # Save it as apapdfr.py

       Step 3: Make Executable (Optional)
        chmod +x apapdfr.py
        
       Step 4: Test Installation
        python apapdfr.py --help

| Feature                             | Description                                                               | Magic                                                    |
| ----------------------------------- | ------------------------------------------------------------------------- | -------------------------------------------------------- |
| 🔍 **Smart File Discovery**         | Recursively scans directories with intelligent filtering                  | Auto-finds PDFs by length, character rules               |
| 🌐 **Live Metadata Extraction**     | Fetches real titles & years from Archive.org with caching                 | Turns `gatsby_fitzgerald_01` → `The Great Gatsby (1925)` |
| 📚 **Volume Pattern Detection**     | `vol 1`, `Volume 2`, `Vol_3` → `v01`, `v02`, `v03`                        | Zero-padded for natural sorting                          |
| 📅 **Year-Range Formatting**        | `1925-1930` → `(1925-1930)`                                               | Auto-wraps ranges in parentheses                         |
| ✂️ **Comma-Space Cleanup**          | Removes commas before spaces                                              | Cleaner, more readable titles                            |
| 🎨 **Smart Capitalization**         | Intelligent title case preserving `v##` and `&`                           | `the great gatsby vol 2` → `The Great Gatsby v02`        |
| 🔤 **Dual Ampersand Control**       | `&` ↔ `and` conversion with word-boundary detection                       | `--use-ampersand` replaces "and" with `&`                |
| 🛡️ **Cross-Platform Sanitization** | Removes illegal chars, normalizes Unicode, handles Windows reserved names | Works flawlessly everywhere                              |
| 💾 **Persistent JSON Cache**        | Stores metadata across runs                                               | **10x faster** on re-runs                                |
| 🎭 **Dry-Run Preview Mode**         | Shows beautiful table of planned operations                               | Zero-risk testing                                        |
| 🛡️ **Automatic Backup System**     | Creates `.bak` files before renaming (can disable)                        | 100% rollback capability                                 |
| 💥 **Smart Collision Handling**     | `skip`, `overwrite`, or auto-increment `rename`                           | Never lose files                                         |
| 📊 **Rich CLI Interface**           | Progress bars, colored tables, panels, interactive prompts                | Feels like a native app                                  |
| 📝 **Audit Logging**                | Exports JSON logs with timestamps                                         | Full accountability                                      |
| ⚡ **Rate Limiting**                 | Respects Archive.org with adjustable delays                               | Good API citizenship                                     |

        

🚩 Complete Command-Line Reference
| Flag                    | Short    | Type     | Default            | Description                                                    |
| ----------------------- | -------- | -------- | ------------------ | -------------------------------------------------------------- |
| `directory`             | -        | Path     | **Required**       | Target directory to scan recursively for PDFs                  |
| `--template`            | `-t`     | string   | `{Title} ({Year})` | Filename pattern using placeholders                            |
| `--replace-ampersand`   | `-r`     | flag     | `False`            | Replace `&` with "and" when fetching from Archive.org          |
| `--use-ampersand`       | `-a`     | flag     | `False`            | Replace "and" with `&` in final filename (word-boundary aware) |
| `--min-length`          | -        | int      | `15`               | Minimum filename length to process                             |
| `--max-length`          | -        | int      | `30`               | Maximum filename length to process                             |
| `--dry-run`             | `-d`     | flag     | `False`            | **Preview mode**—show what would happen without renaming       |
| `--verbose`             | `-v`     | flag     | `False`            | Enable debug logging with detailed sanitization steps          |
| `--rate-limit`          | -        | float    | `1.0`              | Seconds to wait between API requests                           |
| `--cache-file`          | -        | Path     | `None`             | Path to JSON cache file for persistent metadata storage        |
| **`--disable-backups`** | **`-b`** | **flag** | `False`            | **Disable `.bak` backup creation (DANGEROUS)**                 |
| `--collision-strategy`  | -        | choice   | `skip`             | How to handle duplicates: `skip`, `overwrite`, or `rename`     |
| `--no-log`              | -        | flag     | `False`            | Disable audit log export                                       |
| `--help`                | `-h`     | flag     | -                  | Show help message and examples                                 |

🔤 Template Placeholders
Extension is appended automatically!
| Placeholder      | Description                        | Example                |
| ---------------- | ---------------------------------- | ---------------------- |
| `{Title}`        | Sanitized title from Archive.org   | `The Great Gatsby v02` |
| `{Year}`         | Extracted 4-digit publication year | `1925`                 |
| `{OriginalName}` | Original filename stem             | `gatsby_fitzgerald_01` |

🛡️ Multi-Layer Sanitization Engine
    
    11 Layers of Processing:
    1. Unicode Normalization (NFC form)
    2. Illegal Character Removal (< > : " / \ | ? * and control chars)
    3. Comma-Space Cleanup (,  →  )
    4. Year-Range Formatting (1925-1930 → (1925-1930))
    5. Volume Pattern Transformation (vol 1 → v01, Volume 2 → v02)
    6. Ampersand Replacement (and → & if enabled)
    7. Intelligent Capitalization (Title case, preserves v## and &)
    8. Whitespace Normalization
    9. Trailing Dot/Space Removal
    10. Windows Reserved Name Handling (CON, PRN, etc.)
    11. Empty Filename Guard

🎯 Example Usage

    1. Safe Preview Mode (Always Start Here!)
      python archive_renamer.py ~/Documents/PDFs --template "{Title} ({Year})" --dry-run
    2. Verbose Debug with All Transformations
      python archive_renamer.py /path/to/pdfs --verbose --use-ampersand --template "{Title} ({Year})" --dry-run
    3. Production Run with Cache
      python archive_renamer.py /mnt/library --template "{Title} v-- {Year}" --cache-file ~/.cache/archive_renamer.json --collision-strategy rename --rate-limit 1.5
    4. Aggressive Bulk Mode (No Backups ⚠️)
      python archive_renamer.py /bulk/pdfs --min-length 10 --max-length 50 --rate-limit 0.5 --collision-strategy overwrite --disable-backups --no-log
    5. Series Standardization
      python archive_renamer.py /series/comics --template "{Title} {Year}" --use-ampersand --collision-strategy rename
      Transforms Amazing Spider-Man Volume 1 → Amazing Spider-Man v01 (1963).pdf
    6. Preserve Original Names
      python archive_renamer.py /academic/pdfs --template "{OriginalName} - {Title} ({Year})" --use-ampersand --verbose

📊 What You Get

     Dry-Run Preview
    ┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
    ┃                        🎭 DRY-RUN PREVIEW MODE                         ┃
    ┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛
    ┏━━━┳━━━━━━━━━━━━━━━━━━━━━━┳━━━┳━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━┳━━━━━━┳━━━━━━━━━━━━┓
    ┃ # ┃ Original             ┃ → ┃ New Filename         ┃ Title       ┃ Year ┃ Status     ┃
    ┣━━━╋━━━━━━━━━━━━━━━━━━━━━━╋━━━╋━━━━━━━━━━━━━━━━━━━━━━╋━━━━━━━━━━━━━╋━━━━━━╋━━━━━━━━━━━━┫
    ┃ 1 ┃ gatsby_fitzgerald01  ┃ → ┃ The Great Gatsby.pdf ┃ The Great…  ┃ 1925 ┃ Will Rename┃
    ┃ 2 ┃ spiderman_vol_2      ┃ → ┃ Amazing Spider-Man v ┃ Amazing S…  ┃ 1963 ┃ Will Rename┃
    ┃ 3 ┃ war_and_peace        ┃ → ┃ War & Peace (1869).pdf┃ War & Pea…  ┃ 1869 ┃ Will Rename┃
    ┗━━━┻━━━━━━━━━━━━━━━━━━━━━━┻━━━┻━━━━━━━━━━━━━━━━━━━━━━┻━━━━━━━━━━━━━┻━━━━━━┻━━━━━━━━━━━━┛

Final Statistics

    ┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
    ┃      Final Statistics        ┃
    ┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫
    ┃ 📁 Processed:      203       ┃
    ┃ ✅ Success:        198       ┃
    ┃ ❌ Skipped:          5       ┃
    ┃                              ┃
    ┃ Mode: DRY-RUN                ┃
    ┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛

💎 Pro Tips
| Tip               | Command                                                                                        |
| ----------------- | ---------------------------------------------------------------------------------------------- |
| **Test small**    | `mkdir test && cp 5_pdfs test/ && archive_renamer.py test --dry-run`                           |
| **Find + Rename** | `find . -name "*.pdf" -mtime -7 -exec archive_renamer.py {} --dry-run \;`                      |
| **Cron job**      | `0 2 * * * archive_renamer.py /mnt/pdfs --cache-file /tmp/cache.json`                          |
| **Cloud drive**   | `rclone mount gdrive:~/pdfs /mnt && archive_renamer.py /mnt --cache-file ~/.cache/gdrive.json` |
| **Force refresh** | `rm ~/.cache/archive_renamer.json` to clear cache                                              |
| **Batch folders** | `for dir in */; do archive_renamer.py "$dir" --collision-strategy rename; done`                |

🛡️ Safety First

    ✅ Always --dry-run first
    ✅ Backups enabled by default (.bak files)
    ✅ --collision-strategy skip protects files
    ✅ Interactive confirmation (unless dry-run/verbose)
    ✅ Graceful Ctrl+C handling
    ✅ Audit logs auto-exported
    ⚠️ --disable-backups removes safety net—use with extreme caution

🔧 Technical Specs

    Python: 3.8+
    Dependencies: requests beautifulsoup4 rich
    Cache: JSON, persistent across runs
    Logs: JSON with ISO 8601 timestamps
    Unicode: Full NFC normalization
    API: Respects Archive.org rate limits
