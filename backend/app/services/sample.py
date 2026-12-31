"""虚构示例数据：全部 is_sample=1，可一键载入/清空，永不与真实数据混淆。"""
from __future__ import annotations

import sqlite3

from ..core import app_now, shift_date
from .events import create_event
from .grades import create_grade, set_goal
from .people import create_person, link_people


def sample_count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) AS n FROM records WHERE is_sample = 1").fetchone()["n"]


def seed_sample(conn: sqlite3.Connection) -> dict:
    if sample_count(conn) > 0:
        return {"created": 0, "already": True, "message": "示例数据已存在"}
    today = app_now(conn).date().isoformat()
    d = lambda n: shift_date(today, n)  # noqa: E731

    grades = [
        dict(subject="数学", exam_name="函数单元测", exam_date=d(-14), score=75, full_score=100,
             tags=["函数", "函数单调性"], note="示例：基础题失分，注意定义域"),
        dict(subject="数学", exam_name="函数单元测", exam_date=d(-7), score=96, full_score=120,
             tags=["函数", "函数最值"], note="示例：进步 5 个百分点"),
        dict(subject="数学", exam_name="期中考试", exam_date=d(-2), score=105, full_score=120,
             tags=["函数", "三角函数"], note="示例：综合题思路清晰"),
        dict(subject="英语", exam_name="月度检测", exam_date=d(-6), score=82, full_score=100,
             tags=["阅读", "语法"], note="示例：阅读理解提升"),
        dict(subject="语文", exam_name="月度检测", exam_date=d(-5), score=88, full_score=100,
             tags=["作文", "古诗文"], note="示例：作文素材积累"),
        dict(subject="物理", exam_name="月度检测", exam_date=d(-4), score=None, full_score=100,
             status="absent", tags=["力学"], note="示例：缺考，不计入得分率"),
        dict(subject="数学", exam_name="月度检测", exam_date=d(-1), score=92, full_score=100,
             tags=["函数", "导数"], note="示例：导数入门"),
    ]
    created = []
    gids = []
    for g in grades:
        r = create_grade(conn, g, is_sample=True)
        gids.append(r["id"])
        created.append(r["id"])
    set_goal(conn, "数学", "2026-2027 学年 秋季学期", 85.0)

    people = [
        dict(name="林知夏", relation="学姐", relations=["学姐", "学习搭子"], next_follow_up=today,
             contact="示例微信：linzhixia_demo", private_note="示例：分享过函数笔记",
             tags=["学习", "可求助"]),
        dict(name="周予安", relation="同桌", relations=["同桌", "同班同学"], next_follow_up=d(3),
             contact="示例邮箱：zhouyuan@example.invalid", private_note="示例：一起复习英语",
             tags=["同学"]),
        dict(name="陈老师", relation="数学老师", relations=["老师"], next_follow_up=d(7),
             contact="示例办公室：000-0000", private_note="示例：课后答疑时间周三下午",
             tags=["师长"]),
    ]
    pids = [create_person(conn, p, is_sample=True)["id"] for p in people]
    link_people(conn, pids[0], pids[1], "一起自习", "peer")

    events = [
        dict(title="数学 函数专题复习", date=today, kind="event", start_time="19:00", end_time="20:00",
             planned_minutes=60, subject="数学", tags=["函数"], attendee_ids=[pids[0]], grade_id=gids[1],
             note="示例：先回顾错题再刷题"),
        dict(title="英语 单词复习", date=today, kind="event", start_time="21:00", end_time="21:30",
             planned_minutes=30, subject="英语", tags=["单词"], note="示例：新词 20 个"),
        dict(title="整理数学错题本", date=today, kind="task", planned_minutes=20, subject="数学",
             tags=["错题"], note="示例：把函数单元测错题归档"),
        dict(title="语文 古诗文背诵", date=d(1), kind="event", start_time="08:00", end_time="08:40",
             planned_minutes=40, subject="语文", tags=["古诗文"], note="示例：早起背诵"),
        dict(title="数学 函数练习", date=d(-1), kind="event", start_time="19:00", end_time="19:45",
             planned_minutes=45, subject="数学", tags=["函数"], attendee_ids=[pids[1]],
             note="示例：已完成 40 分钟"),
        dict(title="找林知夏请教学科规划", date=d(2), kind="event", start_time="17:00", end_time="17:30",
             planned_minutes=30, attendee_ids=[pids[0]], note="示例：关系跟进"),
    ]
    eids = []
    for i, ev in enumerate(events):
        r = create_event(conn, ev, is_sample=True)
        eids.append(r["id"])
    # 把昨天那场标记为完成并填实际时长
    conn.execute("UPDATE events SET status='done', actual_minutes=40, completed_at=? WHERE id=?",
                 (app_now(conn).isoformat(timespec="seconds"), eids[4]))
    conn.commit()
    return {"created": len(created) + len(pids) + len(eids), "already": False,
            "grades": len(created), "people": len(pids), "events": len(eids)}


def clear_sample(conn: sqlite3.Connection) -> dict:
    n = sample_count(conn)
    conn.execute("DELETE FROM links WHERE is_sample = 1")
    for t in ("grades", "events", "people"):
        conn.execute(f"DELETE FROM {t} WHERE id IN (SELECT id FROM records WHERE is_sample = 1)")
    conn.execute("DELETE FROM records WHERE is_sample = 1")
    conn.commit()
    return {"deleted": n}
