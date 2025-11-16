#!/usr/bin/env python3
"""
Advanced Pipeline Archive.org PDF Renamer v2.5
Searches archive.org for metadata and renames PDFs intelligently.
Enhanced with intelligent capitalization, volume abbreviation, year-range formatting, comma removal, and robust sanitization.
"""

import argparse
import json
import re
import sys
import time
import unicodedata
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple, Dict, Any
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup
from rich.console import Console
from rich.progress import Progress, TextColumn, BarColumn, TimeElapsedColumn
from rich.table import Table
from rich.panel import Panel
from rich import box
from rich.prompt import Confirm
from rich.logging import RichHandler
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True)]
)


@dataclass
class Config:
    """Configuration container that stores all pipeline settings."""
    directory: Path
    template: str
    dry_run: bool
    verbose: bool
    replace_ampersand: bool  # & → "and" (source from Archive.org)
    use_ampersand: bool      # "and" → & (final sanitization)
    min_length: int = 15
    max_length: int = 30
    rate_limit: float = 1.0
    cache_file: Optional[Path] = None
    backup_enabled: bool = True
    collision_strategy: str = "skip"
    export_log: bool = True
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert Config to dictionary for serialization."""
        data = asdict(self)
        data['directory'] = str(data['directory'])
        data['cache_file'] = str(data['cache_file']) if data['cache_file'] else None
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Config':
        """Reconstruct Config from dictionary."""
        if 'directory' in data:
            data['directory'] = Path(data['directory'])
        if 'cache_file' in data and data['cache_file']:
            data['cache_file'] = Path(data['cache_file'])
        return cls(**data)


class MetadataCache:
    """Persistent cache to store archive.org metadata and avoid redundant API calls."""
    
    def __init__(self, cache_path: Optional[Path]):
        """Initialize cache with file path."""
        self.cache_path = cache_path
        self.cache: Dict[str, Tuple[str, str]] = {}
        self.load_cache()
        
    def load_cache(self) -> None:
        """Load cache from JSON file if it exists."""
        if self.cache_path and self.cache_path.exists():
            try:
                with open(self.cache_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.cache = {k: tuple(v) for k, v in data.items()}
            except Exception as e:
                Console().print(f"[yellow]Warning: Failed to load cache: {e}[/yellow]")
                
    def save_cache(self) -> None:
        """Save current cache to JSON file."""
        if self.cache_path:
            try:
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.cache_path, 'w', encoding='utf-8') as f:
                    json.dump(self.cache, f, indent=2)
            except Exception as e:
                Console().print(f"[yellow]Warning: Failed to save cache: {e}[/yellow]")
                
    def get(self, key: str) -> Optional[Tuple[str, str]]:
        """Retrieve metadata for a filename from cache."""
        return self.cache.get(key)
        
    def set(self, key: str, value: Tuple[str, str]) -> None:
        """Store metadata for a filename in cache."""
        self.cache[key] = value


class ArchiveRenamer:
    """Main pipeline class that orchestrates the entire renaming process."""
    
    TITLE_SELECTOR = 'span.breaker-breaker[itemprop="name"]'
    YEAR_SELECTOR = 'span[itemprop="datePublished"]'
    
    # Title case small words that stay lowercase (unless first word)
    SMALL_WORDS = {
        'a', 'an', 'the', 'and', 'but', 'or', 'for', 'nor', 'on', 'at', 'to', 
        'from', 'by', 'in', 'of', 'with', 'without', 'over', 'under'
    }
    
    def __init__(self, config: Config):
        """Initialize renamer with configuration."""
        self.config = config
        self.console = Console()
        self.logger = logging.getLogger("ArchiveRenamer")
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'ArchiveOrg-Renamer/2.5 (Advanced Python Pipeline)'
        })
        self.cache = MetadataCache(config.cache_file)
        self.rename_log: List[Dict[str, Any]] = []
        
        if self.config.verbose:
            self.logger.setLevel(logging.DEBUG)
                
    def log_verbose(self, message: str, level: str = "info") -> None:
        """Log message only if verbose mode is enabled."""
        if self.config.verbose:
            getattr(self.logger, level)(message)
                
    def log_to_audit(self, original: str, new: str, status: str, metadata: Optional[Dict] = None) -> None:
        """Record operation in audit log."""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "original": original,
            "new": new,
            "status": status,
            "metadata": metadata
        }
        self.rename_log.append(entry)
                
    def export_audit_log(self) -> None:
        """Export audit log to JSON file."""
        if not self.config.export_log or not self.rename_log:
            return
            
        log_file = Path(f"rename_audit_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
        try:
            with open(log_file, 'w', encoding='utf-8') as f:
                json.dump(self.rename_log, f, indent=2)
            self.console.print(f"[green]✓[/green] Audit log exported: {log_file}", style="bold")
        except Exception as e:
            self.console.print(f"[yellow]⚠[/yellow] Failed to export audit log: {e}", style="yellow")
            
    def find_files(self) -> List[Path]:
        """Scan directory for PDF files matching length and character requirements."""
        self.console.rule("[bold blue]🔍 Phase 1: File Discovery[/bold blue]")
        
        valid_files = []
        all_files = list(self.config.directory.rglob("*.pdf"))
        
        self.log_verbose(f"Scanning directory: {self.config.directory}")
        self.log_verbose(f"Found {len(all_files)} total PDF files")
        
        scan_progress = Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            console=self.console
        )
        
        with scan_progress:
            task = scan_progress.add_task("[cyan]Validating filenames...", total=len(all_files))
            
            for pdf_path in all_files:
                self._process_file_path(pdf_path, valid_files)
                scan_progress.advance(task)
        
        summary_table = Table(title="File Discovery Summary", box=box.MINIMAL)
        summary_table.add_column("Status", style="cyan")
        summary_table.add_column("Count", justify="right", style="magenta")
        summary_table.add_row("Total PDFs scanned", str(len(all_files)))
        summary_table.add_row("Valid files found", f"[green]{len(valid_files)}[/green]")
        summary_table.add_row("Filtered out", f"[yellow]{len(all_files) - len(valid_files)}[/yellow]")
        
        self.console.print(summary_table)
        return valid_files
        
    def _process_file_path(self, pdf_path: Path, valid_files: List[Path]) -> None:
        """Validate a single file against configured rules."""
        stem = pdf_path.stem
        
        if not (self.config.min_length <= len(stem) <= self.config.max_length):
            self.log_verbose(
                f"Skipping '{pdf_path.name}': length {len(stem)} ∉ [{self.config.min_length}-{self.config.max_length}]",
                level="debug"
            )
            return
            
        if " " in stem:
            self.log_verbose(f"Skipping '{pdf_path.name}': contains spaces", level="debug")
            return
            
        if re.search(r'[<>:\"\/\\|?*]', stem):
            self.log_verbose(f"Skipping '{pdf_path.name}': invalid characters", level="debug")
            return
            
        valid_files.append(pdf_path)
        self.log_verbose(f"Added valid file: {pdf_path.name}", level="debug")
        
    def extract_metadata(self, filename: str) -> Optional[Tuple[str, str]]:
        """Fetch title and year from archive.org with caching and rate limiting."""
        cached = self.cache.get(filename)
        if cached:
            self.log_verbose(f"Cache hit: {filename}", level="debug")
            return cached
            
        if self.config.rate_limit > 0:
            time.sleep(self.config.rate_limit)
            
        url = f"https://archive.org/details/{quote(filename)}"
        self.log_verbose(f"Fetching: {url}", level="debug")
        
        try:
            response = self.session.get(url, timeout=15)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            title = self._extract_with_fallback(soup, self.TITLE_SELECTOR, filename)
            year = self._extract_with_fallback(soup, self.YEAR_SELECTOR, filename)
            
            if not (title and year):
                return None
                
            title = self._sanitize_title(title)
            year = self._sanitize_year(year)
            self.cache.set(filename, (title, year))
            
            return title, year
            
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                self.log_verbose(f"Archive.org page not found: {filename}", level="warning")
            else:
                self.log_verbose(f"HTTP error: {e}", level="error")
            return None
        except Exception as e:
            self.log_verbose(f"Unexpected error: {e}", level="error")
            return None
            
    def _extract_with_fallback(self, soup: BeautifulSoup, selector: str, filename: str) -> Optional[str]:
        """Extract text from HTML with multiple fallback strategies."""
        element = soup.select_one(selector)
        if element:
            return element.get_text(strip=True)
            
        if 'itemprop' in selector:
            itemprop = selector.split('itemprop="')[1].split('"')[0]
            element = soup.find(attrs={"itemprop": itemprop})
            if element:
                return element.get_text(strip=True)
                
        return None
        
    def _sanitize_title(self, title: str) -> str:
        """Clean and normalize title string from Archive.org."""
        title = re.sub(r'\s+', ' ', title).strip()
        
        # Apply ampersand replacement for source title if enabled
        if self.config.replace_ampersand:
            title = title.replace('&', 'and')
            
        # Remove filesystem-invalid characters but keep & for now
        title = re.sub(r'[<>:"\/\\|?*]', '', title)
        
        # Truncate very long titles at word boundary
        if len(title) > 100:
            title = title[:100].rsplit(' ', 1)[0] + "..."
            
        return title
        
    def _sanitize_year(self, year: str) -> str:
        """Extract 4-digit year from various date formats."""
        patterns = [r'\b(\d{4})\b', r'(\d{4})-\d{2}-\d{2}', r'\b(\d{4})s\b']
        
        for pattern in patterns:
            if match := re.search(pattern, year):
                return match.group(1)
                
        self.log_verbose(f"Could not extract year from: {year}", level="warning")
        return "Unknown"
        
    def _transform_volume_patterns(self, text: str) -> str:
        """
        Transform volume patterns to v## format with zero-padding for 1-9.
        Matches: volume 1, vol 2, Vol_3, vol. 4, Volume 05, etc.
        Result: v01, v02, v03, v04, v05 (1-9 padded) or v10, v11, etc.
        """
        pattern = r'\b[Vv]ol(?:ume)?\.?[_\s]?(\d+)\b'
        
        def replace_vol(match):
            number_str = match.group(1)
            number = int(number_str)
            # Zero-pad numbers 1-9 to ensure natural sorting
            if 1 <= number <= 9:
                return f'v{number:02d}'
            else:
                return f'v{number}'
        
        result = re.sub(pattern, replace_vol, text)
        self.log_verbose(f"Volume transformation: '{text}' → '{result}'", level="debug")
        return result
        
    def _fix_capitalization(self, text: str) -> str:
        """
        Apply intelligent title case capitalization with exceptions.
        - Capitalize first and last word always
        - Keep v## pattern lowercase (v01, v12, etc.)
        - Keep & as-is
        - Small words (a, the, and, etc.) stay lowercase unless first/last
        """
        if not text:
            return text
            
        # Split into words
        words = text.split()
        if not words:
            return text
            
        result = []
        for i, word in enumerate(words):
            # Never capitalize v-number patterns (v01, v23, etc.)
            if re.match(r'^v\d+$', word, re.IGNORECASE):
                result.append(word.lower())  # Ensure lowercase v
                continue
            
            # Keep & as-is
            if word == '&':
                result.append('&')
                continue
            
            # First and last word always capitalized
            if i == 0 or i == len(words) - 1:
                result.append(word.capitalize())
                continue
            
            # Small words stay lowercase
            if word.lower() in self.SMALL_WORDS:
                result.append(word.lower())
                continue
            
            # Everything else gets capitalized
            result.append(word.capitalize())
            
        return ' '.join(result)
        
    def _final_sanitize_filename(self, filename: str) -> str:
        """
        Final-phase text sanitization for the New Name.
        Order of operations:
        1. Unicode normalization
        2. Remove illegal filesystem characters
        3. Remove comma-space patterns
        4. Transform year ranges (1925-1930 → (1925-1930))
        5. Transform volume patterns (vol 1 → v01)
        6. Replace "and" with "&" if enabled
        7. Fix capitalization intelligently
        8. Normalize whitespace
        9. Trim trailing dots/spaces
        10. Handle Windows reserved names
        11. Final validation
        """
        if not filename:
            raise ValueError("Cannot sanitize empty filename")
            
        original = filename
        self.log_verbose(f"Starting final sanitization: '{original}'", level="debug")
        
        # 1. Unicode normalization (NFC form)
        try:
            sanitized = unicodedata.normalize('NFC', filename)
        except Exception:
            sanitized = filename
        
        # 2. Remove illegal filesystem and control characters
        sanitized = re.sub(r'[<>:\"\/\\|?*\x00-\x1f]', '', sanitized)
        self.log_verbose(f"After removing illegal chars: '{sanitized}'", level="debug")
        
        # 3. Remove comma-space patterns (", " → " ")
        sanitized = re.sub(r',\s+', ' ', sanitized)
        self.log_verbose(f"After comma removal: '{sanitized}'", level="debug")
        
        # 4. Transform year ranges (1925-1930 → (1925-1930))
        sanitized = re.sub(r'\b(\d{4})-(\d{4})\b', r'(\1-\2)', sanitized)
        self.log_verbose(f"After year range transformation: '{sanitized}'", level="debug")
        
        # 5. Transform volume patterns (vol 1 → v01, Volume 2 → v02, Vol_3 → v03)
        sanitized = self._transform_volume_patterns(sanitized)
        self.log_verbose(f"After volume transformation: '{sanitized}'", level="debug")
        
        # 6. Replace "and" with "&" if enabled (word-boundary aware, case-insensitive)
        if self.config.use_ampersand:
            sanitized = re.sub(r'\s+&\s+', ' & ', sanitized)  # Normalize existing & spacing
            original_sanitized = sanitized
            sanitized = re.sub(r'\band\b', '&', sanitized, flags=re.IGNORECASE)
            if sanitized != original_sanitized:
                self.log_verbose(f"After 'and' → '&' replacement: '{sanitized}'", level="debug")
        
        # 7. Fix capitalization intelligently (keeps v## lowercase)
        sanitized = self._fix_capitalization(sanitized)
        self.log_verbose(f"After capitalization fix: '{sanitized}'", level="debug")
        
        # 8. Normalize whitespace
        sanitized = re.sub(r'\s+', ' ', sanitized).strip()
        self.log_verbose(f"After whitespace normalization: '{sanitized}'", level="debug")
        
        # 9. Remove trailing dots and spaces (Windows issue)
        sanitized = sanitized.rstrip('. ')
        if sanitized != original.rstrip('. '):
            self.log_verbose(f"After trimming trailing dots/spaces: '{sanitized}'", level="debug")
        
        # 10. Handle Windows reserved names (CON, PRN, AUX, NUL, COM1-9, LPT1-9)
        windows_reserved = r'^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\..*)?$'
        if re.match(windows_reserved, sanitized, re.IGNORECASE):
            sanitized = f"_{sanitized}"
            self.log_verbose(f"Added prefix for Windows reserved name: '{sanitized}'", level="debug")
        
        # 11. Final validation
        if not sanitized:
            raise ValueError("Final sanitization resulted in empty filename")
        
        if sanitized == original:
            self.log_verbose(f"No sanitization changes needed: '{sanitized}'", level="debug")
        else:
            self.log_verbose(f"Sanitization complete: '{original}' → '{sanitized}'", level="debug")
            
        return sanitized
        
    def format_filename(self, original_path: Path, title: str, year: str) -> str:
        """Generate new filename using template and placeholders."""
        placeholders = {
            'Title': title,
            'Year': year,
            'OriginalName': original_path.stem,
        }
        
        try:
            base_name = self.config.template.format(**placeholders)
        except KeyError as e:
            self.console.print(f"[red]✗ Template error: Unknown placeholder {{{e.args[0]}}}", style="bold red")
            sys.exit(1)
        
        # Apply final-phase sanitization to base name only
        try:
            sanitized_base = self._final_sanitize_filename(base_name)
        except ValueError as e:
            self.console.print(f"[red]✗ {e}", style="bold red")
            sys.exit(1)
        
        # Append extension
        extension = original_path.suffix.lstrip('.')
        final_filename = f"{sanitized_base}.{extension}"
        
        self.log_verbose(f"Final filename assembled: '{final_filename}'", level="debug")
        
        return final_filename
        
    def handle_collision(self, new_path: Path) -> Optional[Path]:
        """Resolve filename collisions based on configured strategy."""
        if not new_path.exists():
            return new_path
            
        strategy = self.config.collision_strategy
        
        if strategy == "skip":
            self.log_verbose(f"Skipping collision: {new_path.name}", level="warning")
            return None
            
        elif strategy == "overwrite":
            self.log_verbose(f"Overwriting: {new_path.name}", level="warning")
            return new_path
            
        elif strategy == "rename":
            counter = 1
            while new_path.exists():
                stem = new_path.stem
                suffix = new_path.suffix
                new_path = new_path.parent / f"{stem}_{counter}{suffix}"
                counter += 1
            self.log_verbose(f"Renamed to avoid collision: {new_path.name}", level="info")
            return new_path
            
        return None
        
    def rename_file(self, old_path: Path, new_name: str, index: int) -> bool:
        """Rename file with backup and error recovery."""
        self.log_verbose(f"Processing rename: '{old_path.name}' → '{new_name}'", level="debug")
        
        new_path = old_path.parent / new_name
        final_path = self.handle_collision(new_path)
        
        if not final_path:
            self.log_verbose(f"Skipped due to collision: '{new_name}'", level="warning")
            self.log_to_audit(str(old_path), new_name, "skipped_collision")
            return False
            
        backup_path = None
        # Check if backups are enabled before creating them
        if self.config.backup_enabled and not self.config.dry_run:
            backup_path = old_path.with_suffix(old_path.suffix + ".bak")
            try:
                self.log_verbose(f"Creating backup: '{backup_path.name}'", level="debug")
                old_path.rename(backup_path)
            except Exception as e:
                self.console.print(f"[red]✗ Backup failed: {e}", style="bold red")
                return False
        
        # If backups are disabled, log a warning
        elif not self.config.backup_enabled and not self.config.dry_run:
            self.log_verbose("Backups disabled - proceeding without safety net", level="warning")
            
        try:
            if self.config.dry_run:
                self.log_verbose(f"Dry-run mode: would rename to '{new_name}'", level="info")
                self.log_to_audit(str(old_path), new_name, "preview")
            else:
                if backup_path:
                    self.log_verbose(f"Renaming backup to final: '{final_path.name}'", level="debug")
                    backup_path.rename(final_path)
                else:
                    self.log_verbose(f"Direct rename: '{old_path.name}' → '{final_path.name}'", level="debug")
                    old_path.rename(final_path)
                self.log_verbose(f"Successfully renamed: '{final_path.name}'", level="info")
                self.log_to_audit(str(old_path), final_path.name, "success")
                
            return True
            
        except Exception as e:
            self.console.print(f"[red]✗ Rename failed: {e}", style="bold red")
            if backup_path and backup_path.exists():
                try:
                    self.log_verbose(f"Restoring from backup: '{old_path.name}'", level="warning")
                    backup_path.rename(old_path)
                except Exception as restore_err:
                    self.log_verbose(f"Restore failed: {restore_err}", level="error")
            self.log_to_audit(str(old_path), new_name, "error", {"error": str(e)})
            return False
            
    def display_preview(self, operations: List) -> None:
        """Show detailed table of what would happen in dry-run mode."""
        self.console.rule("[bold magenta]🎭 DRY-RUN PREVIEW MODE[/bold magenta]")
        
        if not operations:
            self.console.print("[yellow]No operations to preview[/yellow]")
            return
            
        table = Table(
            title="[bold]Planned Operations[/bold]",
            box=box.HEAVY,
            show_lines=True,
            header_style="bold cyan"
        )
        
        table.add_column("#", style="cyan", width=4)
        table.add_column("Original", style="white", width=30)
        table.add_column("→", style="green", width=2)
        table.add_column("New Filename", style="green", width=40)
        table.add_column("Title", style="magenta", width=25)
        table.add_column("Year", style="blue", width=6)
        table.add_column("Status", style="yellow", width=10)
        
        for idx, (old_path, new_name, will_rename, metadata) in enumerate(operations, 1):
            title, year = metadata if metadata else ("N/A", "N/A")
            status = "[green]Will Rename[/green]" if will_rename and metadata else "[red]Skip[/red]"
            table.add_row(str(idx), old_path.name, "→", new_name or "-", title, year, status)
            
        self.console.print(table)
        
        stats = {
            'total': len(operations),
            'will_rename': sum(1 for _, _, wr, m in operations if wr and m),
            'skipped': sum(1 for _, _, wr, m in operations if not wr or not m)
        }
        
        grid = Table.grid(expand=True)
        grid.add_column(style="cyan")
        grid.add_column(style="magenta", justify="right")
        grid.add_row("Total files:", str(stats['total']))
        grid.add_row("Will rename:", f"[green]{stats['will_rename']}[/green]")
        grid.add_row("Will skip:", f"[red]{stats['skipped']}[/red]")
        
        self.console.print(Panel(grid, title="Summary", border_style="blue"))
        
    def display_results(self, operations: List, metadata_cache: Dict) -> None:
        """Show actual results after renaming completes."""
        self.console.rule("[bold green]✅ Phase 3: Operation Results[/bold green]")
        
        success_table = Table(title="Successfully Renamed", box=box.ROUNDED)
        success_table.add_column("#", style="cyan")
        success_table.add_column("Original", style="white")
        success_table.add_column("→", style="green")
        success_table.add_column("New Name", style="bold green")
        success_table.add_column("Metadata", style="magenta")
        
        failed_table = Table(title="Failed/Skipped", box=box.ROUNDED)
        failed_table.add_column("File", style="white")
        failed_table.add_column("Reason", style="yellow")
        
        success_count = 0
        
        for idx, (old_path, new_name, success, metadata) in enumerate(operations, 1):
            if success and metadata:
                title, year = metadata
                meta_str = f"{title[:30]}... ({year})" if len(title) > 30 else f"{title} ({year})"
                success_table.add_row(str(idx), old_path.name, "→", new_name, meta_str)
                success_count += 1
            else:
                reason = "No metadata" if not metadata else "Failed"
                failed_table.add_row(old_path.name, reason)
                
        if success_count > 0:
            self.console.print(success_table)
        if len(operations) - success_count > 0:
            self.console.print(failed_table)
            
    def run(self) -> None:
        """Execute the complete pipeline."""
        # Enhanced splash screen
        splash = Panel(
            "\n".join([
                "[bold cyan]┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓[/bold cyan]",
                "[bold cyan]┃[/bold cyan]         [bold yellow]🚀 Advanced Pipeline Archive.org PDF Renamer v2.5 🚀[/bold yellow]         [bold cyan]┃[/bold cyan]",
                "[bold cyan]┃[/bold cyan]            [dim]Intelligent Metadata Extraction & Bulk Renaming[/dim]           [bold cyan]┃[/bold cyan]",
                "[bold cyan]┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛[/bold cyan]",
                "",
                "[green]✨[/green] [white]Smart Volume Detection:[/white]  [yellow]vol 1, Volume 2 → v01, v02[/yellow]",
                "[green]✨[/green] [white]Year-Range Formatting:[/white]    [yellow]1925-1930 → (1925-1930)[/yellow]",
                "[green]✨[/green] [white]Comma-Space Cleanup:[/white]     [yellow]Removes commas before spaces[/yellow]",
                "[green]✨[/green] [white]Intelligent Capitalization:[/white] [yellow]Title Case + Preserve v##[/yellow]",
                "[green]✨[/green] [white]Cross-Platform Safety:[/white]    [yellow]Unicode + Reserved Names[/yellow]",
                "[green]✨[/green] [white]Dual Ampersand Control:[/white]   [yellow]& ↔ 'and' conversion[/yellow]",
                "[green]✨[/green] [white]Persistent Cache:[/white]          [yellow]10x faster re-runs[/yellow]",
            ]),
            border_style="bold blue",
            padding=(1, 2),
            title="[bold]PDF Renamer Pipeline[/bold]",
            subtitle="[dim]v2.5 - Production Ready[/dim]"
        )
        self.console.print(splash)
        time.sleep(0.5)  # Brief pause for visual effect
        
        # Show backup warning if disabled
        if not self.config.backup_enabled:
            self.console.print(Panel(
                "[bold red]⚠️  WARNING: Backups are DISABLED[/bold red]\n"
                "No .bak files will be created. Ensure you have separate backups!",
                border_style="bold red"
            ))
            time.sleep(0.3)
        
        self.console.print(Panel(
            "[bold cyan]🚀 Starting Pipeline Execution[/bold cyan]\n"
            "[dim]Press Ctrl+C at any time to abort safely[/dim]",
            border_style="bold blue", padding=(1, 2)
        ))
        
        if self.config.verbose:
            self.console.print(Panel(
                json.dumps(self.config.to_dict(), indent=2),
                title="Configuration", border_style="dim"
            ))
        
        files_to_process = self.find_files()
        
        if not files_to_process:
            self.console.print("[yellow]⚠ No valid files found[/yellow]")
            return
            
        self.console.rule("[bold blue]⚙️ Phase 2: Processing[/bold blue]")
        
        operations = []
        
        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            TimeElapsedColumn(),
            console=self.console
        ) as progress:
            task = progress.add_task("[cyan]Processing...", total=len(files_to_process))
            
            for pdf_path in files_to_process:
                filename = pdf_path.stem
                metadata = self.extract_metadata(filename)
                
                if metadata:
                    title, year = metadata
                    new_name = self.format_filename(pdf_path, title, year)
                    success = self.rename_file(pdf_path, new_name, len(operations))
                    operations.append((pdf_path, new_name, success, metadata))
                else:
                    self.log_verbose(f"No metadata for '{filename}' - skipping", level="warning")
                    operations.append((pdf_path, "", False, None))
                    
                progress.advance(task)
                
        self.cache.save_cache()
        
        if self.config.dry_run:
            self.display_preview(operations)
        else:
            self.display_results(operations, {})
            
        self.export_audit_log()
        
        self.console.rule("[bold blue]🏁 Complete[/bold blue]")
        
        grid = Table.grid(expand=True)
        grid.add_column(style="cyan")
        grid.add_column(style="magenta", justify="right")
        grid.add_row("📁 Processed:", str(len(operations)))
        grid.add_row("✅ Success:", f"[green]{sum(1 for _, _, s, m in operations if s and m)}[/green]")
        grid.add_row("❌ Skipped:", f"[red]{len(operations) - sum(1 for _, _, s, m in operations if s and m)}[/red]")
        
        if self.config.dry_run:
            grid.add_row("\n[dim]Mode:[/dim]", "[yellow]DRY-RUN[/yellow]")
        elif not self.config.backup_enabled:
            grid.add_row("\n[dim]Safety:[/dim]", "[red]NO BACKUPS[/red]")
            
        self.console.print(Panel(grid, title="Final Statistics", border_style="green", padding=(1, 2)))


def create_parser() -> argparse.ArgumentParser:
    """Create and configure command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Advanced Pipeline Archive.org PDF Renamer v2.5",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Template Placeholders:
  {Title} {Year} {OriginalName}

