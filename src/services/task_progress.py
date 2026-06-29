"""通用任务进度追踪器，用于异步任务的状态管理和前端轮询。"""

import uuid
from datetime import datetime

from loguru import logger


class TaskProgress:
    """任务进度管理器（单例模式，管理所有活跃任务）。

    进度百分比语义：反映**已完成**的工作量。
    - 当前正在执行第 K 步时，已完成 K-1 步，百分比 = (K-1) / total * 100
    - finish() 后为 100%
    """

    def __init__(self):
        self.tasks: dict[str, dict] = {}

    def create(self, task_type: str, steps: list[str]) -> str:
        """创建新任务。

        Args:
            task_type: 任务类型标识
            steps: 任务步骤描述列表

        Returns:
            任务 ID
        """
        task_id = str(uuid.uuid4())[:8]
        self.tasks[task_id] = {
            "id": task_id,
            "type": task_type,
            "status": "running",
            "steps": steps,
            "current_step": 0,
            "total_steps": len(steps),
            "step_message": steps[0] if steps else "",
            "message": "",
            "result": None,
            "created_at": datetime.now().isoformat(),
        }
        logger.info(f"[TaskProgress] Created task {task_id} ({task_type}): {len(steps)} steps")
        return task_id

    def next_step(self, task_id: str, message: str = ""):
        """标记当前步骤完成，推进到下一步。

        调用后 current_step 递增，step_message 更新为下一步的名称。
        进度百分比 = (current_step - 1) / total_steps * 100（即反映已完成的步骤数）。
        """
        task = self.tasks.get(task_id)
        if not task:
            return
        task["current_step"] += 1
        if task["current_step"] < task["total_steps"]:
            step_name = task["steps"][task["current_step"]]
            task["step_message"] = f"{step_name}" + (f": {message}" if message else "")
        logger.info(f"[TaskProgress] Task {task_id} step {task['current_step']}/{task['total_steps']}: {task['step_message']}")

    def update_step_message(self, task_id: str, message: str):
        """更新当前步骤的描述信息（不推进步骤，不影响进度百分比）。"""
        task = self.tasks.get(task_id)
        if not task:
            return
        step_name = task["steps"][task["current_step"]] if task["current_step"] < task["total_steps"] else ""
        task["step_message"] = f"{step_name}: {message}" if step_name else message

    def finish(self, task_id: str, result: dict | None = None, message: str = ""):
        """标记任务完成。"""
        task = self.tasks.get(task_id)
        if not task:
            return
        task["status"] = "completed"
        task["current_step"] = task["total_steps"]
        task["step_message"] = "完成"
        task["message"] = message
        task["result"] = result
        logger.info(f"[TaskProgress] Task {task_id} completed: {message}")

    def fail(self, task_id: str, message: str = ""):
        """标记任务失败。"""
        task = self.tasks.get(task_id)
        if not task:
            return
        task["status"] = "failed"
        task["step_message"] = "失败"
        task["message"] = message
        logger.error(f"[TaskProgress] Task {task_id} failed: {message}")

    def get(self, task_id: str) -> dict | None:
        """获取任务状态。"""
        return self.tasks.get(task_id)


# 全局单例
_progress = TaskProgress()


def get_progress() -> TaskProgress:
    """获取全局任务进度管理器。"""
    return _progress
