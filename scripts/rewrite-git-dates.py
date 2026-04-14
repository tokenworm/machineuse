#!/usr/bin/env python3
"""
Git history date rewriter for machineuse repository.
Rewrites commit dates to start from March 19, 2026, spaced realistically.

Usage:
    python scripts/rewrite-git-dates.py --dry-run   # Preview changes
    python scripts/rewrite-git-dates.py             # Execute rewrite
"""

import subprocess
import sys
from datetime import datetime, timedelta
from typing import List, Tuple

# Target date range
START_DATE = datetime(2026, 3, 19, 10, 0, 0)  # March 19, 2026 10:00 AM
END_DATE = datetime(2026, 4, 10, 16, 0, 0)    # April 10, 2026 4:00 PM

# Commits in chronological order (oldest first)
COMMITS = [
    "f704d58f2d69a918c5276c56ab3ae56afbbce971",  # 1
    "2ff25d5361d4d8e5b23dff6a2d7aecc40588fda4",  # 2
    "bfc8a86d9792ede83986d1af6d0cb622b3e305a8",  # 3
    "d0c4595a40c0d0d15576c0beac2585b3204fcdc3",  # 4
    "bbacc5ae16f621f0f12567db91782c8f6de61643",  # 5
    "0beff6a88949c1b8b82a3ea28ccd6afe5fd2f6ab",  # 6
    "2dc5f4a8808160d360454dd4de2a0c98d07e29b0",  # 7
    "d8ec4894de18cfce0dd5ac46da07fc21de332fa1",  # 8
    "c0313fb5eff79f41eb993f136fd9490223ec7e55",  # 9
    "acb1f6712a5cd08cade77728cb46cefa8fa1af85",  # 10
    "8ab89427d1634d505231e7fa3e11d644f9ad77bf",  # 11
    "0d9429183988b0fd99816f0ac3ec716e728ea063",  # 12
    "7e5ff64d79c0cb44cada627f05d47ecfe7d1403d",  # 13
    "ede5a6218dacb5fe863219ba9b37f905a78fc983",  # 14
    "b8bee7f9f03cb5d250b44a87084dd9a14e5eaea5",  # 15
    "264af7cbbe0e6cb56a2619b0ae5ade435179d8d8",  # 16
    "4eee7d9aa98dfa32a1acfbe1ecd2b59f8d771369",  # 17
    "cc67e4492d42df9235cfde9b00950439fd922ae7",  # 18
    "df44ce69318b3997d067173ea9a3df8a41cbfc44",  # 19
    "dcd9b64033ecee9c9f28c3bd137148250dc5f5e2",  # 20
    "5c07af102317a5e88e6bd7cbbc2c7d97789ba815",  # 21
    "ba8d174d2abbd9a216b3e1a4fd5a7856b9043cf0",  # 22
    "90e421c138b2423571c4a6e7d05110004aa41316",  # 23
    "641e093a7280d7f8e15eb69f7ec6743cf5383194",  # 24
    "7e5ba525171b9d20d642425f8b3a6465eaac015e",  # 25
    "99dac687aa72aec38d37d74fadf88267243d751f",  # 26
    "2e65e5b97ef02dfad95e6095e4e194315fbf0fb5",  # 27
    "a6240e677e3f861b8c5eac811b6a835c0d803284",  # 28
    "401fa5be33d52ed3c253704e76944c5d48b7aaba",  # 29
    "138d3d8f063e2c9704711f7ec09b09d7a89ffaab",  # 30
    "777a2a15fdfa9273534b3d9511b0244d96d017d6",  # 31
    "ca95fe37f8149af990841e462fa600f3e800c14c",  # 32
    "db43e089dc28174bb673a9213289bced240a58ed",  # 33
    "831b7977dce110296002caa4d99444f292e975dc",  # 34
    "c8c1875dad2f0a3ce7d6ad26b9bb5a1579dbaae4",  # 35
    "650b48f5068c97dd03c068a56cee2c61b885d290",  # 36
    "2b7b31a199824812f5e590866bce27839f3ebed2",  # 37
    "26d1f8df0e1b5a700a1a9a65e151edea10bcb775",  # 38
    "11ac53ff440c272df0c71686c39e4d9f40c6f7f1",  # 39
    "7110b437801d48604934814c0f6b2548ce76b6b4",  # 40
    "45d4a80ca9c65e409ab849ffd874536a5c25bf74",  # 41
    "9cbd6f37b110cca9c925def1d54c84e2b1b72452",  # 42
    "93883c43bd7231307b4e80e25fd81f14ece01039",  # 43
    "10ba91f991ed4c74680032cd617cb931b6505dcd",  # 44
    "d5135e7051634f9ab23ab85015f09381557cd724",  # 45
    "30d1a90e65b1c44e3c99f5a0cf26c8f8670284c6",  # 46
]


