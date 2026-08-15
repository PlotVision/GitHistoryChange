#!/usr/bin/env python3
import os
import sys
import subprocess
import random
import math
from datetime import datetime, timedelta, timezone

# ================= 配置区域 =================
TARGET_DIR = r"~/www/demo"        # 要扫描的根目录 (支持 ~、相对路径或绝对路径)
START_DATE_STR = "2024-01-01"     # 开始时间
END_DATE_STR = "2024-06-30"       # 结束时间
TIMEZONE = "+0800"                # 默认时区 (东八区)
SCAN_NESTED = True                # True: 连子目录独立 git 仓库一起改
# ============================================

TZ = timezone(timedelta(hours=8))

def get_time_offset_in_hours(fraction):
    if fraction < 0.15:
        return 0 + (fraction / 0.15) * 2
    elif fraction < 0.85:
        return 2 + ((fraction - 0.15) / 0.70) * 2
    else:
        return 4 + ((fraction - 0.85) / 0.15) * 3

def find_git_repos(base_path):
    repos = []
    for root, dirs, files in os.walk(base_path):
        if ".git" in dirs:
            repos.append(root)
            dirs.remove(".git")
    return repos

def run_git(repo_path, args, **kwargs):
    return subprocess.run(["git", "-C", repo_path, *args], **kwargs)

def get_commits(repo_path):
    result = run_git(
        repo_path,
        ["log", "--branches", "--tags", "--reverse", "--topo-order", "--format=%H"],
        capture_output=True,
        text=True,
        check=False,
    )
    return [line.strip() for line in result.stdout.strip().split("\n") if line.strip()]

def get_commit_changes_score(repo_path, commit_hash):
    result = run_git(
        repo_path,
        ["show", "--numstat", "--format=", commit_hash],
        capture_output=True,
        text=True,
        errors="ignore",
        check=False,
    )
    lines_changed = 0
    for line in result.stdout.strip().split("\n"):
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) >= 2:
            for part in parts[:2]:
                try:
                    lines_changed += int(part)
                except ValueError:
                    pass
    return 10.0 + math.log1p(lines_changed) * 5.0 + random.uniform(2.0, 15.0)

def cleanup_original_refs(repo_path):
    result = run_git(
        repo_path,
        ["for-each-ref", "--format=%(refname)", "refs/original/"],
        capture_output=True,
        text=True,
        check=False,
    )
    for ref in result.stdout.splitlines():
        ref = ref.strip()
        if ref:
            run_git(repo_path, ["update-ref", "-d", ref], check=False)

def worktree_dirty(repo_path):
    unstaged = run_git(repo_path, ["diff-files", "--quiet"]).returncode != 0
    staged = run_git(repo_path, ["diff-index", "--cached", "--quiet", "HEAD"]).returncode != 0
    return unstaged or staged

def clamp_dt(commit_dt, start_dt, end_dt):
    min_dt = start_dt.replace(hour=18, minute=0, second=0, microsecond=0)
    max_dt = end_dt.replace(hour=22, minute=45, second=0, microsecond=0)
    if commit_dt < min_dt:
        return min_dt
    if commit_dt > max_dt:
        return max_dt
    return commit_dt

def date_range_of(repo_path):
    result = run_git(
        repo_path,
        ["log", "--branches", "--tags", "--format=%ad", "--date=short"],
        capture_output=True,
        text=True,
        check=False,
    )
    dates = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if not dates:
        return "-", "-"
    return dates[-1], dates[0]