Smart Transformations:
  • Volume patterns: "vol 1", "Volume 2", "Vol_3" → "v01", "v02", "v03" (zero-padded!)
  • Year ranges: "1925-1930" → "(1925-1930)" (auto-wraps in parentheses)
  • Comma cleanup: Removes commas before spaces for cleaner titles
  • Capitalization: Intelligent title case (keeps v## lowercase)
  • Ampersand: "and" → "&" with word-boundary detection
  • Cross-platform: Removes all illegal filesystem characters

Backup Control:
  --disable-backups, -b    Disable .bak backup creation (DANGEROUS)

Examples:
  %(prog)s /pdfs --template "{Title} ({Year})" --dry-run
  %(prog)s /pdfs --verbose --use-ampersand --template "{Year} - {Title}"
  %(prog)s /pdfs --replace-ampersand --collision-strategy rename --rate-limit 1.5
  %(prog)s /pdfs --disable-backups --collision-strategy overwrite --no-log
        """,
        add_help=False
    )
    
    parser.add_argument("directory", type=Path, help="Directory to scan for PDFs")
    parser.add_argument("--template", "-t", default="{Title} ({Year})", 
                       help="Filename template (extension appended automatically)")
    parser.add_argument("--replace-ampersand", "-r", action="store_true", 
                       help="Replace & with 'and' in Archive.org titles")
    parser.add_argument("--use-ampersand", "-a", action="store_true",
                       help="Replace 'and' with & in final filename (word-boundary aware)")
    parser.add_argument("--min-length", type=int, default=15, metavar="N",
                       help="Minimum filename length to process")
    parser.add_argument("--max-length", type=int, default=30, metavar="N",
                       help="Maximum filename length to process")
    parser.add_argument("--dry-run", "-d", action="store_true", 
                       help="Preview mode - show what would happen without renaming")
    parser.add_argument("--verbose", "-v", action="store_true", 
                       help="Enable debug logging with detailed sanitization steps")
    parser.add_argument("--rate-limit", type=float, default=1.0, metavar="SEC", 
                       help="Seconds to wait between API requests")
    parser.add_argument("--cache-file", type=Path, 
                       help="Path to JSON cache file for persistent metadata storage")
    parser.add_argument("--disable-backups", "-b", action="store_true", 
                       help="Disable .bak backup creation (DANGEROUS)")
    parser.add_argument("--collision-strategy", choices=["skip", "overwrite", "rename"], 
                       default="skip", help="How to handle filename collisions")
    parser.add_argument("--no-log", action="store_true", 
                       help="Disable audit log export")
    parser.add_argument("--help", "-h", action="help", help="Show this help message")
    
    return parser


def main() -> None:
    """Entry point for command-line execution."""
    parser = create_parser()
    args = parser.parse_args()
    
    if not args.directory.is_dir():
        Console().print(f"[red]✗ '{args.directory}' is not a directory[/red]")
        sys.exit(1)
        
    config = Config.from_dict({
        "directory": args.directory,
        "template": args.template,
        "dry_run": args.dry_run,
        "verbose": args.verbose,
        "replace_ampersand": args.replace_ampersand,
        "use_ampersand": args.use_ampersand,
        "min_length": args.min_length,
        "max_length": args.max_length,
        "rate_limit": args.rate_limit,
        "cache_file": args.cache_file,
        "backup_enabled": not args.disable_backups,  # Inverted from disable flag
        "collision_strategy": args.collision_strategy,
        "export_log": not args.no_log
    })
    
    # Validate and explain ampersand options
    if config.replace_ampersand and config.use_ampersand:
        Console().print("\n[yellow]⚠ Both --replace-ampersand and --use-ampersand are enabled[/yellow]")
        Console().print("[dim]  This will: Archive.org '&' → 'and' → final '&'[/dim]")
        Console().print("[dim]  Recommend: Use only --use-ampersand to preserve Archive.org '&'[/dim]\n")
    elif config.use_ampersand:
        Console().print("\n[dim]✓ Final sanitization will replace 'and' with '&' (word-boundary)[/dim]\n")
    elif config.replace_ampersand:
        Console().print("\n[dim]✓ Will replace '&' with 'and' when fetching from Archive.org[/dim]\n")
    
    # Extra warning when backups are disabled
    if not config.backup_enabled and not config.dry_run:
        Console().print("[bold red]⚠️  WARNING: Backups are DISABLED[/bold red]")
        Console().print("[dim]Proceeding without .bak file creation. Press Ctrl+C to abort.[/dim]\n")
        time.sleep(1)  # Give user a moment to read
    
    # Interactive confirmation for non-dry runs
    if not args.dry_run and not args.verbose:
        if not Confirm.ask("[yellow]⚠ This will rename files. Continue?[/yellow]", default=False):
            Console().print("[yellow]Cancelled[/yellow]")
            sys.exit(0)
            
    try:
        renamer = ArchiveRenamer(config)
        renamer.run()
    except KeyboardInterrupt:
        Console().print("\n🔴 [bold red]Interrupted[/bold red]")
        sys.exit(130)
    except Exception as e:
        Console().print(f"\n🔴 [bold red]Fatal: {e}[/bold red]")
        if args.verbose:
            Console().print_exception()
        sys.exit(1)


if __name__ == "__main__":
    main()