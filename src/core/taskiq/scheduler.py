from taskiq import ScheduledTask, ScheduleSource, TaskiqScheduler

from src.core.taskiq import broker


class ProjectScheduleSource(ScheduleSource):
    async def get_schedules(self) -> list[ScheduledTask]:
        """Вернуть расписание периодических задач проекта."""

        tasks = [
            ScheduledTask(
                schedule_id="delete-expired-sessions",
                task_name="delete-expired-sessions",
                cron="* * * * *",
                args=[],
                kwargs={},
                labels={},
            ),
        ]

        return tasks


scheduler = TaskiqScheduler(broker=broker, sources=[ProjectScheduleSource()])
