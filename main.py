from __future__ import annotations

import asyncio
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from astrbot.api import logger
from astrbot.api.all import Context, Star
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.core.config.astrbot_config import AstrBotConfig

_TIME_RE = re.compile(
    r"(?m)^\s*(?:[-*•·]\s*)?(?:\d+[.)、]\s*)?"
    r"(?P<start>[01]?\d|2[0-3])(?:[:：](?P<start_min>[0-5]?\d)|点(?:(?P<start_half>半)|(?P<start_cn>[0-5]?\d)?分?))"
    r"(?:\s*(?:-|–|—|至|到|~|～)\s*"
    r"(?P<end>[01]?\d|2[0-3])(?:[:：](?P<end_min>[0-5]?\d)|点(?:(?P<end_half>半)|(?P<end_cn>[0-5]?\d)?分?)))?"
    r"\s*(?P<text>.+?)\s*$"
)


STATUS_CATALOG: dict[str, dict[str, int]] = {
    "在线": {"status": 10, "ext_status": 0, "battery_status": 0},
    "Q我吧": {"status": 60, "ext_status": 0, "battery_status": 0},
    "离开": {"status": 30, "ext_status": 0, "battery_status": 0},
    "忙碌": {"status": 50, "ext_status": 0, "battery_status": 0},
    "请勿打扰": {"status": 70, "ext_status": 0, "battery_status": 0},
    "隐身": {"status": 40, "ext_status": 0, "battery_status": 0},
    "听歌中": {"status": 10, "ext_status": 1028, "battery_status": 0},
    "今日天气": {"status": 10, "ext_status": 1030, "battery_status": 0},
    "我crash了": {"status": 10, "ext_status": 2019, "battery_status": 0},
    "我crush了": {"status": 10, "ext_status": 2019, "battery_status": 0},
    "爱你": {"status": 10, "ext_status": 2006, "battery_status": 0},
    "恋爱中": {"status": 10, "ext_status": 1051, "battery_status": 0},
    "好运锦鲤": {"status": 10, "ext_status": 1071, "battery_status": 0},
    "水逆退散": {"status": 10, "ext_status": 1201, "battery_status": 0},
    "嗨到飞起": {"status": 10, "ext_status": 1056, "battery_status": 0},
    "元气满满": {"status": 10, "ext_status": 1058, "battery_status": 0},
    "宝宝认证": {"status": 10, "ext_status": 1070, "battery_status": 0},
    "一言难尽": {"status": 10, "ext_status": 1063, "battery_status": 0},
    "难得糊涂": {"status": 10, "ext_status": 2001, "battery_status": 0},
    "emo中": {"status": 10, "ext_status": 1401, "battery_status": 0},
    "我太难了": {"status": 10, "ext_status": 1062, "battery_status": 0},
    "我想开了": {"status": 10, "ext_status": 2013, "battery_status": 0},
    "我没事": {"status": 10, "ext_status": 1052, "battery_status": 0},
    "想静静": {"status": 10, "ext_status": 1061, "battery_status": 0},
    "悠哉哉": {"status": 10, "ext_status": 1059, "battery_status": 0},
    "去旅行": {"status": 10, "ext_status": 2015, "battery_status": 0},
    "信号弱": {"status": 10, "ext_status": 1011, "battery_status": 0},
    "出去浪": {"status": 10, "ext_status": 2003, "battery_status": 0},
    "肝作业": {"status": 10, "ext_status": 2012, "battery_status": 0},
    "学习中": {"status": 10, "ext_status": 1018, "battery_status": 0},
    "搬砖中": {"status": 10, "ext_status": 2023, "battery_status": 0},
    "摸鱼中": {"status": 10, "ext_status": 1300, "battery_status": 0},
    "无聊中": {"status": 10, "ext_status": 1060, "battery_status": 0},
    "timi中": {"status": 10, "ext_status": 1027, "battery_status": 0},
    "睡觉中": {"status": 10, "ext_status": 1016, "battery_status": 0},
    "熬夜中": {"status": 10, "ext_status": 1032, "battery_status": 0},
    "追剧中": {"status": 10, "ext_status": 1021, "battery_status": 0},
}

_DECLARED_STATUS_RE = re.compile(
    r"(?:心情状态|状态|QQ状态)\s*[:：=]\s*"
    r"[【\[（(]?\s*(?P<name>[^】\]）)；;，,。\s]+)",
    re.I,
)


def _parse_hhmm(value: str, default: tuple[int, int] = (0, 0)) -> tuple[int, int]:
    try:
        hour, minute = map(int, str(value).split(":", 1))
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hour, minute
    except Exception:
        pass
    return default


def _business_date(boundary: str, now: dt.datetime | None = None) -> dt.date:
    now = now or dt.datetime.now()
    hour, minute = _parse_hhmm(boundary)
    point = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return (now - dt.timedelta(days=1)).date() if now < point else now.date()