def process_repo(repo_path, valid_days, start_dt, end_dt):
    print(f"\n[+] {repo_path}")
    old_min, old_max = date_range_of(repo_path)
    print(f"    -> 改写前范围: {old_min} ~ {old_max}")

    stashed = False
    if worktree_dirty(repo_path):
        print("    -> 工作区不干净，先 stash")
        stash = run_git(
            repo_path,
            ["stash", "push", "-m", "rewrite_git_history.py auto-stash"],
            capture_output=True,
            text=True,
        )
        if stash.returncode != 0 or worktree_dirty(repo_path):
            print("    -> stash 失败，跳过")
            print(stash.stdout)
            print(stash.stderr)
            return False
        stashed = True

    commits = get_commits(repo_path)
    if not commits:
        print("    -> 空仓库，跳过")
        if stashed:
            run_git(repo_path, ["stash", "pop"], check=False)
        return True

    print(f"    -> {len(commits)} 个 commit")
    scores = [get_commit_changes_score(repo_path, c) for c in commits]
    cum = []
    total = 0.0
    for s in scores:
        total += s
        cum.append(total)
    lo, hi = cum[0], cum[-1]
    if hi <= lo:
        fracs = [i / max(len(commits) - 1, 1) for i in range(len(commits))]
    else:
        fracs = [(v - lo) / (hi - lo) for v in cum]

    git_dir = run_git(
        repo_path,
        ["rev-parse", "--absolute-git-dir"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    map_file_path = os.path.join(git_dir, "date_map.txt")
    span = max(len(valid_days) - 1, 0)

    with open(map_file_path, "w", encoding="utf-8") as f:
        for i, c in enumerate(commits):
            frac = fracs[i]
            day_index = int(round(frac * span)) if span else 0
            day_index = min(max(day_index, 0), len(valid_days) - 1)
            hour_offset = get_time_offset_in_hours(random.random())
            commit_dt = start_dt + timedelta(days=valid_days[day_index]) + timedelta(hours=18) + timedelta(hours=hour_offset)
            commit_dt = clamp_dt(commit_dt, start_dt, end_dt)
            f.write(f"{c}:{int(commit_dt.timestamp())} {TIMEZONE}\n")

    cleanup_original_refs(repo_path)
    env_filter = (
        f'NEW_DATE=$(grep "^$GIT_COMMIT:" "{map_file_path}" | cut -d":" -f2-)\n'
        'if [ -n "$NEW_DATE" ]; then\n'
        '    export GIT_AUTHOR_DATE="$NEW_DATE"\n'
        '    export GIT_COMMITTER_DATE="$NEW_DATE"\n'
        "fi\n"
    )
    env = os.environ.copy()
    env["FILTER_BRANCH_SQUELCH_WARNING"] = "1"
    result = subprocess.run(
        [
            "git", "-C", repo_path,
            "filter-branch", "-f",
            "--env-filter", env_filter,
            "--tag-name-filter", "cat",
            "--", "--branches", "--tags",
        ],
        env=env,
    )

    if stashed:
        pop = run_git(repo_path, ["stash", "pop"], capture_output=True, text=True)
        if pop.returncode != 0:
            print("    -> stash pop 有警告")
            print(pop.stderr)

    if result.returncode != 0:
        print(f"    -> filter-branch 失败，退出码 {result.returncode}")
        return False

    new_min, new_max = date_range_of(repo_path)
    print(f"    -> 改写后范围: {new_min} ~ {new_max}")
    status = run_git(repo_path, ["status", "-sb"], capture_output=True, text=True, check=False)
    if status.stdout.strip():
        print("    -> " + status.stdout.splitlines()[0])
    if os.path.exists(map_file_path):
        os.remove(map_file_path)
    print("    -> 完成")
    return True

def resolve_repos(target_dir):
    target = os.path.abspath(os.path.expanduser(target_dir))
    if not os.path.isdir(target):
        print(f"目标目录不存在: {target}")
        sys.exit(1)
    if SCAN_NESTED:
        repos = find_git_repos(target)
        if os.path.exists(os.path.join(target, ".git")) and target not in repos:
            repos.insert(0, target)
    else:
        if not os.path.exists(os.path.join(target, ".git")):
            print(f"{target} 不是 Git 仓库")
            sys.exit(1)
        repos = [target]
    if not repos:
        print(f"{target} 下没有 Git 仓库")
        sys.exit(1)
    return target, repos

def main():
    start_dt = datetime.strptime(START_DATE_STR, "%Y-%m-%d").replace(tzinfo=TZ)
    end_dt = datetime.strptime(END_DATE_STR, "%Y-%m-%d").replace(tzinfo=TZ)
    if end_dt < start_dt:
        print("END_DATE_STR 不能早于 START_DATE_STR")
        sys.exit(1)
    total_days = (end_dt - start_dt).days
    valid_days = []
    for d in range(total_days + 1):
        curr = start_dt + timedelta(days=d)
        if curr.weekday() >= 5:
            if random.random() < 0.25:
                valid_days.append(d)
        elif random.random() < 0.85:
            valid_days.append(d)
    if 0 not in valid_days:
        valid_days.insert(0, 0)
    if total_days not in valid_days:
        valid_days.append(total_days)
    valid_days = sorted(set(valid_days))

    target, repos = resolve_repos(TARGET_DIR)
    print(f"本次改写目录: {target}")
    print(f"强制日期范围: {START_DATE_STR} ~ {END_DATE_STR}")
    print(f"SCAN_NESTED={SCAN_NESTED}，共 {len(repos)} 个仓库:")
    for repo in repos:
        print(f"  - {repo}")

    failures = []
    for repo in repos:
        if not process_repo(repo, valid_days, start_dt, end_dt):
            failures.append(repo)
    if failures:
        print("\n失败:")
        for repo in failures:
            print(f"  - {repo}")
        sys.exit(1)
    print("\n全部完成。请用 git log --date=short 核对，不要 git pull。")
    print("远程更新请再运行: python3 force_push_all.py")

if __name__ == "__main__":
    main()
