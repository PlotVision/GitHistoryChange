#!/usr/bin/env python3
import os
import sys
import subprocess

# ================= 配置区域 =================
# 必须与 rewrite_git_history.py 的 TARGET_DIR 保持一致
TARGET_DIR = r"~/www/demo"
# ============================================

def find_git_repos(base_path):
    repos = []
    for root, dirs, files in os.walk(base_path):
        if ".git" in dirs:
            repos.append(root)
            dirs.remove(".git")
    return repos

def get_remotes(repo_path):
    result = subprocess.run(
        ["git", "-C", repo_path, "remote"],
        capture_output=True,
        text=True,
        check=False,
    )
    return [line.strip() for line in result.stdout.strip().split("\n") if line.strip()]

def force_push_repo(repo_path):
    print(f"\n[+] 准备推送仓库: {repo_path}")
    remotes = get_remotes(repo_path)
    if not remotes:
        print("    -> 没有配置远程仓库 (remote)，跳过推送。")
        return False

    remote_name = "origin" if "origin" in remotes else remotes[0]
    print(f"    -> 远程: {remote_name}")

    cmd_all = ["git", "-C", repo_path, "push", "--force", remote_name, "--all"]
    print(f"    -> 执行: {' '.join(cmd_all)}")
    res_all = subprocess.run(cmd_all, capture_output=True, text=True)
    if res_all.returncode != 0:
        print(f"    -> 分支推送失败:\n{res_all.stderr}")
        return False
    print("    -> 所有分支推送成功")

    cmd_tags = ["git", "-C", repo_path, "push", "--force", remote_name, "--tags"]
    print(f"    -> 执行: {' '.join(cmd_tags)}")
    res_tags = subprocess.run(cmd_tags, capture_output=True, text=True)
    if res_tags.returncode != 0:
        print(f"    -> 标签推送失败:\n{res_tags.stderr}")
        return False
    print("    -> 所有标签推送成功")
    return True

def main():
    target = os.path.abspath(os.path.expanduser(TARGET_DIR))
    if not os.path.isdir(target):
        print(f"目标目录不存在: {target}")
        sys.exit(1)

    repos = find_git_repos(target)
    if os.path.exists(os.path.join(target, ".git")) and target not in repos:
        repos.insert(0, target)
    if not repos:
        print(f"在 {target} 中没有找到任何 Git 仓库")
        sys.exit(1)

    print(f"本次推送目录: {target}")
    print(f"找到 {len(repos)} 个 Git 仓库，将强制推送覆盖远程。")
    print("警告: git push --force 会不可逆覆盖远程历史。")
    print("-" * 50)

    failures = []
    for repo in repos:
        if not force_push_repo(repo):
            failures.append(repo)

    if failures:
        print("\n以下仓库推送失败:")
        for repo in failures:
            print(f"  - {repo}")
        sys.exit(1)
    print("\n全部仓库强制推送完成。")

if __name__ == "__main__":
    main()
