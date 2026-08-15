# GitHistoryChange

改写本地 Git 提交日期，并把改写后的历史强制推送到远程。适用于一个根目录及其子目录里的多个独立 Git 仓库。

## 环境

- Python 3（`python3`）
- 本机已安装 Git，并且对目标远程仓库有写权限（SSH 或已登录的 HTTPS）
- **不要**用 PowerShell `Set-Content` 改这些文件，以免中文乱码

## 两个脚本

| 脚本 | 作用 |
| --- | --- |
| `rewrite_git_history.py` | 只改**本地**提交的 Author / Committer 日期 |
| `force_push_all.py` | 对目标目录下每个 Git 仓库执行 `git push --force --all` 和 `--tags` |

两个脚本顶部都有 `TARGET_DIR`，**必须改成同一个路径**，否则会出现「本地日期改了、推送的却是另一个目录」。路径支持 `~`。

## 完整流程

在本仓库根目录操作。

### 1. 改配置并保存文件

编辑 `rewrite_git_history.py` 顶部：

```python
TARGET_DIR = r"~/www/demo"
START_DATE_STR = "2024-01-01"
END_DATE_STR = "2024-06-30"
TIMEZONE = "+0800"
SCAN_NESTED = True
```

同步改 `force_push_all.py`：

```python
TARGET_DIR = r"~/www/demo"
```

说明：

- `TARGET_DIR`：要改写的仓库根目录
- `START_DATE_STR` / `END_DATE_STR`：所有本地提交会被映射到这个闭区间内（最早一天 18:00，最晚一天约 22:45，东八区）
- `SCAN_NESTED = True`：连子目录里的独立 `.git` 一起改；只改根仓库时设为 `False`
- 保存后再运行。脚本读的是磁盘上的文件，不是当前 shell 的 `cd` 目标目录

### 2. 改写本地历史

```bash
python3 rewrite_git_history.py
```

成功时终端会打印每个仓库的「改写前范围 / 改写后范围」。改写后范围必须落在你填的起止日期之间。

工作区有未提交改动时，脚本会先 `stash`、改完再 `pop`，不需要手工清空工作区。

### 3. 核对本地日期

看的是**本地当前分支**，不要看 GitHub 网页（网页在 force push 之前不会变）：

```bash
git -C ~/www/demo log --date=iso -5
git -C ~/www/demo/app log --date=iso -5
```

或看整个日期跨度：

```bash
git -C ~/www/demo log --format='%ad' --date=short | sort | uniq | head
git -C ~/www/demo log --format='%ad' --date=short | sort | uniq | tail
```

此时 `git status` 通常会显示 `ahead N, behind N`，表示本地历史已和远程分叉，这是正常现象。

**不要** `git pull` / `git reset --hard origin/<branch>`，否则日期会回到远程旧历史。

### 4. 强制推送到远程

确认本地日期无误，且 `force_push_all.py` 的 `TARGET_DIR` 与上一步相同后：

```bash
python3 force_push_all.py
```

效果等价于对每个子仓库执行：

```bash
git push --force origin --all
git push --force origin --tags
```

这会覆盖远程分支和标签，协作者需要重新 clone，或 `fetch` 后重置本地分支。

## 行为说明

- 只改提交时间，不改编作者、信息不改文件内容
- 提交会按代码变动量大致铺开在起止日期之间，并避开部分周末，晚上 20:00–22:00 更密
- `SCAN_NESTED=True` 时扫描 `TARGET_DIR` 下所有「`.git` 为目录」的独立仓库；Git submodule（`.git` 是文件）会跳过
- `filter-branch` 的映射文件使用绝对路径，避免在临时目录里读不到日期表
- 只重写本地分支和标签，不改写 `origin/*` 跟踪引用，所以强制推送前能从 `ahead/behind` 看出已经改写成功

## 常见问题

**改完日期仍是旧的，或不在填写的区间里**

- 看的是 GitHub 网页：先 force push，再刷新
- 当前编辑器打开的不是 `TARGET_DIR` 那个仓库：用 `git -C ~/www/demo log`
- `TARGET_DIR` 改了但没保存，或两个脚本的路径不一致
- 根仓库改了、子仓库没改：确认 `SCAN_NESTED = True`

**终端说完成，但 `git log` 没变**

旧版在工作区脏、或读不到日期映射时仍会打印「完成」。当前脚本失败会非 0 退出，并列出失败仓库。

**`Cannot rewrite branches: You have unstaged changes`**

当前脚本会自动 stash。若仍失败，手工处理后再跑：

```bash
git -C ~/www/demo status --porcelain
```

**force push 被拒绝**

检查 SSH 是否指向有写权限的远程、分支保护是否禁止 force push。

## 推荐检查清单

1. 保存 `rewrite_git_history.py` 和 `force_push_all.py`，两者 `TARGET_DIR` 相同
2. `python3 rewrite_git_history.py`
3. `git -C ~/www/demo log --date=iso -5`，日期在起止区间内
4. 如有子仓库，同样核对
5. `python3 force_push_all.py`
6. 打开远程仓库的 Commits 页面确认日期
