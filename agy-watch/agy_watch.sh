#!/usr/bin/env bash
# agy_watch: 盯着 Oracle 服务器上的 agy 任务，做完就叫醒 Muse 汇报。
# 轮询逻辑：读 ~/hooks/state/agy_tasks.json（Muse 启动 agy 时登记），
# 对每个 status=running 的任务，用 SSH 检查报告文件是否已生成；
# 报告一出现就 wake，Muse 收到后读报告、核实、汇报给用户。
# 平时没有完成的任务就 silent，不打扰。
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"

STATE_FILE="$HOME/hooks/state/agy_tasks.json"
SSH_OPTS="-o BatchMode=yes -o ConnectTimeout=30 -i ~/.ssh/your_key"
HOST="user@your-server"

if [ ! -f "$STATE_FILE" ]; then
  silent "no_task_file" '{}'
fi

# 取出所有 status=running 的任务
RUNNING=$(jq -c '.tasks[] | select(.status=="running")' "$STATE_FILE" 2>/dev/null || true)
if [ -z "$RUNNING" ]; then
  silent "no_running_tasks" '{}'
fi

FINISHED=""
while IFS= read -r task; do
  id=$(echo "$task" | jq -r '.id')
  report=$(echo "$task" | jq -r '.report_path')
  name=$(echo "$task" | jq -r '.name // .id')
  # 报告文件在服务器上存在即视为做完
  if ssh $SSH_OPTS "$HOST" "test -f '$report'" < /dev/null 2>/dev/null; then
    FINISHED="$FINISHED $id"
    log "task_finished" "{\"id\":\"$id\",\"name\":\"$name\",\"report\":\"$report\"}"
  else
    log "task_still_running" "{\"id\":\"$id\",\"ssh_exit\":$?}"
  fi
done <<< "$RUNNING"

if [ -z "$FINISHED" ]; then
  silent "all_still_running" '{}'
fi

# 有任务做完了：把它们在状态文件里标成 done（dry run 时不写，避免消耗掉这次发现）
if [ "$HATCH_HOOK_DRY_RUN" != "1" ]; then
  TMP=$(mktemp)
  jq --argjson done_ids "$(echo "$FINISHED" | tr ' ' '\n' | grep -v '^$' | jq -R . | jq -s .)" \
    '.tasks |= map(if (.status=="running" and (.id as $i | $done_ids | index($i))) then .status="done" else . end)' \
    "$STATE_FILE" > "$TMP" && mv "$TMP" "$STATE_FILE"
fi

FIRST_ID=$(echo "$FINISHED" | awk '{print $1}')
FIRST_TASK=$(echo "$RUNNING" | jq -c --arg id "$FIRST_ID" 'select(.id==$id)' | head -1)
wake "agy_task_finished" "$FIRST_TASK"