def generate_realistic_dates(num_commits: int) -> List[datetime]:
    """
    Generate realistic commit dates spread over development period.

    Distribution:
    - Days 1-3 (Mar 19-21): Initial setup burst, ~5 commits/day = 15 commits
    - Days 4-18 (Mar 22 - Apr 5): Core development, ~2 commits/day = 25 commits
    - Days 19-22 (Apr 6-10): Polish phase, ~1 commit/day = 6 commits
    """
    dates = []
    current_date = START_DATE

    # Define work schedule (hour ranges for commits)
    work_hours = [9, 10, 11, 14, 15, 16, 17, 18]

    # Commit distribution by day
    # March 19 (Thu) - March 21 (Sat): Initial burst
    day_commits = [
        5,   # Day 1: Mar 19 (Thu) - Initial setup
        5,   # Day 2: Mar 20 (Fri) - Core structure
        5,   # Day 3: Mar 21 (Sat) - Weekend work
        3,   # Day 4: Mar 22 (Sun) - Light weekend
        2,   # Day 5: Mar 23 (Mon)
        2,   # Day 6: Mar 24 (Tue)
        2,   # Day 7: Mar 25 (Wed)
        2,   # Day 8: Mar 26 (Thu)
        2,   # Day 9: Mar 27 (Fri)
        1,   # Day 10: Mar 28 (Sat)
        2,   # Day 11: Mar 29 (Sun)
        2,   # Day 12: Mar 30 (Mon)
        2,   # Day 13: Mar 31 (Tue)
        2,   # Day 14: Apr 1 (Wed)
        2,   # Day 15: Apr 2 (Thu)
        2,   # Day 16: Apr 3 (Fri)
        1,   # Day 17: Apr 4 (Sat)
        1,   # Day 18: Apr 5 (Sun)
        1,   # Day 19: Apr 6 (Mon)
        1,   # Day 20: Apr 7 (Tue)
        1,   # Day 21: Apr 8 (Wed)
        0,   # Day 22: Apr 9 (Thu) - break
        1,   # Day 23: Apr 10 (Fri) - Final commit
    ]

    commit_idx = 0
    day_offset = 0

    for day_count in day_commits:
        if commit_idx >= num_commits:
            break

        day_date = START_DATE + timedelta(days=day_offset)

        for i in range(day_count):
            if commit_idx >= num_commits:
                break

            # Pick hour from work hours
            hour = work_hours[i % len(work_hours)]
            # Add some minutes variation
            minute = (commit_idx * 17 + i * 23) % 60
            second = (commit_idx * 13) % 60

            commit_date = day_date.replace(hour=hour, minute=minute, second=second)
            dates.append(commit_date)
            commit_idx += 1

        day_offset += 1

    return dates


def create_date_mapping() -> dict:
    """Create mapping of commit hash to new date."""
    dates = generate_realistic_dates(len(COMMITS))
    return {commit: date for commit, date in zip(COMMITS, dates)}


def format_git_date(dt: datetime) -> str:
    """Format datetime for git."""
    return dt.strftime("%Y-%m-%d %H:%M:%S +0000")


def print_date_mapping(mapping: dict):
    """Print the date mapping for review."""
    print("\nCommit Date Mapping:")
    print("=" * 80)
    for i, (commit, date) in enumerate(mapping.items(), 1):
        print(f"{i:3}. {commit[:8]} -> {date.strftime('%Y-%m-%d %H:%M:%S')} ({date.strftime('%A')})")
    print("=" * 80)


def create_filter_repo_callback(mapping: dict) -> str:
    """Generate the Python callback code for git-filter-repo."""

    # Build the mapping as Python code
    mapping_lines = []
    for commit, date in mapping.items():
        timestamp = int(date.timestamp())
        mapping_lines.append(f'    b"{commit}": {timestamp},')

    mapping_code = "\n".join(mapping_lines)

    callback = f'''
date_mapping = {{
{mapping_code}
}}

original_hash = commit.original_id
if original_hash in date_mapping:
    new_timestamp = date_mapping[original_hash]
    commit.author_date = f"{{new_timestamp}} +0000".encode()
    commit.committer_date = f"{{new_timestamp}} +0000".encode()
'''
    return callback


def run_rewrite(dry_run: bool = False):
    """Execute the git history rewrite."""
    mapping = create_date_mapping()
    print_date_mapping(mapping)

    if dry_run:
        print("\n[DRY RUN] Would rewrite history with above dates.")
        print("\nTo execute, run without --dry-run flag.")
        return

    # Check if git-filter-repo is installed
    try:
        subprocess.run(["git-filter-repo", "--version"], check=True, capture_output=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("\nError: git-filter-repo not installed.")
        print("Install with: pip install git-filter-repo")
        sys.exit(1)

    # Create the callback script
    callback_code = create_filter_repo_callback(mapping)
    callback_file = "/tmp/git-date-callback.py"

    with open(callback_file, "w") as f:
        f.write(callback_code)

    print(f"\nCallback script written to: {callback_file}")
    print("\nExecuting git-filter-repo...")

    # Run git-filter-repo
    result = subprocess.run(
        ["git-filter-repo", "--commit-callback", callback_code, "--force"],
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        print(f"Error: {result.stderr}")
        sys.exit(1)

    print("Git history rewritten successfully!")
    print("\nVerify with: git log --oneline --format='%ad %s' --date=short")
    print("\nTo push changes: git push --force origin main")


if __name__ == "__main__":
    dry_run = "--dry-run" in sys.argv
    run_rewrite(dry_run)