def _minute(hour: str, minute: str | None, half: str | None, cn: str | None) -> int:
    return int(hour) * 60 + (30 if half else int(minute or cn or "0"))


class ScheduleMoodStatusPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.context = context
        self.config = config
        self.scheduler = AsyncIOScheduler()
        self._onebot_client = None
        self._planned_jobs: set[str] = set()
        self._today_plan: list[dict[str, Any]] = []

    def _refresh_onebot_client(self) -> bool:
        if self._onebot_client and getattr(self._onebot_client, "api", None):
            return True
        for platform in getattr(getattr(self.context, "platform_manager", None), "platform_insts", []) or []:
            bot = getattr(platform, "bot", None)
            if bot and getattr(bot, "api", None):
                self._onebot_client = bot
                return True
            if getattr(platform, "api", None):
                self._onebot_client = platform
                return True
        return False

    async def initialize(self):
        self._refresh_onebot_client()
        if not self._cfg("enabled", True):
            logger.info("日程心情状态插件未启用。")
            return
        hour, minute = _parse_hhmm(self._cfg("plan_time", "06:45"), (6, 45))
        self.scheduler.add_job(
            self.plan_today,
            "cron",
            hour=hour,
            minute=minute,
            id="schedule_mood_daily_plan",
            replace_existing=True,
        )
        self.scheduler.start()
        logger.info(f"日程心情状态插件已启动，每天 {hour:02d}:{minute:02d} 读取日程。")

    async def terminate(self):
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)

    def _cfg(self, key: str, default=None):
        try:
            return self.config.get(key, default)
        except TypeError:
            return self.config.get(key) or default

    def _get_client_from_event(self, event: AstrMessageEvent):
        return getattr(getattr(event, "bot", None), "client", None) or getattr(event, "bot", None)

    @filter.event_message_type(filter.EventMessageType.ALL)
    async def remember_client(self, event: AstrMessageEvent):
        client = self._get_client_from_event(event)
        if client and getattr(client, "api", None):
            self._onebot_client = client

    def _read_schedule_text(self) -> tuple[str, str]:
        path = Path(str(self._cfg("life_scheduler_data_file", ""))).expanduser()
        if not path.exists():
            raise FileNotFoundError(f"日程文件不存在: {path}")
        raw = json.loads(path.read_text(encoding="utf-8"))
        date_key = _business_date(self._cfg("life_scheduler_business_time", "06:30")).isoformat()
        item = raw.get(date_key) or raw.get(dt.date.today().isoformat())
        if not item:
            raise RuntimeError(f"没有找到 {date_key} 的日程")
        if item.get("status", "ok") == "failed":
            raise RuntimeError(f"{date_key} 的日程生成失败")
        return date_key, str(item.get("schedule", ""))

    def _parse_schedule(self, schedule: str) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for m in _TIME_RE.finditer(schedule or ""):
            start = _minute(m.group("start"), m.group("start_min"), m.group("start_half"), m.group("start_cn"))
            end = None
            if m.group("end"):
                end = _minute(m.group("end"), m.group("end_min"), m.group("end_half"), m.group("end_cn"))
            text = m.group("text").strip(" ：:-—–~～")
            if text:
                entries.append({"start": start, "end": end, "text": text})
        dedup = {}
        for item in entries:
            dedup[item["start"]] = item
        return [dedup[k] for k in sorted(dedup)]

    def _rules(self) -> list[dict[str, Any]]:
        rules = self._cfg("status_rules", []) or []
        return [r for r in rules if isinstance(r, dict)]

    def _catalog_rule(self, name: str) -> dict[str, Any] | None:
        spec = STATUS_CATALOG.get(name)
        if not spec:
            return None
        return {"name": name, **spec, "keywords": []}

    def _find_rule_by_name(self, name: str) -> dict[str, Any] | None:
        for rule in self._rules():
            if str(rule.get("name", "")).strip() == name:
                return rule
        return self._catalog_rule(name)

    def _extract_declared_status_name(self, text: str) -> str | None:
        text = str(text or "")
        match = _DECLARED_STATUS_RE.search(text)
        if match:
            name = match.group("name").strip()
            if name in STATUS_CATALOG or self._find_rule_by_name(name):
                return name
        # 兜底：日程末尾直接写“【悠哉哉】”“｜搬砖中”“ 心情：摸鱼中”等都能识别。
        tail = text[-24:]
        names = sorted(
            {str(r.get("name", "")).strip() for r in self._rules()} | set(STATUS_CATALOG),
            key=len,
            reverse=True,
        )
        for name in names:
            if name and name in tail:
                return name
        return None

    def _match_status(self, text: str) -> dict[str, Any]:
        declared = self._extract_declared_status_name(text)
        if declared:
            rule = self._find_rule_by_name(declared)
            if rule:
                return rule

        default_name = str(self._cfg("default_status", "在线"))
        fallback = self._find_rule_by_name(default_name) or {"name": "在线", "status": 10, "ext_status": 0, "battery_status": 0}
        for rule in self._rules():
            if rule.get("name") == default_name:
                fallback = rule
            keywords = rule.get("keywords") or []
            if any(str(k) and str(k) in text for k in keywords):
                return rule
        return fallback

    async def _call_set_online_status(self, rule: dict[str, Any], reason: str = ""):
        payload = {
            "status": int(rule.get("status", 10)),
            "ext_status": int(rule.get("ext_status", 0)),
            "battery_status": int(rule.get("battery_status", 0)),
        }
        self._refresh_onebot_client()
        if self._onebot_client and getattr(self._onebot_client, "api", None):
            await self._onebot_client.api.call_action("set_online_status", **payload)
        else:
            raise RuntimeError("没有找到 AstrBot 已连接的 OneBot 客户端")
        logger.info(f"已切换 QQ 心情状态为 {rule.get('name')}，原因: {reason}")

    async def _switch_job(self, rule: dict[str, Any], text: str):
        await self._call_set_online_status(rule, text)

    def _clear_planned_jobs(self):
        for job_id in list(self._planned_jobs):
            try:
                self.scheduler.remove_job(job_id)
            except Exception:
                pass
        self._planned_jobs.clear()

    async def plan_today(self) -> list[dict[str, Any]]:
        self._clear_planned_jobs()
        date_key, schedule = self._read_schedule_text()
        entries = self._parse_schedule(schedule)
        if not entries:
            raise RuntimeError("没有从日程中解析到可用时间段")

        now = dt.datetime.now()
        today = now.date()
        plan: list[dict[str, Any]] = []
        for idx, item in enumerate(entries):
            rule = self._match_status(item["text"])
            hour, minute = divmod(item["start"], 60)
            run_time = dt.datetime.combine(today, dt.time(hour, minute))
            job_id = f"schedule_mood_{date_key}_{idx}_{hour:02d}{minute:02d}"
            if run_time >= now.replace(second=0, microsecond=0):
                self.scheduler.add_job(
                    self._switch_job,
                    "date",
                    run_date=run_time,
                    args=[rule, item["text"]],
                    id=job_id,
                    replace_existing=True,
                )
                self._planned_jobs.add(job_id)
            plan.append({**item, "status_name": rule.get("name", "在线"), "run_time": run_time.strftime("%H:%M")})

        if self._cfg("restore_status_at_day_end", False):
            last_end = next((x.get("end") for x in reversed(entries) if x.get("end") is not None), None)
            if last_end is not None:
                h, m = divmod(last_end, 60)
                run_time = dt.datetime.combine(today, dt.time(h, m))
                if run_time > now:
                    rule = self._match_status("")
                    job_id = f"schedule_mood_{date_key}_restore_{h:02d}{m:02d}"
                    self.scheduler.add_job(self._switch_job, "date", run_date=run_time, args=[rule, "日程结束恢复"], id=job_id, replace_existing=True)
                    self._planned_jobs.add(job_id)

        self._today_plan = plan
        if self._cfg("set_current_immediately_after_plan", True):
            current = None
            now_minute = now.hour * 60 + now.minute
            for item in plan:
                if item["start"] <= now_minute:
                    current = item
                else:
                    break
            if current:
                await self._call_set_online_status(self._match_status(current["text"]), current["text"])
        logger.info(f"已根据 {date_key} 日程安排 {len(self._planned_jobs)} 个心情状态切换任务。")
        return plan

    def _format_plan(self, plan: list[dict[str, Any]]) -> str:
        if not plan:
            return "今天还没有心情状态计划。"
        lines = ["今日心情状态计划："]
        for item in plan:
            h, m = divmod(item["start"], 60)
            lines.append(f"{h:02d}:{m:02d} {item['status_name']} ｜ {item['text']}")
        return "\n".join(lines)

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("心情状态规划")
    async def show_plan(self, event: AstrMessageEvent):
        yield event.plain_result(self._format_plan(self._today_plan))

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("心情状态刷新")
    async def refresh_plan(self, event: AstrMessageEvent):
        try:
            plan = await self.plan_today()
            yield event.plain_result(self._format_plan(plan))
        except Exception as e:
            yield event.plain_result(f"刷新失败：{e}")

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("心情状态测试")
    async def test_status(self, event: AstrMessageEvent, name: str | None = None):
        target = name or self._cfg("default_status", "在线")
        rule = next((r for r in self._rules() if r.get("name") == target), None)
        if not rule:
            yield event.plain_result(f"没有找到状态：{target}")
            return
        try:
            await self._call_set_online_status(rule, "手动测试")
            yield event.plain_result(f"已切换到：{target}")
        except Exception as e:
            yield event.plain_result(f"切换失败：{e}")
